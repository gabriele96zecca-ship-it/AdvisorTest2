"""Mette insieme archivio e motore: 'dammi i pronostici della prossima giornata'."""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from . import database as db
from . import engine
from .names import LEAGUES
from .sources import ROME, previous_season

MAX_MATCHES = 10
STALE_DAYS = 4    # dopo quanti giorni un risultato mancante e' sospetto
STALE_MATCHES = 5
MIN_LEFT = 4      # sotto questa soglia la giornata in corso e' considerata quasi finita


def upcoming(league: str, path=None, now: datetime | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Tutte le partite ancora da giocare, con gli avvisi sul calendario."""
    now = pd.Timestamp(now or datetime.now(ROME)).tz_convert(ROME)
    up = db.get_upcoming_matches(league, path)
    if up.empty:
        return up, ["Nessuna partita in calendario."]
    up["kickoff"] = pd.to_datetime(up.kickoff, utc=True).dt.tz_convert(ROME)
    # mezzanotte = orario sconosciuto: vale fino a fine giornata
    no_time = (up.time_confirmed == 0) & (up.kickoff.dt.hour == 0) & (up.kickoff.dt.minute == 0)
    future = (up.kickoff > now) | (no_time & (up.kickoff >= now.normalize()))
    notes, lost = [], up[~future]
    if len(lost):
        notes.append(f"{len(lost)} partite hanno la data passata ma nessun risultato in archivio (appena giocate o "
                     "rinviate): " + ", ".join(f"{r.home_team}-{r.away_team}" for r in lost.tail(4).itertuples())
                     + ("..." if len(lost) > 4 else ""))
    up = up[future].sort_values(["kickoff", "home_team"]).reset_index(drop=True)
    if up.empty:
        notes.append("Nessuna partita futura in calendario.")
    return up, notes


def is_stale(league: str, path=None, now: datetime | None = None) -> bool:
    """Vero se mancano i risultati di almeno 5 partite che dovevano essere giocate da 4+ giorni.

    Non si guarda da quanto manca l'ultimo risultato: durante la sosta invernale
    sarebbe un falso allarme.
    """
    now = pd.Timestamp(now or datetime.now(ROME)).tz_convert(ROME)
    up = db.get_upcoming_matches(league, path)
    if up.empty:
        return False
    return int((pd.to_datetime(up.kickoff, utc=True) < now - pd.Timedelta(days=STALE_DAYS)).sum()) >= STALE_MATCHES


def matchdays(up: pd.DataFrame, limit: int = 4) -> list[int]:
    """Giornate con partite da giocare, in ordine di data della prima partita."""
    if up.empty:
        return []
    first = up.dropna(subset=["matchday"]).groupby("matchday").kickoff.min().sort_values()
    return [int(m) for m in first.index[:limit]]


def next_matchday(league: str, path=None, now: datetime | None = None,
                  matchday: int | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Partite della prossima giornata (massimo 10) o della giornata richiesta.

    La prossima giornata e' la prima con almeno 4 partite ancora da giocare: un
    recupero isolato o l'ultimo posticipo non nascondono il turno completo.
    """
    up, notes = upcoming(league, path, now)
    if up.empty:
        return up, notes
    if matchday is None:
        left = up.matchday.value_counts()
        days = matchdays(up, 99)
        matchday = next((m for m in days if left[m] >= MIN_LEFT), days[0] if days else None)
    if matchday is not None:
        up = up[up.matchday == matchday]
    up = up.head(MAX_MATCHES).reset_index(drop=True)
    if (up.time_confirmed == 0).any():
        notes.append("Le partite con * hanno data o orario provvisori: controlla il calendario ufficiale.")
    return up, notes


def predict_league(league: str, path=None, now: datetime | None = None,
                   matchday: int | None = None) -> dict:
    """Pronostici della prossima giornata di un campionato."""
    now = now or datetime.now(ROME)
    fixtures, notes = next_matchday(league, path, now, matchday)
    out = {"league": league, "name": LEAGUES[league]["name"], "matches": [], "notes": notes,
           "matchday": None, "last_result": None, "n_history": 0, "season": None,
           "stale": is_stale(league, path, now)}
    if fixtures.empty:
        return out
    results = db.get_results(league, path)
    season = out["season"] = fixtures.season.iloc[0]
    out["n_history"] = len(results)
    if len(results):
        out["last_result"] = results.date.max()
    md = fixtures.matchday.dropna()
    out["matchday"] = int(md.mode().iloc[0]) if len(md) else None

    teams = sorted(set(fixtures.home_team) | set(fixtures.away_team))
    last_year = results[results.season == previous_season(season)]
    previous = set(last_year.home_team)
    promoted = {t for t in teams if t not in previous} if len(previous) >= 16 else set()
    try:
        model = engine.fit_league(results, teams, pd.Timestamp(now.date()), promoted=promoted)
    except ValueError as e:
        out["notes"].append(str(e))
        return out
    out["home_advantage"] = model.home_advantage
    unseen = [t for t in teams if not ((results.home_team == t) | (results.away_team == t)).any()]
    if unseen:
        out["notes"].append("Senza storico, stimate come neopromosse medie: " + ", ".join(unseen))
    if out["stale"]:
        out["notes"].insert(0, f"ATTENZIONE: i risultati sono fermi al {pd.Timestamp(out['last_result']):%d/%m/%Y}. "
                               "I pronostici ignorano le partite successive: non usarli finché non si aggiornano.")
    for row in fixtures.to_dict("records"):
        row = {k: (None if not isinstance(v, str) and pd.isna(v) else v) for k, v in row.items()}
        p = engine.predict_match(row, model)
        out["matches"].append({**p, "league": league, "kickoff": row["kickoff"], "matchday": row["matchday"],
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
