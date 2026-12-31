"""Lettura dei provider. Qui si scarica e si interpreta: nessuna scrittura.

- football-data.co.uk  risultati, tiri, quote Bet365 e prossime partite (senza chiave)
- football-data.org    calendario con orari ufficiali (FOOTBALL_API_KEY, facoltativa)
- football-datasets    copia aperta dei risultati con i tiri, usata se il primo non risponde
- openfootball         calendario/risultati di riserva (senza chiave)
"""
from __future__ import annotations

import csv
import io
import json
import math
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from .names import LEAGUES, resolve

ROME = ZoneInfo("Europe/Rome")
UK = ZoneInfo("Europe/London")
UA = {"User-Agent": "Calibroadvicebet-Giornata/1.0"}
CO_UK = "https://www.football-data.co.uk"
DATASETS = "https://raw.githubusercontent.com/datasets/football-datasets/main/datasets"
OPENFOOTBALL = "https://raw.githubusercontent.com/openfootball/football.json/master"
FD_ORG = "https://api.football-data.org/v4"


class SourceError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


_REASONS = {401: "chiave API mancante o non valida", 403: "accesso negato (chiave o piano non abilitato)",
            404: "file non ancora pubblicato", 429: "troppe richieste: limite del provider raggiunto"}


def fetch(url: str, headers: dict | None = None, params: dict | None = None,
          timeout: int = 20, retries: int = 2, session=requests, sleep=time.sleep):
    """GET con timeout, nuovi tentativi su 429/5xx e messaggi d'errore leggibili."""
    last = SourceError("nessun tentativo eseguito")
    for attempt in range(retries + 1):
        try:
            r = session.get(url, headers={**UA, **(headers or {})}, params=params, timeout=timeout)
        except requests.Timeout:
            last = SourceError("tempo scaduto")
        except requests.RequestException as e:
            last = SourceError(f"connessione non riuscita ({type(e).__name__})")
        else:
            if r.status_code in (200, 304):      # 304 = file non cambiato dall'ultima volta
                return r
            last = SourceError(_REASONS.get(r.status_code, f"errore HTTP {r.status_code}"), r.status_code)
            if r.status_code != 429 and r.status_code < 500:
                raise last
        if attempt < retries:
            sleep(2 * (attempt + 1))
    raise last


# ------------------------------------------------------------------ utilita'
def season_of(d: datetime) -> str:
    """'2627' per la stagione 2026/27 (il cambio e' a luglio)."""
    y = d.year if d.month >= 7 else d.year - 1
    return f"{y % 100:02d}{(y + 1) % 100:02d}"


def season_code(text: str) -> str | None:
    """'2026/2027' -> '2627'; '2026' (campionati da gennaio a dicembre) -> 'A2026'."""
    t = str(text).strip()
    if len(t) == 9 and t[4] == "/" and (t[:4] + t[5:]).isdigit():
        return t[2:4] + t[7:]
    return f"A{t}" if len(t) == 4 and t.isdigit() else None


def number_meetings(rows: list[dict], when: str = "date") -> list[dict]:
    """Numera gli incontri fra le stesse squadre sullo stesso campo (in Scozia sono due a stagione)."""
    seen: dict[tuple, int] = {}
    for r in sorted(rows, key=lambda r: r[when]):
        k = (r["league"], r["season"], r["home_team"], r["away_team"])
        seen[k] = r["n"] = seen.get(k, 0) + 1
    return rows


def _number_all(played: list[dict], upcoming: list[dict]) -> list[dict]:
    """Numera insieme partite giocate e future di un calendario completo."""
    both = [(r["date"], r) for r in played] + [(r["kickoff"][:10], r) for r in upcoming]
    seen: dict[tuple, int] = {}
    for _, r in sorted(both, key=lambda x: x[0]):
        k = (r["home_team"], r["away_team"])
        seen[k] = r["n"] = seen.get(k, 0) + 1
    return played


def previous_season(season: str, n: int = 1) -> str:
    y = int(season[:2]) - n
    return f"{y % 100:02d}{(y + 1) % 100:02d}"


def _odd(v) -> float | None:
    """Quota valida oppure None. Mai zero, mai un valore inventato."""
    try:
        f = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 1 else None


def _odds(row: dict, *cols) -> list[float | None]:
    vals = [_odd(row.get(c)) for c in cols]
    return vals if all(v is not None for v in vals) else [None] * len(cols)


def _day(s: str) -> datetime | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s.strip(), fmt)
        except ValueError:
            continue
    return None


def _uk_time(day: datetime, text: str) -> tuple[datetime, bool]:
    """Gli orari di football-data.co.uk sono in ora del Regno Unito."""
    try:
        t = datetime.strptime(text.strip(), "%H:%M")
    except ValueError:
        return day.replace(tzinfo=ROME), False
    return day.replace(hour=t.hour, minute=t.minute, tzinfo=UK).astimezone(ROME), True


def _goals(v) -> int | None:
    try:
        f = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return int(f) if f >= 0 and f == int(f) else None


def _sot(row: dict) -> dict:
    """Tiri in porta: entrambi o nessuno. Un dato mancante e' None, mai zero."""
    h, a = _goals(row.get("HST")), _goals(row.get("AST"))
    return {"home_sot": h, "away_sot": a} if h is not None and a is not None else {"home_sot": None, "away_sot": None}


def decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("latin-1")


# ------------------------------------------------------- football-data.co.uk
def parse_co_uk(text: str, only: set[str] | None = None,
                season: str | None = None) -> tuple[list[dict], list[dict], list[str]]:
    """Interpreta un CSV di football-data.co.uk (stagione o fixtures.csv).

    Restituisce (partite giocate, partite da giocare, problemi). Le colonne sono
    lette per NOME, mai per posizione.
    """
    reader = csv.DictReader(io.StringIO(text))
    cols = {(c or "").strip() for c in reader.fieldnames or []}
    if not {"Div", "Date", "HomeTeam", "AwayTeam"} <= cols:
        raise SourceError("il file non ha le colonne attese (Div, Date, HomeTeam, AwayTeam)")
    played, upcoming, issues = [], [], []
    for raw in reader:
        row = {(k or "").strip(): (v or "") for k, v in raw.items() if not isinstance(v, list)}
        div = row["Div"].strip()
        home, away = row["HomeTeam"].strip(), row["AwayTeam"].strip()
        if not div or not home or not away or (only and div not in only):
            continue
        day = _day(row["Date"])
        if day is None:
            issues.append(f"data non valida: {row['Date']!r} ({home}-{away})")
            continue
        kickoff, has_time = _uk_time(day, row.get("Time", ""))
        h, d, a = _odds(row, "B365H", "B365D", "B365A")
        o25, u25 = _odds(row, "B365>2.5", "B365<2.5")
        base = {"league": div, "season": season or season_of(day),
                "home_team": resolve(div, home) or home, "away_team": resolve(div, away) or away,
                "B365H": h, "B365D": d, "B365A": a, "B365_O25": o25, "B365_U25": u25,
                "source": "football-data.co.uk"}
        hg, ag = _goals(row.get("FTHG")), _goals(row.get("FTAG"))
        if hg is not None and ag is not None:
            played.append({**base, "date": day.strftime("%Y-%m-%d"), "home_goals": hg, "away_goals": ag, **_sot(row)})
        else:
            upcoming.append({**base, "matchday": None, "kickoff": kickoff.isoformat(),
                             "time_confirmed": int(has_time)})
    return number_meetings(played), upcoming, issues


def _by_country() -> dict[str, str]:
    return {x["en"]: code for code, x in LEAGUES.items() if "en" in x}


def parse_extra(text: str, since: datetime | None = None) -> tuple[list[dict], list[dict], list[str]]:
    """Campionati "extra": file con tutte le stagioni, oppure prossime partite (senza gol)."""
    reader = csv.DictReader(io.StringIO(text))
    cols = {(c or "").strip() for c in reader.fieldnames or []}
    if not {"Country", "Date", "Home", "Away"} <= cols:
        raise SourceError("il file non ha le colonne attese (Country, Date, Home, Away)")
    codes, played, upcoming, issues = _by_country(), [], [], []
    for raw in reader:
        row = {(k or "").strip(): (v or "") for k, v in raw.items() if not isinstance(v, list)}
        league, home, away = codes.get(row["Country"].strip()), row["Home"].strip(), row["Away"].strip()
        if not league or not home or not away:
            continue
        day = _day(row["Date"])
        if day is None:
            issues.append(f"data non valida: {row['Date']!r} ({home}-{away})")
            continue
        if since and day < since:
            continue
        hg, ag = _goals(row.get("HG")), _goals(row.get("AG"))
        base = {"league": league, "season": season_code(row.get("Season", "")), "home_team": home, "away_team": away,
                "source": "football-data.co.uk"}
        if hg is not None and ag is not None:
            if base["season"] is None:
                issues.append(f"stagione non valida: {row.get('Season')!r} ({home}-{away})")
                continue
            played.append({**base, "date": day.strftime("%Y-%m-%d"), "home_goals": hg, "away_goals": ag})
            continue
        if "HG" in cols:          # file dei risultati: una riga senza gol non e' una partita futura
            continue
        h, d, a = _odds(row, "B365H", "B365D", "B365A")
        kickoff, sure = _uk_time(day, row.get("Time", ""))
        upcoming.append({**base, "matchday": None, "kickoff": kickoff.isoformat(), "time_confirmed": int(sure),
                         "B365H": h, "B365D": d, "B365A": a})
    return number_meetings(played), upcoming, issues


def season_url(league: str, season: str) -> str:
    return f"{CO_UK}/new/{league}.csv" if "en" in LEAGUES[league] else f"{CO_UK}/mmz4281/{season}/{league}.csv"


FIXTURE_URLS = {"principali": f"{CO_UK}/fixtures.csv", "extra": f"{CO_UK}/new_league_fixtures.csv"}


# --------------------------------------------------------- football-datasets
def parse_datasets(text: str, league: str, season: str) -> tuple[list[dict], list[dict], list[str]]:
    reader = csv.DictReader(io.StringIO(text))
    if not {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"} <= set(reader.fieldnames or []):
        raise SourceError("il file non ha le colonne attese (Date, HomeTeam, AwayTeam, FTHG, FTAG)")
    played, issues = [], []
    for row in reader:
        home, away = (row["HomeTeam"] or "").strip(), (row["AwayTeam"] or "").strip()
        hg, ag = _goals(row["FTHG"]), _goals(row["FTAG"])
        try:
            day = datetime.strptime(row["Date"], "%Y-%m-%d")
        except (TypeError, ValueError):
            issues.append(f"data non valida: {row['Date']!r} ({home}-{away})")
            continue
        if home and away and hg is not None and ag is not None:
            played.append({"league": league, "season": season, "home_team": resolve(league, home) or home,
                           "away_team": resolve(league, away) or away, "date": day.strftime("%Y-%m-%d"),
                           "home_goals": hg, "away_goals": ag, "source": "football-datasets", **_sot(row)})
    return number_meetings(played), [], issues


def datasets_csv(league: str, season: str, **kw) -> str:
    return decode(fetch(f"{DATASETS}/{LEAGUES[league]['ds']}/season-{season}.csv", **kw).content)


# -------------------------------------------------------------- openfootball
def openfootball_results(data: dict) -> list[tuple]:
    """(giorno, casa, ospite, gol, gol) con i nomi originali: serve a riconoscere le squadre."""
    out = []
    for m in data.get("matches", []) if isinstance(data, dict) else []:
        score = m.get("score")
        score = score.get("ft") if isinstance(score, dict) else score
        try:
            if isinstance(score, list) and len(score) == 2:
                out.append((datetime.strptime(m["date"], "%Y-%m-%d").toordinal(), m["team1"], m["team2"], *score))
        except (KeyError, ValueError):
            continue
    return out


def parse_openfootball(data: dict, league: str, season: str, known=None, learned=None):
    if not isinstance(data, dict) or not isinstance(data.get("matches"), list):
        raise SourceError("risposta inattesa: manca l'elenco 'matches'")
    tz = ZoneInfo(LEAGUES[league]["tz"])
    played, upcoming, issues = [], [], []
    for m in data["matches"]:
        h, a = (resolve(league, m.get(k, ""), known, learned) for k in ("team1", "team2"))
        if not h or not a:
            issues.append(f"squadra non riconosciuta: {m.get('team1')} - {m.get('team2')}")
            continue
        base = {"league": league, "season": season, "home_team": h, "away_team": a,
                "source": "openfootball"}
        score = m.get("score")
        score = score.get("ft") if isinstance(score, dict) else score
        if isinstance(score, list) and len(score) == 2:
            played.append({**base, "date": m["date"], "home_goals": int(score[0]), "away_goals": int(score[1])})
            continue
        digits = "".join(c for c in str(m.get("round", "")) if c.isdigit())
        try:
            when = datetime.strptime(f"{m['date']} {m.get('time') or '00:00'}", "%Y-%m-%d %H:%M")
        except (KeyError, ValueError):
            issues.append(f"data non valida: {h}-{a}")
            continue
        # le date di questa fonte sono spesso provvisorie: mai "confermate"
        upcoming.append({**base, "matchday": int(digits) if digits else None,
                         "kickoff": when.replace(tzinfo=tz).astimezone(ROME).isoformat() if m.get("time")
                         else when.replace(tzinfo=ROME).isoformat(), "time_confirmed": 0})
    return _number_all(played, upcoming), upcoming, issues


def openfootball(league: str, season: str, **kw) -> dict:
    url = f"{OPENFOOTBALL}/20{season[:2]}-{season[2:]}/{LEAGUES[league]['of']}.json"
    try:
        return json.loads(decode(fetch(url, **kw).content))
    except json.JSONDecodeError as e:
        raise SourceError("risposta non leggibile (JSON non valido)") from e


# --------------------------------------------------------- football-data.org
def fdorg_results(data: dict) -> list[tuple]:
    out = []
    for m in data.get("matches", []) if isinstance(data, dict) else []:
        ft = (m.get("score") or {}).get("fullTime") or {}
        try:
            if m.get("status") == "FINISHED" and ft.get("home") is not None and ft.get("away") is not None:
                out.append((datetime.strptime(m["utcDate"][:10], "%Y-%m-%d").toordinal(), m["homeTeam"]["name"],
                            m["awayTeam"]["name"], ft["home"], ft["away"]))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def parse_fdorg(data: dict, league: str, season: str, known=None, learned=None):
    matches = data.get("matches") if isinstance(data, dict) else None
    if not isinstance(matches, list):
        raise SourceError("risposta inattesa: manca l'elenco 'matches'")
    played, upcoming, issues = [], [], []
    for m in matches:
        names = [((m.get(k) or {}).get("name") or "") for k in ("homeTeam", "awayTeam")]
        h, a = (resolve(league, n, known, learned) for n in names)
        if not h or not a:
            issues.append(f"squadra non riconosciuta: {names[0]} - {names[1]}")
            continue
        try:
            when = datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00")).astimezone(ROME)
        except (KeyError, ValueError, AttributeError):
            issues.append(f"data non valida: {h}-{a}")
            continue
        base = {"league": league, "season": season, "home_team": h, "away_team": a,
                "source": "football-data.org"}
        ft = (m.get("score") or {}).get("fullTime") or {}
        status = m.get("status")
        if status == "FINISHED" and ft.get("home") is not None and ft.get("away") is not None:
            played.append({**base, "date": when.strftime("%Y-%m-%d"),
                           "home_goals": int(ft["home"]), "away_goals": int(ft["away"])})
        elif status in ("SCHEDULED", "TIMED"):
            upcoming.append({**base, "matchday": m.get("matchday"), "kickoff": when.isoformat(),
                             "time_confirmed": int(status == "TIMED")})
    return _number_all(played, upcoming), upcoming, issues


def fdorg(league: str, season: str, api_key: str, **kw) -> dict:
    r = fetch(f"{FD_ORG}/competitions/{LEAGUES[league]['fdorg']}/matches",
              headers={"X-Auth-Token": api_key}, params={"season": season[1:] if season[0] == "A" else f"20{season[:2]}"}, **kw)
    try:
        return r.json()
    except ValueError as e:
        raise SourceError("risposta non leggibile (JSON non valido)") from e
