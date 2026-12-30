"""Registro pubblico dei pronostici (storico/pronostici.csv).

Una giornata viene scritta UNA volta, prima che inizi, e non si modifica piu': il
bilancio mostrato e' quindi reale. Serve anche a non mandare due volte lo stesso avviso.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

from . import database as db
from . import engine
from .sources import ROME

FILE = db.ROOT / "storico" / "pronostici.csv"
FIELDS = ["registrato", "league", "season", "matchday", "kickoff", "home_team", "away_team",
          "pick", "prob", "p1", "pX", "p2", "over25", "gg"]
ANTICIPO = timedelta(hours=30)
ORE = range(8, 22)        # niente avvisi di notte


def leggi(path: Path | None = None) -> list[dict]:
    path = Path(path or FILE)
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def registra(preds: list[dict], now: datetime | None = None, path: Path | None = None) -> list[dict]:
    """Scrive le giornate che iniziano entro 30 ore. Restituisce quelle nuove."""
    now, path = now or datetime.now(ROME), Path(path or FILE)
    if now.hour not in ORE:
        return []
    fatte = {(r["league"], r["season"], r["matchday"]) for r in leggi(path)}
    nuove, righe = [], []
    for p in preds:
        chiave = (p["league"], p["season"], str(p["matchday"] or ""))
        if not p["matches"] or p["stale"] or p["matchday"] is None or chiave in fatte:
            continue
        if min(m["kickoff"] for m in p["matches"]) - now > ANTICIPO:
            continue
        nuove.append(p)
        for m in p["matches"]:
            q = m["probs"]
            righe.append(dict(zip(FIELDS, [
                now.isoformat(timespec="minutes"), *chiave, m["kickoff"].isoformat(timespec="minutes"),
                m["home_team"], m["away_team"], m["pick"], *(f"{v:.4f}" for v in (
                    m["pick_prob"], q["1"], q["X"], q["2"], q["O2.5"], q["GG"]))])))
    if righe:
        path.parent.mkdir(parents=True, exist_ok=True)
        nuovo = not path.exists() or path.stat().st_size == 0
        with path.open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, FIELDS, lineterminator="\n")
            if nuovo:
                w.writeheader()
            w.writerows(righe)
    return nuove


def bilancio(league: str, db_path=None, path: Path | None = None) -> dict:
    """Quanti pronostici principali registrati sono usciti davvero."""
    res = {(r.season, r.home_team, r.away_team): (int(r.home_goals), int(r.away_goals))
           for r in db.get_results(league, db_path).itertuples()}
    n = won = 0
    for r in leggi(path):
        gol = res.get((r["season"], r["home_team"], r["away_team"]))
        if r["league"] != league or gol is None:
            continue
        x, y = (min(g, engine.MAX_GOALS) for g in gol)
        n += 1
        won += bool(engine._MASKS[r["pick"]][x, y])
    return {"n": n, "won": won}
