"""Aggiornamento sicuro: prima si scarica e si controlla, poi si scrive.

Se una fonte fallisce o restituisce zero partite, i dati gia' salvati restano
dove sono e il motivo finisce nel registro. I file non cambiati dall'ultima volta
non vengono riscaricati.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from . import database as db
from . import names
from . import sources as src
from .names import LEAGUES

PAST_SEASONS = 3
EXTRA_DAYS = 1150        # quanta storia tenere dei campionati "extra"
MAX_DOWN = 4             # dopo 4 file di fila senza risposta il sito si considera spento
_down = {"n": 0}


def load_env(path: Path | None = None) -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(path or db.ROOT / ".env")


def _row(league, source, ok, results=0, fixtures=0, odds=0, message=""):
    return {"league": league, "source": source, "ok": ok, "results": results, "fixtures": fixtures,
            "odds": odds, "message": message}


def _save(path, league, source, played, upcoming, issues, done=None, headers=None, partial=False):
    note = f"{len(issues)} righe scartate: " + "; ".join(issues[:3]) if issues else ""
    if not played and not upcoming:
        with db.connect(path) as con:
            db.log(con, league, source, False, 200, message=note or "0 partite ricevute: dati precedenti conservati")
        return _row(league, source, False, message=note or "nessuna partita ricevuta, dati precedenti conservati")
    with db.connect(path) as con:
        if partial:
            upcoming = db.place_fixtures(con, upcoming)
        odds = sum(1 for r in upcoming if r.get("B365H"))
        db.upsert_results(con, played)
        db.upsert_fixtures(con, upcoming)
        if done:
            con.execute("INSERT OR IGNORE INTO seasons_done VALUES (?, ?)", (league, done))
        if headers:
            con.execute("INSERT OR REPLACE INTO http_cache VALUES (?, ?, ?)", headers)
        db.log(con, league, source, True, 200, len(played), len(upcoming), odds, note)
    return _row(league, source, True, len(played), len(upcoming), odds, note)


def _fail(path, league, source, err: src.SourceError):
    with db.connect(path) as con:
        db.log(con, league, source, False, err.status, message=str(err))
    return _row(league, source, False, message=str(err))


def _same(path, league, source, message="non cambiato dall'ultima volta"):
    with db.connect(path) as con:
        db.log(con, league, source, True, 304, message=message)
    return _row(league, source, True, message=message)


def _get(path, url, **kw):
    """Scarica solo se il file e' cambiato. Restituisce (testo o None, intestazioni da ricordare)."""
    with db.connect(path) as con:
        old = con.execute("SELECT etag, modified FROM http_cache WHERE url=?", (url,)).fetchone()
    ask = {}
    if old and old["etag"]:
        ask["If-None-Match"] = old["etag"]
    if old and old["modified"]:
        ask["If-Modified-Since"] = old["modified"]
    if _down["n"] >= MAX_DOWN:
        raise src.SourceError("sito non raggiungibile: tentativo saltato")
    try:
        r = src.fetch(url, headers=ask, **kw)
    except src.SourceError as e:
        if e.status is None or e.status == 429 or e.status >= 500:
            _down["n"] += 1
        raise
    _down["n"] = 0
    if r.status_code == 304:
        return None, None
    h = getattr(r, "headers", None) or {}
    tag, mod = h.get("ETag"), h.get("Last-Modified")
    return src.decode(r.content), ((url, tag, mod) if tag or mod else None)


def _main_results(path, lg, season, report, **kw):
    """Campionati principali: un file per stagione, con due fonti di riserva per i 5 maggiori."""
    for s in [src.previous_season(season, n) for n in range(PAST_SEASONS, 0, -1)] + [season]:
        old = s != season
        if old and db.is_done(lg, s, path):
            continue
        source, got = f"football-data.co.uk {s}", False
        try:
            text, head = _get(path, src.season_url(lg, s), **kw)
            if text is None:
                report.append(_same(path, lg, source))
                continue
            played, upcoming, issues = src.parse_co_uk(text, {lg}, s)
            report.append(_save(path, lg, source, played, upcoming, issues, s if old and played else None, head))
            got = bool(played)
        except src.SourceError as e:
            report.append(_fail(path, lg, source, e))
        if not got and "ds" in LEAGUES[lg]:              # prima riserva: stessi dati, tiri compresi
            source = f"football-datasets {s}"
            try:
                played, _, issues = src.parse_datasets(src.datasets_csv(lg, s, **kw), lg, s)
                report.append(_save(path, lg, source, played, [], issues, s if old and played else None))
                got = bool(played)
            except src.SourceError as e:
                report.append(_fail(path, lg, source, e))
        if not got and old and "of" in LEAGUES[lg]:      # seconda riserva: solo gol
            source = f"openfootball {s}"
            try:
                played, _, issues = src.parse_openfootball(src.openfootball(lg, s, **kw), lg, s,
                                                           learned=db.learned_names(lg, path))
                report.append(_save(path, lg, source, played, [], issues))
            except src.SourceError as e:
                report.append(_fail(path, lg, source, e))


def _extra_results(path, lg, now, report, **kw):
    """Campionati extra: un solo file con tutte le stagioni."""
    try:
        text, head = _get(path, src.season_url(lg, ""), **kw)
        if text is None:
            report.append(_same(path, lg, "football-data.co.uk"))
            return
        since = now.replace(tzinfo=None) - timedelta(days=EXTRA_DAYS)
        played, _, issues = src.parse_extra(text, since)
        report.append(_save(path, lg, "football-data.co.uk", played, [], issues, headers=head))
    except src.SourceError as e:
        report.append(_fail(path, lg, "football-data.co.uk", e))


def _learn(path, lg, other: list[tuple]) -> None:
    """Riconosce le squadre confrontando i risultati delle due fonti."""
    res = db.get_results(lg, path)
    if res.empty or not other:
        return
    official = [(datetime.strptime(r.date, "%Y-%m-%d").toordinal(), r.home_team, r.away_team, int(r.home_goals),
                 int(r.away_goals)) for r in res.itertuples()]
    found = names.learn(official, other)
    with db.connect(path) as con:
        con.executemany("INSERT OR REPLACE INTO team_names VALUES (?, ?, ?)", [(lg, k, v) for k, v in found.items()])


def _calendar(path, lg, season, report, api_key, **kw):
    known = set(db.get_results(lg, path).home_team)
    jobs = []
    if "of" in LEAGUES[lg]:
        jobs.append(("openfootball calendario", lambda s: src.openfootball(lg, s, **kw),
                     src.parse_openfootball, src.openfootball_results, True))
    if api_key and "fdorg" in LEAGUES[lg]:
        jobs.append(("football-data.org", lambda s: src.fdorg(lg, s, api_key, **kw),
                     src.parse_fdorg, src.fdorg_results, False))
    for source, get, parse, results, older in jobs:
        try:
            data = get(season)
            learned = db.learned_names(lg, path)
            out = parse(data, lg, season, known, learned)
            if any("non riconosciuta" in i for i in out[2]):
                other = results(data)
                if older:      # con la stagione scorsa si riconoscono anche i nomi con poche partite
                    try:
                        other += results(get(src.previous_season(season)))
                    except src.SourceError:
                        pass
                _learn(path, lg, other)
                out = parse(data, lg, season, known, db.learned_names(lg, path))
            report.append(_save(path, lg, source, *out))
        except src.SourceError as e:
            report.append(_fail(path, lg, source, e))


def _next_matches(path, leagues, report, **kw):
    """Prossime partite con quote Bet365: due file per tutti i campionati."""
    for kind, url in src.FIXTURE_URLS.items():
        mine = [lg for lg in leagues if ("en" in LEAGUES[lg]) == (kind == "extra")]
        if not mine:
            continue
        try:
            text = src.decode(src.fetch(url, **kw).content)
            _, upcoming, _ = src.parse_extra(text) if kind == "extra" else src.parse_co_uk(text, set(mine))
        except src.SourceError as e:
            report += [_fail(path, lg, "quote Bet365", e) for lg in mine]
            continue
        for lg in mine:
            rows = [u for u in upcoming if u["league"] == lg]
            report.append(_save(path, lg, "quote Bet365", [], rows, [], partial=True) if rows
                          else _same(path, lg, "quote Bet365", "non ancora pubblicate"))


def update_all(leagues=None, path=None, now: datetime | None = None, api_key: str | None = None,
               progress=lambda text, frac: None, **fetch_kw) -> list[dict]:
    """Aggiorna risultati, calendario e quote. Restituisce un rapporto per fonte."""
    leagues = list(leagues or LEAGUES)
    now = now or datetime.now(src.ROME)
    api_key = api_key if api_key is not None else os.getenv("FOOTBALL_API_KEY", "").strip()
    season = src.season_of(now)
    db.backup(path)
    _down["n"] = 0
    report: list[dict] = []
    for i, lg in enumerate(leagues):
        progress(f"{names.label(lg)}: risultati e calendario", i / (len(leagues) + 1))
        if "en" in LEAGUES[lg]:
            _extra_results(path, lg, now, report, **fetch_kw)
            if lg == "BRA":
                _calendar(path, lg, f"A{now.year}", report, api_key, **fetch_kw)
        else:
            _main_results(path, lg, season, report, **fetch_kw)
            _calendar(path, lg, season, report, api_key, **fetch_kw)
    progress("Prossime partite e quote Bet365", len(leagues) / (len(leagues) + 1))
    _next_matches(path, leagues, report, **fetch_kw)
    progress("Fatto", 1.0)
    return report
