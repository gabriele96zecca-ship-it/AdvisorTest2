"""Archivio SQLite proprio dell'app (data/giornata.db). Non tocca football.db.

Regole: si aggiunge o si aggiorna, non si cancella mai. Una quota mancante e' NULL
e non sovrascrive una quota gia' salvata. Prima di ogni aggiornamento: copia.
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
  home_team TEXT NOT NULL, away_team TEXT NOT NULL, date TEXT NOT NULL,
  home_goals INTEGER NOT NULL CHECK (home_goals >= 0),
  away_goals INTEGER NOT NULL CHECK (away_goals >= 0),
  B365H REAL, B365D REAL, B365A REAL, B365_O25 REAL, B365_U25 REAL,
  source TEXT, updated_at TEXT, home_sot INTEGER, away_sot INTEGER,
  PRIMARY KEY (league, season, home_team, away_team));
CREATE TABLE IF NOT EXISTS fixtures (
  league TEXT NOT NULL, season TEXT NOT NULL,
  home_team TEXT NOT NULL, away_team TEXT NOT NULL,
  matchday INTEGER, kickoff TEXT NOT NULL, time_confirmed INTEGER NOT NULL DEFAULT 0,
  B365H REAL, B365D REAL, B365A REAL, B365_O25 REAL, B365_U25 REAL,
  odds_updated_at TEXT, source TEXT, updated_at TEXT,
  PRIMARY KEY (league, season, home_team, away_team));
CREATE TABLE IF NOT EXISTS update_log (
  ts TEXT, league TEXT, source TEXT, ok INTEGER, http INTEGER,
  n_results INTEGER, n_fixtures INTEGER, n_odds INTEGER, message TEXT);
"""


_ODDS = ("B365H", "B365D", "B365A", "B365_O25", "B365_U25")
_SOT = ("home_sot", "away_sot")


@contextmanager
def connect(path: Path | str | None = None):
    path = Path(path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        have = {r["name"] for r in con.execute("PRAGMA table_info(results)")}
        for c in _SOT:                      # archivi creati prima dei tiri in porta
            if c not in have:
                con.execute(f"ALTER TABLE results ADD COLUMN {c} INTEGER")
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
    sql = f"""INSERT INTO results (league, season, home_team, away_team, date, home_goals, away_goals,
        {', '.join(extra)}, source, updated_at)
      VALUES (:league, :season, :home_team, :away_team, :date, :home_goals, :away_goals,
        {', '.join(':' + c for c in extra)}, :source, :now)
      ON CONFLICT (league, season, home_team, away_team) DO UPDATE SET
        date = excluded.date, home_goals = excluded.home_goals, away_goals = excluded.away_goals,
        {', '.join(f'{c} = COALESCE(excluded.{c}, {c})' for c in extra)},
        source = excluded.source, updated_at = excluded.updated_at
      WHERE excluded.source = 'football-data.co.uk' OR results.source <> 'football-data.co.uk'"""
    blank = dict.fromkeys(extra)
    con.executemany(sql, [{**blank, **r, "now": _now()} for r in rows])
    return len(rows)


def upsert_fixtures(con, rows: list[dict]) -> int:
    """Aggiorna data, orario e quote; un dato provvisorio non copre uno confermato."""
    sql = f"""INSERT INTO fixtures (league, season, home_team, away_team, matchday, kickoff,
        time_confirmed, {', '.join(_ODDS)}, odds_updated_at, source, updated_at)
      VALUES (:league, :season, :home_team, :away_team, :matchday, :kickoff, :time_confirmed,
        {', '.join(':' + c for c in _ODDS)}, :odds_at, :source, :now)
      ON CONFLICT (league, season, home_team, away_team) DO UPDATE SET
        matchday = COALESCE(excluded.matchday, matchday),
        kickoff = CASE WHEN excluded.time_confirmed >= time_confirmed THEN excluded.kickoff ELSE kickoff END,
        source = CASE WHEN excluded.time_confirmed >= time_confirmed THEN excluded.source ELSE source END,
        time_confirmed = MAX(excluded.time_confirmed, time_confirmed),
        {', '.join(f'{c} = COALESCE(excluded.{c}, {c})' for c in _ODDS)},
        odds_updated_at = COALESCE(excluded.odds_updated_at, odds_updated_at),
        updated_at = excluded.updated_at"""
    blank = dict.fromkeys(_ODDS)
    now = _now()
    con.executemany(sql, [{**blank, **r, "now": now,
                           "odds_at": now if r.get("B365H") else None} for r in rows])
    return len(rows)


def log(con, league, source, ok, http=None, n_results=0, n_fixtures=0, n_odds=0, message=""):
    con.execute("INSERT INTO update_log VALUES (?,?,?,?,?,?,?,?,?)",
                (_now(), league, source, int(ok), http, n_results, n_fixtures, n_odds, message))


def get_results(league: str, path=None) -> pd.DataFrame:
    with connect(path) as con:
        return pd.read_sql_query("SELECT * FROM results WHERE league = ? ORDER BY date", con, params=(league,))


def get_upcoming_matches(league: str, path=None) -> pd.DataFrame:
    """Partite in calendario che non hanno ancora un risultato.

    L'incrocio usa stagione + casa + trasferta (coppia unica in un campionato):
    funziona anche se la partita e' stata rinviata e la data e' cambiata.
    """
    with connect(path) as con:
        return pd.read_sql_query(
            """SELECT f.* FROM fixtures f LEFT JOIN results r USING (league, season, home_team, away_team)
               WHERE f.league = ? AND r.league IS NULL ORDER BY f.kickoff, f.home_team""",
            con, params=(league,))


def count_results(league: str, season: str, path=None) -> int:
    """Partite complete di tiri in porta: sotto 300 la stagione va riscaricata."""
    with connect(path) as con:
        return con.execute("SELECT COUNT(home_sot) FROM results WHERE league=? AND season=?",
                           (league, season)).fetchone()[0]


def last_log(path=None) -> pd.DataFrame:
    with connect(path) as con:
        return pd.read_sql_query("SELECT * FROM update_log ORDER BY rowid DESC LIMIT 60", con)


def integrity_report(path=None) -> pd.DataFrame:
    """Conteggi per campionato e stagione, con le anomalie da guardare."""
    with connect(path) as con:
        return pd.read_sql_query(
            """SELECT league, season, COUNT(*) AS partite, COUNT(DISTINCT home_team) AS squadre,
                      SUM(B365H IS NOT NULL) AS con_quote_B365, COUNT(home_sot) AS con_tiri, MIN(date) AS prima, MAX(date) AS ultima
               FROM results GROUP BY league, season ORDER BY league, season""", con)
