"""Aggiornamento sicuro: prima si scarica e si controlla, poi si scrive.

Se una fonte fallisce o restituisce zero partite, i dati gia' salvati restano
dove sono e il motivo finisce nel registro.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from . import database as db
from . import sources as src
from .names import LEAGUES

PAST_SEASONS = 3


def load_env(path: Path | None = None) -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(path or db.ROOT / ".env")


def _save(path, league, source, played, upcoming, issues, http=200):
    note = f"{len(issues)} righe scartate: " + "; ".join(issues[:3]) if issues else ""
    if not played and not upcoming:
        with db.connect(path) as con:
            db.log(con, league, source, False, http, message=note or "0 partite ricevute: dati precedenti conservati")
        return {"league": league, "source": source, "ok": False, "results": 0, "fixtures": 0, "odds": 0,
                "message": note or "nessuna partita ricevuta, dati precedenti conservati"}
    n_odds = sum(1 for r in upcoming if r.get("B365H"))
    with db.connect(path) as con:
        db.upsert_results(con, played)
        db.upsert_fixtures(con, upcoming)
        db.log(con, league, source, True, http, len(played), len(upcoming), n_odds, note)
    return {"league": league, "source": source, "ok": True, "results": len(played),
            "fixtures": len(upcoming), "odds": n_odds, "message": note}


def _fail(path, league, source, err: src.SourceError):
    with db.connect(path) as con:
        db.log(con, league, source, False, err.status, message=str(err))
    return {"league": league, "source": source, "ok": False, "results": 0, "fixtures": 0, "odds": 0,
            "message": str(err)}


def update_all(leagues=None, path=None, now: datetime | None = None, api_key: str | None = None,
               progress=lambda text, frac: None, **fetch_kw) -> list[dict]:
    """Aggiorna risultati, calendario e quote. Restituisce un rapporto per fonte."""
    leagues = list(leagues or LEAGUES)
    now = now or datetime.now(src.ROME)
    api_key = api_key if api_key is not None else os.getenv("FOOTBALL_API_KEY", "").strip()
    season = src.season_of(now)
    db.backup(path)
    report = []

    for i, lg in enumerate(leagues):
        progress(f"{LEAGUES[lg]['name']}: risultati e calendario", i / (len(leagues) + 1))
        # 1) risultati: stagioni passate solo se mancano, stagione in corso sempre
        for s in [src.previous_season(season, n) for n in range(PAST_SEASONS, 0, -1)] + [season]:
            if s != season and db.count_results(lg, s, path) >= 300:
                continue
            try:
                played, upcoming, issues = src.parse_co_uk(src.season_csv(lg, s, **fetch_kw), {lg})
                res = _save(path, lg, f"football-data.co.uk {s}", played, upcoming, issues)
                got = bool(played)
            except src.SourceError as e:
                res, got = _fail(path, lg, f"football-data.co.uk {s}", e), False
            report.append(res)
            if not got:                      # prima riserva: stessi dati, tiri compresi
                try:
                    played, _, issues = src.parse_datasets(src.datasets_csv(lg, s, **fetch_kw), lg, s)
                    report.append(_save(path, lg, f"football-datasets {s}", played, [], issues))
                    got = bool(played)
                except src.SourceError as e:
                    report.append(_fail(path, lg, f"football-datasets {s}", e))
            if not got and s != season:      # seconda riserva: solo gol
                try:
                    played, _, issues = src.parse_openfootball(src.openfootball(lg, s, **fetch_kw), lg, s)
                    report.append(_save(path, lg, f"openfootball {s}", played, [], issues))
                except src.SourceError as e:
                    report.append(_fail(path, lg, f"openfootball {s}", e))

        known = set(db.get_results(lg, path).home_team)
        # 2) calendario (e, dove servono, risultati) della stagione in corso
        try:
            played, upcoming, issues = src.parse_openfootball(src.openfootball(lg, season, **fetch_kw), lg, season, known)
            report.append(_save(path, lg, "openfootball calendario", played, upcoming, issues))
        except src.SourceError as e:
            report.append(_fail(path, lg, "openfootball calendario", e))
        if api_key:
            try:
                played, upcoming, issues = src.parse_fdorg(src.fdorg(lg, season, api_key, **fetch_kw), lg, season, known)
                report.append(_save(path, lg, "football-data.org", played, upcoming, issues))
            except src.SourceError as e:
                report.append(_fail(path, lg, "football-data.org", e))

    # 3) quote Bet365 del prossimo turno: un solo file per tutti i campionati
    progress("Quote Bet365", len(leagues) / (len(leagues) + 1))
    try:
        _, upcoming, issues = src.parse_co_uk(src.fixtures_csv(**fetch_kw), set(leagues))
        for lg in leagues:
            mine = [u for u in upcoming if u["league"] == lg]
            if mine:
                report.append(_save(path, lg, "quote Bet365", [], mine, []))
            else:
                with db.connect(path) as con:
                    db.log(con, lg, "quote Bet365", True, 200, message="non ancora pubblicate")
                report.append({"league": lg, "source": "quote Bet365", "ok": True, "results": 0,
                               "fixtures": 0, "odds": 0, "message": "non ancora pubblicate"})
    except src.SourceError as e:
        report += [_fail(path, lg, "quote Bet365", e) for lg in leagues]
    progress("Fatto", 1.0)
    return report
