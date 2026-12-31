"""Mette insieme archivio e motore: 'dammi i pronostici della prossima giornata'."""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from . import database as db
from . import engine
from .names import LEAGUES, every_name, label
from .sources import ROME

MAX_MATCHES = 16  # il turno piu' lungo (MLS) ha 15 partite
STALE_DAYS = 4    # dopo quanti giorni un risultato mancante e' sospetto
STALE_MATCHES = 5
MIN_LEFT = 4      # sotto questa soglia la giornata in corso e' considerata quasi finita
ROUND_HOURS = 96  # senza numero di giornata: un turno va dalla prima partita a 4 giorni dopo


def upcoming(league: str, path=None, now: datetime | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Tutte le partite ancora da giocare, con gli avvisi sul calendario."""
    now = pd.Timestamp(now or datetime.now(ROME)).tz_convert(ROME)
    up = db.get_upcoming_matches(league, path)
    if up.empty:
        return up, []
    up["kickoff"] = pd.to_datetime(up.kickoff, utc=True).dt.tz_convert(ROME)
    # mezzanotte = orario sconosciuto: vale fino a fine giornata
    no_time = (up.time_confirmed == 0) & (up.kickoff.dt.hour == 0) & (up.kickoff.dt.minute == 0)
    future = (up.kickoff > now) | (no_time & (up.kickoff >= now.normalize()))
    notes, lost = [], up[~future]
    if len(lost):
        notes.append(f"{len(lost)} partite hanno la data passata ma nessun risultato in archivio (appena giocate o "
                     "rinviate): " + ", ".join(f"{r.home_team}-{r.away_team}" for r in lost.tail(4).itertuples())
                     + ("..." if len(lost) > 4 else ""))
    return up[future].sort_values(["kickoff", "home_team"]).reset_index(drop=True), notes


def is_stale(league: str, path=None, now: datetime | None = None) -> bool:
    """Vero se i risultati hanno smesso di arrivare.

    Si guardano le partite in programma da 4 a 18 giorni fa: se ne mancano almeno 5 e
    sono la meta' o piu' del totale, la fonte e' ferma. Qualche rinvio per maltempo o la
    sosta invernale non bastano a far scattare l'allarme.
    """
    today = pd.Timestamp(now or datetime.now(ROME)).tz_convert(ROME).tz_localize(None).normalize()
    up = db.get_upcoming_matches(league, path)
    if up.empty:
        return False
    first, last = today - pd.Timedelta(days=STALE_DAYS + 14), today - pd.Timedelta(days=STALE_DAYS)
    day = pd.to_datetime(up.kickoff.str[:10])
    missing = int(((day >= first) & (day <= last)).sum())
    res = db.get_results(league, path)
    got = int(((pd.to_datetime(res.date) >= first) & (pd.to_datetime(res.date) <= last)).sum()) if len(res) else 0
    return missing >= max(STALE_MATCHES, got)


def matchdays(up: pd.DataFrame, limit: int = 4) -> list[int]:
    """Giornate con partite da giocare, in ordine di data della prima partita."""
    if up.empty:
        return []
    first = up.dropna(subset=["matchday"]).groupby("matchday").kickoff.min().sort_values()
    return [int(m) for m in first.index[:limit]]


def next_matchday(league: str, path=None, now: datetime | None = None,
                  matchday: int | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Partite della prossima giornata o della giornata richiesta.

    La prossima giornata e' la prima con almeno 4 partite ancora da giocare: un
    recupero isolato o l'ultimo posticipo non nascondono il turno completo. Dove il
    numero di giornata non c'e', il turno sono le partite dei prossimi 4 giorni dalla
    prima, al massimo una per squadra.
    """
    up, notes = upcoming(league, path, now)
    if up.empty:
        return up, notes
    days = matchdays(up, 99)
    if matchday is None and days:
        left = up.matchday.value_counts()
        matchday = next((m for m in days if left[m] >= MIN_LEFT), days[0])
    if matchday is not None:
        up = up[up.matchday == matchday]
    else:
        up = up[up.kickoff <= up.kickoff.iloc[0] + pd.Timedelta(hours=ROUND_HOURS)]
        busy, keep = set(), []
        for r in up.itertuples():
            free = not {r.home_team, r.away_team} & busy
            keep.append(free)
            if free:
                busy |= {r.home_team, r.away_team}
        up = up[keep]
    up = up.head(MAX_MATCHES).reset_index(drop=True)
    if (up.time_confirmed == 0).any():
        notes.append("Dove l'ora è da confermare anche la data può cambiare: controlla il calendario ufficiale.")
    return up, notes


def newcomers(league: str, season: str, results: pd.DataFrame, teams: set[str], path=None) -> tuple[set[str], set[str]]:
    """Squadre che l'anno prima non erano nel campionato: (neopromosse, retrocesse dall'alto)."""
    order = [s for s in results.groupby("season").date.min().sort_values().index if s != season]
    previous = set(results[results.season == order[-1]].home_team) if order else set()
    if len(previous) < 8:
        return set(), set()
    new, down = {t for t in teams if t not in previous}, set()
    upper = LEAGUES[league].get("up")
    if new and upper:
        above = db.get_results(upper, path)
        down = new & set(above[above.season == order[-1]].home_team)
    return new - down, down


def predict_league(league: str, path=None, now: datetime | None = None,
                   matchday: int | None = None) -> dict:
    """Pronostici della prossima giornata di un campionato."""
    now = now or datetime.now(ROME)
    fixtures, notes = next_matchday(league, path, now, matchday)
    results = db.get_results(league, path)
    out = {"league": league, "name": label(league), "country": LEAGUES[league]["country"], "matches": [],
           "notes": notes, "matchday": None, "last_result": results.date.max() if len(results) else None,
           "n_history": len(results), "season": None, "stale": is_stale(league, path, now)}
    if fixtures.empty:
        last = pd.Timestamp(out["last_result"]) if out["last_result"] else None
        if last is None:
            out["notes"].append("Nessun dato scaricato per questo campionato.")
        elif (pd.Timestamp(now.date()) - last).days > 40:
            out["notes"].append(f"Campionato fermo: l'ultima partita è del {last:%d/%m/%Y}.")
        else:
            out["notes"].append("Le prossime partite non sono ancora pubblicate. Di solito escono il venerdì "
                                "per il fine settimana e il martedì per i turni infrasettimanali.")
        return out
    season = out["season"] = fixtures.season.iloc[0]
    md = fixtures.matchday.dropna()
    out["matchday"] = int(md.mode().iloc[0]) if len(md) else None

    playing = set(fixtures.home_team) | set(fixtures.away_team)
    teams = playing | set(results[results.season == season].home_team)
    promoted, relegated = newcomers(league, season, results, teams, path)
    try:
        model = engine.fit_league(results, sorted(teams), pd.Timestamp(now.date()), promoted=promoted,
                                  relegated=relegated, season=season)
    except ValueError as e:
        out["notes"].append(str(e))
        return out
    out["home_advantage"] = model.home_advantage
    out["with_shots"] = model.params.sot_weight > 0
    seen = set(results.home_team) | set(results.away_team)
    unseen = sorted(playing - seen)
    if unseen:
        out["notes"].append("Senza storico, stimate come neopromosse medie: " + ", ".join(unseen))
    if out["stale"]:
        out["notes"].insert(0, f"ATTENZIONE: i risultati sono fermi al {pd.Timestamp(out['last_result']):%d/%m/%Y}. "
                               "I pronostici ignorano le partite successive: non usarli finché non si aggiornano.")
    learned = db.learned_names(league, path)
    for row in fixtures.to_dict("records"):
        row = {k: (None if not isinstance(v, str) and pd.isna(v) else v) for k, v in row.items()}
        p = engine.predict_match(row, model)
        out["matches"].append({**p, "league": league, "kickoff": row["kickoff"], "matchday": row["matchday"],
                               "names": [every_name(league, row[k], learned) for k in ("home_team", "away_team")],
                               "time_confirmed": bool(row["time_confirmed"])})
    return out


def summary_table(pred: dict) -> pd.DataFrame:
    """Una riga per partita con tutti i mercati (percentuali 0-100)."""
    rows = []
    for m in pred["matches"]:
        r = {"Campionato": pred["name"], "Data": f"{m['kickoff']:%d/%m/%Y}",
             "Ora": f"{m['kickoff']:%H:%M}" if m["time_confirmed"] else "da confermare",
             "Partita": f"{m['home_team']} - {m['away_team']}",
             "Pronostico": m["pick"], "Prob. %": round(100 * m["pick_prob"], 1),
             "Solidità stima": m["confidence"]}
        r.update({k: round(100 * m["probs"][k], 1) for k in engine.MARKETS})
        r["Risultati esatti"] = ", ".join(f"{s} {100 * p:.0f}%" for s, p in m["scores"][:3])
        r["Gol attesi"] = f"{m['lambda_home']:.2f} - {m['lambda_away']:.2f}"
        for tag in ("1", "X", "2"):
            r[f"Quota B365 {tag}"] = m[f"Odds_{tag}"]
            r[f"EV {tag} %"] = None if m[f"EV_{tag}"] is None else round(100 * m[f"EV_{tag}"], 1)
        rows.append(r)
    return pd.DataFrame(rows)
