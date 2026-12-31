"""Archivio SQLite proprio dell'app (data/giornata.db). Non tocca football.db.

Regole: si aggiunge o si aggiorna, non si cancella mai. Una quota mancante e' NULL
e non sovrascrive una quota gia' salvata. Prima di ogni aggiornamento: copia.

``n`` distingue gli incontri ripetuti: in alcuni campionati due squadre giocano due
volte sullo stesso campo nella stessa stagione.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "giornata.db"
KEEP_BACKUPS = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS results (
  league TEXT NOT NULL, season TEXT NOT NULL,
  home_team TEXT NOT NULL, away_team TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 1, date TEXT NOT NULL,
  home_goals INTEGER NOT NULL CHECK (home_goals >= 0),
  away_goals INTEGER NOT NULL CHECK (away_goals >= 0),
  B365H REAL, B365D REAL, B365A REAL, B365_O25 REAL, B365_U25 REAL,
  home_sot INTEGER, away_sot INTEGER, source TEXT, updated_at TEXT,
  PRIMARY KEY (league, season, home_team, away_team, n));
CREATE TABLE IF NOT EXISTS fixtures (
  league TEXT NOT NULL, season TEXT NOT NULL,
  home_team TEXT NOT NULL, away_team TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 1,
  matchday INTEGER, kickoff TEXT NOT NULL, time_confirmed INTEGER NOT NULL DEFAULT 0,
  B365H REAL, B365D REAL, B365A REAL, B365_O25 REAL, B365_U25 REAL,
  odds_updated_at TEXT, source TEXT, updated_at TEXT,
  PRIMARY KEY (league, season, home_team, away_team, n));
CREATE TABLE IF NOT EXISTS update_log (
  ts TEXT, league TEXT, source TEXT, ok INTEGER, http INTEGER,
  n_results INTEGER, n_fixtures INTEGER, n_odds INTEGER, message TEXT);
CREATE TABLE IF NOT EXISTS seasons_done (league TEXT, season TEXT, PRIMARY KEY (league, season));
CREATE TABLE IF NOT EXISTS http_cache (url TEXT PRIMARY KEY, etag TEXT, modified TEXT);
CREATE TABLE IF NOT EXISTS team_names (league TEXT, raw TEXT, official TEXT, PRIMARY KEY (league, raw));
"""
_ODDS = ("B365H", "B365D", "B365A", "B365_O25", "B365_U25")
_SOT = ("home_sot", "away_sot")


def _columns(con, table: str) -> list[str]:
    return [r["name"] for r in con.execute(f"PRAGMA table_info({table})")]


def _upgrade(con) -> None:
    """Archivi delle versioni precedenti: si copiano nel nuovo formato, l'originale resta."""
    for table in ("results", "fixtures"):
        cols = _columns(con, table)
        if cols and "n" not in cols:
            con.execute(f"ALTER TABLE {table} RENAME TO {table}_v1")
    con.executescript(SCHEMA)
    for table in ("results", "fixtures"):
        old = _columns(con, f"{table}_v1")
        if old and not con.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
            shared = ", ".join(c for c in old if c in _columns(con, table))
            con.execute(f"INSERT INTO {table} ({shared}) SELECT {shared} FROM {table}_v1")


@contextmanager
def connect(path: Path | str | None = None):
    path = Path(path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        with con:
            _upgrade(con)
        with con:          # commit se va tutto bene, rollback se c'e' un errore
            yield con
    finally:
        con.close()


def backup(path: Path | str | None = None) -> Path | None:
    """Copia verificata dell'archivio; tiene le ultime 10."""
    path = Path(path or DB_PATH)
    if not path.exists():
        return None
    folder = path.parent / "backup"
    folder.mkdir(exist_ok=True)
    dest = folder / f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
    src, dst = sqlite3.connect(path), sqlite3.connect(dest)
    try:
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("La copia di sicurezza non e' integra: aggiornamento annullato")
    finally:
        src.close()
        dst.close()
    for old in sorted(folder.glob(f"{path.stem}_*.db"))[:-KEEP_BACKUPS]:
        old.unlink()
    return dest


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def upsert_results(con, rows: list[dict]) -> int:
    """football-data.co.uk ha la precedenza: le fonti di riserva non lo sovrascrivono."""
    extra = _ODDS + _SOT
    sql = f"""INSERT INTO results (league, season, home_team, away_team, n, date, home_goals, away_goals,
        {', '.join(extra)}, source, updated_at)
      VALUES (:league, :season, :home_team, :away_team, :n, :date, :home_goals, :away_goals,
        {', '.join(':' + c for c in extra)}, :source, :now)
      ON CONFLICT (league, season, home_team, away_team, n) DO UPDATE SET
        date = excluded.date, home_goals = excluded.home_goals, away_goals = excluded.away_goals,
        {', '.join(f'{c} = COALESCE(excluded.{c}, {c})' for c in extra)},
        source = excluded.source, updated_at = excluded.updated_at
      WHERE excluded.source = 'football-data.co.uk' OR results.source <> 'football-data.co.uk'"""
    blank = {**dict.fromkeys(extra), "n": 1, "now": _now()}
    con.executemany(sql, [{**blank, **r} for r in rows])
    return len(rows)


def upsert_fixtures(con, rows: list[dict]) -> int:
    """Aggiorna data, orario e quote; un dato provvisorio non copre uno confermato."""
    sql = f"""INSERT INTO fixtures (league, season, home_team, away_team, n, matchday, kickoff,
        time_confirmed, {', '.join(_ODDS)}, odds_updated_at, source, updated_at)
      VALUES (:league, :season, :home_team, :away_team, :n, :matchday, :kickoff, :time_confirmed,
        {', '.join(':' + c for c in _ODDS)}, :odds_at, :source, :now)
      ON CONFLICT (league, season, home_team, away_team, n) DO UPDATE SET
        matchday = COALESCE(excluded.matchday, matchday),
        kickoff = CASE WHEN excluded.time_confirmed >= time_confirmed THEN excluded.kickoff ELSE kickoff END,
        source = CASE WHEN excluded.time_confirmed >= time_confirmed THEN excluded.source ELSE source END,
        time_confirmed = MAX(excluded.time_confirmed, time_confirmed),
        {', '.join(f'{c} = COALESCE(excluded.{c}, {c})' for c in _ODDS)},
        odds_updated_at = COALESCE(excluded.odds_updated_at, odds_updated_at),
        updated_at = excluded.updated_at"""
    now = _now()
    blank = {**dict.fromkeys(_ODDS), "n": 1, "now": now}
    con.executemany(sql, [{**blank, **r, "odds_at": now if r.get("B365H") else None} for r in rows])
    return len(rows)


def place_fixtures(con, rows: list[dict]) -> list[dict]:
    """Prepara le partite dei file 'prossime partite', che non dicono stagione ne' numero d'incontro.

    Scarta quelle gia' giocate (risultato entro 3 giorni) e completa ``season`` e ``n``.
    """
    out = []
    for r in rows:
        day = r["kickoff"][:10]
        season = r["season"]
        if season is None:
            last = con.execute("SELECT season, julianday(?) - julianday(date) AS gap FROM results WHERE league=? "
                               "ORDER BY date DESC LIMIT 1", (day, r["league"])).fetchone()
            if last is None:
                continue          # senza storico non si puo' prevedere nulla
            y, m = int(day[:4]), int(day[5:7])
            first = y if m >= 7 else y - 1
            season = last["season"] if last["gap"] < 60 else (
                f"A{y}" if last["season"][0] == "A" else f"{first % 100:02d}{(first + 1) % 100:02d}")
        pair = (r["league"], r["home_team"], r["away_team"])
        if con.execute("SELECT 1 FROM results WHERE league=? AND home_team=? AND away_team=? "
                       "AND ABS(julianday(date) - julianday(?)) <= 3", (*pair, day)).fetchone():
            continue
        n = 1 + con.execute("SELECT COUNT(*) FROM results WHERE league=? AND home_team=? AND away_team=? AND season=?",
                            (*pair, season)).fetchone()[0]
        out.append({**r, "season": season, "n": n})
    return out


def log(con, league, source, ok, http=None, n_results=0, n_fixtures=0, n_odds=0, message=""):
    con.execute("INSERT INTO update_log VALUES (?,?,?,?,?,?,?,?,?)",
                (_now(), league, source, int(ok), http, n_results, n_fixtures, n_odds, message))


def get_results(league: str, path=None) -> pd.DataFrame:
    with connect(path) as con:
        return pd.read_sql_query("SELECT * FROM results WHERE league = ? ORDER BY date", con, params=(league,))


def get_upcoming_matches(league: str, path=None) -> pd.DataFrame:
    """Partite in calendario che non hanno ancora un risultato.

    L'incrocio usa stagione + casa + ospite + numero d'incontro, quindi funziona anche se
    la partita e' stata rinviata; in piu' vale un risultato entro 3 giorni dalla data.
    """
    with connect(path) as con:
        return pd.read_sql_query(
            """SELECT f.* FROM fixtures f WHERE f.league = ? AND NOT EXISTS (
                 SELECT 1 FROM results r WHERE r.league = f.league AND r.home_team = f.home_team
                   AND r.away_team = f.away_team AND ((r.season = f.season AND r.n = f.n)
                     OR ABS(julianday(r.date) - julianday(substr(f.kickoff, 1, 10))) <= 3))
               ORDER BY f.kickoff, f.home_team""", con, params=(league,))


def is_done(league: str, season: str, path=None) -> bool:
    """Vero se una stagione conclusa e' gia' stata scaricata per intero."""
    with connect(path) as con:
        return con.execute("SELECT 1 FROM seasons_done WHERE league=? AND season=?", (league, season)).fetchone() is not None


def learned_names(league: str, path=None) -> dict[str, str]:
    with connect(path) as con:
        return {r["raw"]: r["official"] for r in con.execute("SELECT raw, official FROM team_names WHERE league=?", (league,))}


def last_log(path=None, limit: int = 300) -> pd.DataFrame:
    with connect(path) as con:
        return pd.read_sql_query("SELECT * FROM update_log ORDER BY rowid DESC LIMIT ?", con, params=(limit,))


def integrity_report(path=None) -> pd.DataFrame:
    """Conteggi per campionato e stagione, con le anomalie da guardare."""
    with connect(path) as con:
        return pd.read_sql_query(
            """SELECT league, season, COUNT(*) AS partite, COUNT(DISTINCT home_team) AS squadre,
                      SUM(B365H IS NOT NULL) AS con_quote_B365, COUNT(home_sot) AS con_tiri,
                      MIN(date) AS prima, MAX(date) AS ultima
               FROM results GROUP BY league, season ORDER BY league, season""", con)
