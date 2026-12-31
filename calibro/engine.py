"""Motore predittivo.

Catena di calcolo (tutti i coefficienti sono in ``Params`` e sono stati scelti
con ``strumenti/backtest.py`` su stagioni passate, non a occhio):

1. Forza delle squadre: regressione di Poisson pesata nel tempo
       log(gol casa)      = base + stagione + casa + attacco[casa]   - difesa[ospite]
       log(gol trasferta) = base + stagione        + attacco[ospite] - difesa[casa]
   Al posto dei gol segnati si usa una miscela: 60% gol veri, 40% gol attesi dai
   tiri in porta. I gol sono pochi e fortunosi, i tiri dicono di piu' sulla forza.
   Le partite recenti pesano di piu' (dimezzamento ogni ``half_life`` giorni) e
   ogni forza e' tirata verso la media del campionato (``ridge``): con pochi dati
   la squadra e' trattata come "media", non come fortissima o scarsissima.
   ``casa`` e' quindi il vantaggio casalingo DINAMICO del singolo campionato.
   ``stagione`` segue le annate in cui in tutto il campionato si segna di piu' o di
   meno (Serie A: 2,43 gol a partita nel 2025/26, 3,11 a dicembre 2026).
2. Forma: ultime 10 partite (poi 5, poi 3, poi media campionato) trasformate in
   rapporti di forza offensiva/difensiva, corretti per casa/trasferta.
   Nei test non migliora la previsione: viene mostrata ma pesa 0 (vedi Params).
3. I gol attesi finali sono la media geometrica pesata di 1 e 2 (``form_weight``).
4. Matrice dei risultati esatti con correzione Dixon-Coles sui punteggi bassi.
   Da QUESTA matrice escono tutti i mercati: sono quindi coerenti fra loro.
5. Monte Carlo: 10.000 simulazioni in cui anche le forze delle squadre vengono
   estratte dalla loro incertezza. Serve a dire quanto la stima e' stabile.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

MAX_GOALS = 12          # la matrice arriva a 12 gol per squadra
MC_RUNS = 10_000
FORM_WINDOWS = (10, 5, 3)


@dataclass(frozen=True)
class Params:
    half_life: float = 240.0      # giorni
    ridge: float = 3.0            # freno sulla forza complessiva (attacco + difesa)
    ridge_goals: float = 25.0     # freno sulla tendenza a fare partite da tanti/pochi gol
    # Quanto contano i tiri in porta rispetto ai gol segnati (0 = solo gol). Tarato sulle
    # stagioni 2021/22-2023/24: 0.3-0.4 e' il punto migliore, oltre 0.5 peggiora.
    sot_weight: float = 0.4
    sot_shrink: float = 1000.0    # tiri "medi" aggiunti alla resa di ogni stagione
    ridge_season: float = 300.0   # freno sull'effetto stagione (annate con piu' o meno gol)
    promoted_att: float = -0.22   # punto di partenza delle neopromosse
    promoted_def: float = -0.20
    relegated: float = 0.15       # punto di partenza di chi scende dalla serie superiore
    # Peso della forma (ultime 10) sui gol attesi. Provato a 0.10, 0.15 e 0.30:
    # la previsione PEGGIORA, perche' il dimezzamento nel tempo tiene gia' conto
    # delle partite recenti. Resta 0: la forma si calcola e si mostra soltanto.
    form_weight: float = 0.0
    form_shrink: float = 10.0     # "partite medie" aggiunte alla forma
    rho: float = -0.08            # correzione Dixon-Coles
    max_age_days: int = 1100      # storico piu' vecchio: ignorato


# --------------------------------------------------------------------------
# 1. Forza delle squadre
# --------------------------------------------------------------------------
@dataclass
class LeagueModel:
    teams: list[str]
    beta: np.ndarray                      # [base, casa, attacco..., difesa..., stagioni...]
    cov: np.ndarray
    params: Params
    form: dict[str, dict]
    avg_home: float
    avg_away: float
    n_matches: int
    ref_date: pd.Timestamp
    effective_n: dict[str, float] = field(default_factory=dict)   # partite pesate per eta'
    season_col: int | None = None         # colonna della stagione in corso, se presente
    index: dict[str, int] = field(default_factory=dict)

    def __post_init__(self):
        self.index = {t: i for i, t in enumerate(self.teams)}

    @property
    def home_advantage(self) -> float:
        """Moltiplicatore dei gol per chi gioca in casa (1.20 = +20%)."""
        return float(math.exp(self.beta[1]))

    @property
    def season_effect(self) -> float:
        return float(self.beta[self.season_col]) if self.season_col is not None else 0.0


def clean_history(df: pd.DataFrame) -> pd.DataFrame:
    """Tiene solo partite con data, squadre e gol validi, senza duplicati."""
    need = ["date", "home_team", "away_team", "home_goals", "away_goals"]
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError(f"Colonne mancanti nello storico: {missing}")
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    for c in ("home_goals", "away_goals"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out = out.dropna(subset=need)
    out = out[(out.home_goals >= 0) & (out.away_goals >= 0)]
    out = out[out.home_team != out.away_team]
    out = out.drop_duplicates(subset=["date", "home_team", "away_team"], keep="last")
    return out.sort_values("date").reset_index(drop=True)


def team_form(hist: pd.DataFrame, team: str, avg_home: float, avg_away: float) -> dict:
    """Ultime 10 partite in ordine cronologico, con ripiego 10 -> 5 -> 3 -> campionato."""
    m = hist[(hist.home_team == team) | (hist.away_team == team)].tail(FORM_WINDOWS[0])
    n = next((w for w in FORM_WINDOWS if len(m) >= w), 0)
    if n == 0:
        avg = (avg_home + avg_away) / 2
        return {"n": 0, "source": "media campionato", "avg_scored": avg,
                "avg_conceded": avg, "goal_diff": 0.0, "att_ratio": 1.0,
                "def_ratio": 1.0, "exp_n": 0.0, "last": ""}
    m = m.tail(n)
    at_home = (m.home_team == team).to_numpy()
    hg, ag = m.home_goals.to_numpy(float), m.away_goals.to_numpy(float)
    scored, conceded = np.where(at_home, hg, ag), np.where(at_home, ag, hg)
    exp_scored = np.where(at_home, avg_home, avg_away)
    exp_conceded = np.where(at_home, avg_away, avg_home)
    letters = "".join("V" if s > c else "N" if s == c else "P" for s, c in zip(scored, conceded))
    return {"n": n, "source": f"ultime {n}", "avg_scored": float(scored.mean()),
            "avg_conceded": float(conceded.mean()),
            "goal_diff": float((scored - conceded).mean()),
            "att_ratio": float(scored.sum() / exp_scored.sum()),
            "def_ratio": float(conceded.sum() / exp_conceded.sum()),
            "exp_n": float(n), "last": letters[-5:]}


def goals_with_shots(hist: pd.DataFrame, w: np.ndarray, years: np.ndarray,
                     params: Params) -> tuple[np.ndarray, np.ndarray]:
    """Gol 'ripuliti' dalla fortuna: 60% gol veri + 40% gol attesi dai tiri in porta.

    Resa = gol per tiro in porta, calcolata a parte per casa e trasferta e per ogni
    stagione. Dove i tiri mancano si usano i gol veri.
    """
    out = []
    for goals, sot in (("home_goals", "home_sot"), ("away_goals", "away_sot")):
        y = hist[goals].to_numpy(float)
        q = pd.to_numeric(hist[sot], errors="coerce").to_numpy(float) if sot in hist else np.full(len(y), np.nan)
        ok = np.isfinite(q) & (q >= 0)
        if params.sot_weight <= 0 or (w[ok] * q[ok]).sum() <= 0:
            out.append(y)
            continue
        mean_rate = (w[ok] * y[ok]).sum() / (w[ok] * q[ok]).sum()
        rate = np.full(len(y), mean_rate)
        for s in set(years[ok]):
            m = ok & (years == s)
            rate[m] = (y[m].sum() + params.sot_shrink * mean_rate) / (q[m].sum() + params.sot_shrink)
        mixed = (1 - params.sot_weight) * y + params.sot_weight * rate * np.where(ok, q, 0.0)
        out.append(np.where(ok, mixed, y))
    return out[0], out[1]


def shots_share(hist: pd.DataFrame) -> float:
    """Quota di partite con i tiri in porta."""
    if "home_sot" not in hist or "away_sot" not in hist or hist.empty:
        return 0.0
    return float((hist.home_sot.notna() & hist.away_sot.notna()).mean())


def fit_league(history: pd.DataFrame, teams: list[str] | None = None,
               ref_date=None, params: Params | None = None,
               promoted: set[str] | None = None, clean: bool = True,
               relegated: set[str] | None = None, season: str | None = None) -> LeagueModel:
    """Stima le forze usando SOLO partite precedenti a ``ref_date``.

    ``season``: stagione delle partite da prevedere. Se lo storico ha la colonna
    ``season`` si usa quella (serve ai campionati che vanno da gennaio a dicembre),
    altrimenti si ricava dalla data.
    """
    hist = clean_history(history) if clean else history
    ref = pd.Timestamp(ref_date) if ref_date is not None else pd.Timestamp.now().normalize()
    age = (ref - hist.date).dt.days
    hist = hist[(hist.date < ref) & (age <= (params or DEFAULT).max_age_days)]
    if len(hist) < 30:
        raise ValueError(f"Storico insufficiente: {len(hist)} partite (ne servono almeno 30)")
    if params is None:      # senza tiri in porta servono i coefficienti tarati sui soli gol
        params = DEFAULT if shots_share(hist) >= 0.5 else GOALS_ONLY

    names = sorted(set(hist.home_team) | set(hist.away_team) | set(teams or []))
    idx = {t: i for i, t in enumerate(names)}
    k = len(names)
    h = hist.home_team.map(idx).to_numpy()
    a = hist.away_team.map(idx).to_numpy()
    w = 0.5 ** ((ref - hist.date).dt.days.to_numpy(float) / params.half_life)
    hg, ag = hist.home_goals.to_numpy(float), hist.away_goals.to_numpy(float)

    # matrice del disegno: prima le righe "gol casa", poi le righe "gol trasferta"
    n = len(hist)
    if season is not None and "season" in hist:
        years, this_year = hist.season.astype(str).to_numpy(), str(season)
    else:
        years, this_year = (hist.date.dt.year - (hist.date.dt.month < 7)).to_numpy(), ref.year - (ref.month < 7)
    seasons = sorted(set(years))
    first_s = 2 + 2 * k
    size = first_s + len(seasons)
    X = np.zeros((2 * n, size))
    r = np.arange(n)
    X[:, 0] = 1.0
    X[r, 1] = 1.0
    X[r, 2 + h] = 1.0
    X[r, 2 + k + a] = -1.0
    X[n + r, 2 + a] = 1.0
    X[n + r, 2 + k + h] = -1.0
    s_col = first_s + np.searchsorted(seasons, years)
    X[r, s_col] = X[n + r, s_col] = 1.0
    y = np.concatenate(goals_with_shots(hist, w, years, params))
    ww = np.concatenate([w, w])

    prior = np.zeros(size)
    for t in promoted or ():
        if t in idx:
            prior[2 + idx[t]] = params.promoted_att
            prior[2 + k + idx[t]] = params.promoted_def
    for t in relegated or ():
        if t in idx:
            prior[2 + idx[t]] = prior[2 + k + idx[t]] = params.relegated
    # Due freni distinti: (attacco + difesa) decide chi vince, (attacco - difesa)
    # decide quanti gol si vedono. Il secondo segnale e' piu' rumoroso.
    pen = np.zeros((size, size))
    pen[0, 0] = pen[1, 1] = 1e-6
    t = np.arange(k)
    pen[2 + t, 2 + t] = pen[2 + k + t, 2 + k + t] = (params.ridge + params.ridge_goals) / 2
    pen[2 + t, 2 + k + t] = pen[2 + k + t, 2 + t] = (params.ridge - params.ridge_goals) / 2
    q = np.arange(first_s, size)
    pen[q, q] = params.ridge_season

    avg_h = float(np.average(hg, weights=w))
    avg_a = float(np.average(ag, weights=w))
    beta = prior.copy()
    beta[0] = math.log(max(avg_a, 0.2))
    beta[1] = math.log(max(avg_h, 0.2) / max(avg_a, 0.2))
    for _ in range(25):
        lam = np.exp(np.clip(X @ beta, -4, 3))
        grad = X.T @ (ww * (y - lam)) - pen @ (beta - prior)
        H = (X * (ww * lam)[:, None]).T @ X + pen
        step = np.linalg.solve(H, grad)
        beta = beta + step
        if np.abs(step).max() < 1e-8:
            break
    # medie gol del campionato riportate al livello della stagione in corso
    season_col = first_s + seasons.index(this_year) if this_year in seasons else None
    shift = (beta[season_col] if season_col is not None else 0.0) - np.average(beta[s_col], weights=w)
    avg_h, avg_a = avg_h * math.exp(shift), avg_a * math.exp(shift)
    form = {t: team_form(hist, t, avg_h, avg_a) for t in (teams or names)}
    eff = np.bincount(h, w, k) + np.bincount(a, w, k)
    return LeagueModel(names, beta, np.linalg.inv(H), params, form, avg_h, avg_a, n, ref,
                       {t: float(eff[i]) for t, i in idx.items()}, season_col)


# --------------------------------------------------------------------------
# 2-3. Gol attesi
# --------------------------------------------------------------------------
def expected_goals(model: LeagueModel, home: str, away: str) -> tuple[float, float]:
    """lambda_home, lambda_away: forza di lungo periodo + forma recente."""
    p, k, b = model.params, len(model.teams), model.beta
    i, j = model.index[home], model.index[away]
    base = b[0] + model.season_effect
    lh = math.exp(base + b[1] + b[2 + i] - b[2 + k + j])
    la = math.exp(base + b[2 + j] - b[2 + k + i])
    if p.form_weight > 0:
        fh, fa = model.form[home], model.form[away]
        s = p.form_shrink

        def ratio(f, key):   # n partite vere + s partite "medie" (rapporto 1)
            return (f["exp_n"] * f[key] + s) / (f["exp_n"] + s)

        fl_h = model.avg_home * ratio(fh, "att_ratio") * ratio(fa, "def_ratio")
        fl_a = model.avg_away * ratio(fa, "att_ratio") * ratio(fh, "def_ratio")
        lh = lh ** (1 - p.form_weight) * fl_h ** p.form_weight
        la = la ** (1 - p.form_weight) * fl_a ** p.form_weight
    return float(np.clip(lh, 0.15, 5.0)), float(np.clip(la, 0.15, 5.0))


# --------------------------------------------------------------------------
# 4. Matrice dei punteggi e mercati
# --------------------------------------------------------------------------
_FACT = np.array([math.factorial(i) for i in range(MAX_GOALS + 1)], float)


def score_matrix(lh: float, la: float, rho: float = 0.0) -> np.ndarray:
    g = np.arange(MAX_GOALS + 1)
    m = np.outer(np.exp(-lh) * lh ** g / _FACT, np.exp(-la) * la ** g / _FACT)
    if rho:
        m[0, 0] *= 1 - lh * la * rho
        m[0, 1] *= 1 + lh * rho
        m[1, 0] *= 1 + la * rho
        m[1, 1] *= 1 - rho
    m = np.clip(m, 0, None)
    return m / m.sum()


_I, _J = np.indices((MAX_GOALS + 1, MAX_GOALS + 1))
_MASKS = {
    "1": _I > _J, "X": _I == _J, "2": _I < _J,
    "1X": _I >= _J, "X2": _I <= _J, "12": _I != _J,
    "GG": (_I > 0) & (_J > 0), "NG": (_I == 0) | (_J == 0),
    **{f"O{x}.5": _I + _J > x for x in (0, 1, 2, 3, 4)},
    **{f"U{x}.5": _I + _J <= x for x in (0, 1, 2, 3, 4)},
}
MARKETS = list(_MASKS)
# Due condizioni nella stessa partita. Si contano sulla matrice dei risultati, non moltiplicando le due
# percentuali: "1" e "Over 2.5" non sono indipendenti.
COMBOS = [(s, g) for s in ("1", "2") for g in ("O1.5", "O2.5", "U3.5", "GG", "NG")] + [("X", "GG"), ("X", "U2.5")] \
    + [(s, g) for s in ("1X", "X2", "12") for g in ("O1.5", "O2.5", "U3.5", "GG")] + [("GG", "O2.5")]


def markets_from_matrix(m: np.ndarray) -> dict[str, float]:
    return {k: float(m[mask].sum()) for k, mask in _MASKS.items()}


def combos_from_matrix(m: np.ndarray) -> dict[str, float]:
    return {f"{a}+{b}": float(m[_MASKS[a] & _MASKS[b]].sum()) for a, b in COMBOS}


def top_scores(m: np.ndarray, n: int = 6) -> list[tuple[str, float]]:
    order = np.argsort(m, axis=None)[::-1][:n]
    return [(f"{i}-{j}", float(m[i, j])) for i, j in (np.unravel_index(o, m.shape) for o in order)]


# --------------------------------------------------------------------------
# 5. Monte Carlo e affidabilita'
# --------------------------------------------------------------------------
def monte_carlo(model: LeagueModel, home: str, away: str, lh: float, la: float,
                runs: int = MC_RUNS, seed: int = 93) -> dict:
    """10.000 partite simulate, ognuna con forze estratte dalla loro incertezza.

    ``stability``: quota di scenari in cui il segno favorito (1, X o 2) resta lo
    stesso. ``low``/``high``: fascia in cui cade la probabilita' del favorito
    nell'80% degli scenari.
    """
    rng = np.random.default_rng(seed)
    k, rho = len(model.teams), model.params.rho
    i, j = model.index[home], model.index[away]
    C = np.zeros((2, len(model.beta)))
    C[0, [0, 1, 2 + i]], C[0, 2 + k + j] = 1.0, -1.0
    C[1, [0, 2 + j]], C[1, 2 + k + i] = 1.0, -1.0
    if model.season_col is not None:
        C[:, model.season_col] = 1.0
    cov = C @ model.cov @ C.T
    draws = rng.multivariate_normal([math.log(lh), math.log(la)], cov, size=runs)
    L = np.exp(np.clip(draws, math.log(0.1), math.log(6.0)))
    x, y = rng.poisson(L[:, 0]), rng.poisson(L[:, 1])
    # stessa correzione Dixon-Coles della matrice, applicata come peso
    w = np.ones(runs)
    w = np.where((x == 0) & (y == 0), 1 - L[:, 0] * L[:, 1] * rho, w)
    w = np.where((x == 0) & (y == 1), 1 + L[:, 0] * rho, w)
    w = np.where((x == 1) & (y == 0), 1 + L[:, 1] * rho, w)
    w = np.where((x == 1) & (y == 1), 1 - rho, w)
    w = np.clip(w, 0, None)
    tot = w.sum()

    g = np.arange(MAX_GOALS + 1)
    ph = np.exp(-L[:, :1]) * L[:, :1] ** g / _FACT
    pa = np.exp(-L[:, 1:]) * L[:, 1:] ** g / _FACT
    p1 = (ph[:, 1:] * np.cumsum(pa, axis=1)[:, :-1]).sum(axis=1)
    p2 = (pa[:, 1:] * np.cumsum(ph, axis=1)[:, :-1]).sum(axis=1)
    p1 = p1 + rho * L[:, 1] * ph[:, 1] * pa[:, 0]
    p2 = p2 + rho * L[:, 0] * ph[:, 0] * pa[:, 1]
    P = np.column_stack([p1, 1 - p1 - p2, p2])
    mc = {"1": float(w[x > y].sum() / tot), "X": float(w[x == y].sum() / tot),
          "2": float(w[x < y].sum() / tot)}
    fav = int(np.argmax(P.mean(axis=0)))
    lo, hi = np.quantile(P[:, fav], [0.1, 0.9])
    return {"mc": mc, "favourite": "1X2"[fav], "low": float(lo), "high": float(hi),
            "stability": float((P.argmax(axis=1) == fav).mean())}


def confidence(poisson: dict, mc: dict, effective_n: float) -> float:
    """Affidabilita' della STIMA (0-100), non probabilita' di vincere.

    accordo   = 1 - differenza massima fra 1/X/2 di Poisson e Monte Carlo
    stabilita = quota di scenari Monte Carlo con lo stesso segno favorito
    dati      = partite (pesate per eta') della squadra con meno storico, su 30
    confidence = 100 * accordo * (0.7 * stabilita + 0.3 * dati)
    """
    agree = 1 - max(abs(poisson[k] - mc["mc"][k]) for k in "1X2")
    data = min(1.0, max(0.0, effective_n) / 30)
    return round(100 * agree * (0.7 * mc["stability"] + 0.3 * data), 1)


# --------------------------------------------------------------------------
# 6. Quote reali: no-vig, Edge, EV, Value
# --------------------------------------------------------------------------
def valid_odds(*odds) -> bool:
    """Vero solo se TUTTE le quote sono numeri finiti maggiori di 1."""
    try:
        return len(odds) > 0 and all(
            o is not None and math.isfinite(float(o)) and float(o) > 1 for o in odds)
    except (TypeError, ValueError):
        return False


def no_vig(*odds) -> list[float]:
    inv = [1 / float(o) for o in odds]
    return [v / sum(inv) for v in inv]


def compare_odds(probs: dict, row: dict, conf: float) -> dict:
    """Confronto con quote reali. Senza quote valide ogni campo e' None, mai 0."""
    out: dict = {}
    groups = [(("1", "X", "2"), ("B365H", "B365D", "B365A"), ("1", "X", "2")),
              (("O2.5", "U2.5"), ("B365_O25", "B365_U25"), ("O25", "U25"))]
    best = None
    for keys, cols, tags in groups:
        odds = [row.get(c) for c in cols]
        ok = valid_odds(*odds)
        fair = no_vig(*odds) if ok else [None] * len(keys)
        for key, tag, o, f in zip(keys, tags, odds, fair):
            out[f"Odds_{tag}"] = float(o) if ok else None
            out[f"Book_{tag}"] = f
            out[f"Edge_{tag}"] = probs[key] - f if ok else None
            out[f"EV_{tag}"] = probs[key] * float(o) - 1 if ok else None
            if ok and out[f"EV_{tag}"] > 0 and out[f"Edge_{tag}"] > 0:
                # Value_Score = punti di Edge * affidabilita' della stima
                score = 100 * out[f"Edge_{tag}"] * conf / 100
                if best is None or score > best[1]:
                    best = (key, score)
    out["odds_available"] = out["Book_1"] is not None
    out["Value_Pick"] = best[0] if best else None
    out["Value_Score"] = round(best[1], 2) if best else (0.0 if out["odds_available"] else None)
    return out


# --------------------------------------------------------------------------
# 7. Pronostico
# --------------------------------------------------------------------------
PICK_MARKETS = ("1", "X", "2", "1X", "X2", "12", "GG", "NG",
                "O1.5", "O2.5", "U2.5", "U3.5")
PICK_MIN = 0.60


def main_pick(probs: dict, league_probs: dict) -> str:
    """Pronostico principale.

    Fra gli esiti con probabilita' >= 60% sceglie quello piu' INSOLITO rispetto
    alla media del campionato. Prendere solo il piu' probabile darebbe quasi
    sempre Over 1.5: vero, ma non dice nulla sulla partita.
    """
    ok = [k for k in PICK_MARKETS if probs[k] >= PICK_MIN]
    if not ok:
        return max(PICK_MARKETS, key=lambda k: probs[k])
    return max(ok, key=lambda k: (probs[k] - league_probs[k])
               / math.sqrt(league_probs[k] * (1 - league_probs[k])))


def predict_match(row: dict, model: LeagueModel) -> dict:
    """Previsione completa. Restituisce sempre un dizionario, mai None."""
    home, away = row["home_team"], row["away_team"]
    for t in (home, away):
        if t not in model.index:
            raise KeyError(f"Squadra non presente nel modello: {t}")
    lh, la = expected_goals(model, home, away)
    matrix = score_matrix(lh, la, model.params.rho)
    probs = markets_from_matrix(matrix)
    league = markets_from_matrix(score_matrix(model.avg_home, model.avg_away, model.params.rho))
    mc = monte_carlo(model, home, away, lh, la)
    n_h, n_a = model.effective_n.get(home, 0.0), model.effective_n.get(away, 0.0)
    conf = confidence(probs, mc, min(n_h, n_a))
    pick = main_pick(probs, league)
    fh, fa = model.form[home], model.form[away]
    warnings = [f"{t}: solo {f['n']} partite recenti ({f['source']})"
                for t, f in ((home, fh), (away, fa)) if f["n"] < FORM_WINDOWS[0]]
    return {
        "home_team": home, "away_team": away,
        "lambda_home": lh, "lambda_away": la, "home_advantage": model.home_advantage,
        "probs": probs, "league_probs": league,
        "pick": pick, "pick_prob": probs[pick],
        "pick_1x2": max("1X2", key=lambda k: probs[k]),
        "pick_dc": max(("1X", "X2", "12"), key=lambda k: probs[k]),
        "pick_goal": "GG" if probs["GG"] >= 0.5 else "NG",
        "pick_ou": "O2.5" if probs["O2.5"] >= 0.5 else "U2.5",
        "scores": top_scores(matrix), "combos": combos_from_matrix(matrix), "rho": model.params.rho,
        "MC_1": mc["mc"]["1"], "MC_X": mc["mc"]["X"], "MC_2": mc["mc"]["2"],
        "mc_low": mc["low"], "mc_high": mc["high"], "stability": mc["stability"],
        "confidence": conf, "form_home": fh, "form_away": fa, "warnings": warnings,
        **compare_odds(probs, row, conf),
    }


DEFAULT = Params()
# Campionati senza tiri in porta: coefficienti tarati sui soli gol.
GOALS_ONLY = replace(DEFAULT, half_life=300.0, ridge=8.0, ridge_goals=40.0, sot_weight=0.0)
