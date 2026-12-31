"""Registro pubblico dei pronostici (storico/pronostici.csv).

Una partita viene scritta UNA volta, prima che inizi, e non si modifica piu': il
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


def _giorno(testo: str) -> datetime:
    return datetime.fromisoformat(testo[:10])


def registra(preds: list[dict], now: datetime | None = None, path: Path | None = None) -> list[dict]:
    """Scrive le partite dei turni che iniziano entro 30 ore. Restituisce solo quelle nuove."""
    now, path = now or datetime.now(ROME), Path(path or FILE)
    if now.hour not in ORE:
        return []
    fatte: dict[tuple, list[datetime]] = {}
    for r in leggi(path):
        fatte.setdefault((r["league"], r["home_team"], r["away_team"]), []).append(_giorno(r["kickoff"]))
    nuove, righe = [], []
    for p in preds:
        if not p["matches"] or p["stale"] or min(m["kickoff"] for m in p["matches"]) - now > ANTICIPO:
            continue
        # stessa partita gia' registrata: anche se nel frattempo e' slittata di qualche giorno
        partite = [m for m in p["matches"] if not any(
            abs((_giorno(m["kickoff"].isoformat()) - g).days) <= 20
            for g in fatte.get((p["league"], m["home_team"], m["away_team"]), ()))]
        if not partite:
            continue
        nuove.append({**p, "matches": partite})
        for m in partite:
            q = m["probs"]
            righe.append(dict(zip(FIELDS, [
                now.isoformat(timespec="minutes"), p["league"], p["season"], str(p["matchday"] or ""),
                m["kickoff"].isoformat(timespec="minutes"),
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
    """Quanti pronostici principali registrati sono usciti davvero.

    Vale il primo risultato fra le due squadre dal giorno della registrazione in poi.
    """
    mie = [r for r in leggi(path) if r["league"] == league]
    res: dict[tuple, list[tuple]] = {}
    if mie:
        for r in db.get_results(league, db_path).itertuples():
            res.setdefault((r.home_team, r.away_team), []).append((r.date, int(r.home_goals), int(r.away_goals)))
    n = won = 0
    usati = set()
    for r in mie:
        dopo = sorted(x for x in res.get((r["home_team"], r["away_team"]), ()) if x[0] >= r["registrato"][:10])
        if not dopo or (r["home_team"], r["away_team"], dopo[0][0]) in usati:
            continue
        usati.add((r["home_team"], r["away_team"], dopo[0][0]))
        x, y = (min(g, engine.MAX_GOALS) for g in dopo[0][1:])
        n += 1
        won += bool(engine._MASKS[r["pick"]][x, y])
    return {"n": n, "won": won}
