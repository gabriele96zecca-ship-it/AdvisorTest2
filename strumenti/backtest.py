"""Verifica onesta del motore sulle partite gia' giocate in archivio.

Per ogni settimana il modello viene ristimato usando SOLO le partite precedenti,
poi si confrontano le previsioni con quello che e' successo davvero.

    python strumenti/backtest.py                 (stagione scorsa + in corso)
    python strumenti/backtest.py --stagioni 2526 --campionati I1 E0
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from calibro import database as db            # noqa: E402
from calibro import engine                    # noqa: E402
from calibro.names import BIG5, LEAGUES       # noqa: E402
from calibro.service import newcomers         # noqa: E402


def run(results: pd.DataFrame, seasons: list[str], params=None, path=None) -> pd.DataFrame:
    hist = engine.clean_history(results)
    out = []
    for s in seasons:
        cur = hist[hist.season == s]
        if cur.empty:
            continue
        teams = sorted(set(cur.home_team) | set(cur.away_team))
        promoted, relegated = newcomers(cur.league.iloc[0], s, hist[hist.date <= cur.date.max()], set(teams), path)
        for _, week in cur.groupby((cur.date - pd.Timedelta(days=1)).dt.to_period("W")):
            try:
                model = engine.fit_league(hist, teams, week.date.min(), params, promoted, clean=False,
                                          relegated=relegated, season=s)
            except ValueError:
                continue
            league = engine.markets_from_matrix(engine.score_matrix(model.avg_home, model.avg_away, model.params.rho))
            for r in week.to_dict("records"):
                lh, la = engine.expected_goals(model, r["home_team"], r["away_team"])
                p = engine.markets_from_matrix(engine.score_matrix(lh, la, model.params.rho))
                x, y = min(int(r["home_goals"]), engine.MAX_GOALS), min(int(r["away_goals"]), engine.MAX_GOALS)
                won = {k: bool(m[x, y]) for k, m in engine._MASKS.items()}
                pick = engine.main_pick(p, league)
                row = {"league": r["league"], "season": s, "pick": pick, "pick_p": p[pick], "pick_ok": won[pick],
                       "sign_ok": won[max("1X2", key=lambda k: p[k])],
                       "ou_ok": won["O2.5"] == (p["O2.5"] >= .5), "gg_ok": won["GG"] == (p["GG"] >= .5),
                       "ll": -np.log(next(p[k] for k in "1X2" if won[k])), "ll_book": np.nan, "bets": 0, "profit": 0.0}
                odds = [r.get(c) for c in ("B365H", "B365D", "B365A")]
                if engine.valid_odds(*odds):
                    book = dict(zip("1X2", engine.no_vig(*odds)))
                    row["ll_book"] = -np.log(next(book[k] for k in "1X2" if won[k]))
                    for k, o in zip("1X2", odds):
                        if p[k] * o - 1 > 0:
                            row["bets"] += 1
                            row["profit"] += o - 1 if won[k] else -1
                out.append(row)
    return pd.DataFrame(out)


def show(d: pd.DataFrame) -> None:
    print(f"Partite verificate:            {len(d)}")
    print(f"Pronostico principale centrato: {d.pick_ok.mean():.1%} (previsto {d.pick_p.mean():.1%})")
    print(f"Segno 1X2 centrato:             {d.sign_ok.mean():.1%}")
    print(f"Over/Under 2.5 centrato:        {d.ou_ok.mean():.1%}")
    print(f"GG/NG centrato:                 {d.gg_ok.mean():.1%}")
    b = d.dropna(subset=["ll_book"])
    if len(b):
        print(f"\nConfronto con Bet365 su {len(b)} partite (errore logaritmico, piu' basso = meglio)")
        print(f"  modello {b.ll.mean():.4f}   Bet365 {b.ll_book.mean():.4f}")
        if b.bets.sum():
            print(f"  puntando 1 euro su ogni EV positivo: {int(b.bets.sum())} giocate, resa {b.profit.sum() / b.bets.sum():+.1%}")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--campionati", nargs="*", default=list(BIG5), help=f"codici: {' '.join(LEAGUES)}")
    a.add_argument("--stagioni", nargs="*")
    a.add_argument("--db")
    a = a.parse_args()
    parts = []
    for lg in a.campionati:
        res = db.get_results(lg, a.db)
        if res.empty:
            print(f"{lg}: nessun dato, prima aggiorna dall'app")
            continue
        parts.append(run(res, a.stagioni or list(res.groupby("season").date.min().sort_values().index[-2:]), path=a.db))
    if parts:
        tutte = pd.concat(parts, ignore_index=True)
        show(tutte)
        if len(a.campionati) > 1:
            t = tutte.groupby("league").agg(partite=("pick_ok", "size"), principale=("pick_ok", "mean"), segno=("sign_ok", "mean"))
            print("\n" + t.round(3).to_string())
