"""Piano di test della relazione 9.3 (capitolo 11), senza bisogno di Internet.

    python -m unittest discover test
"""
import json
import math
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from calibro import database as db                       # noqa: E402
from calibro import engine, report, service, updater     # noqa: E402
from calibro import sources as src                       # noqa: E402
from calibro.names import ALIASES, LEAGUES, resolve      # noqa: E402

HEAD = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,B365H,B365D,B365A,B365>2.5,B365<2.5\n"
NOW = datetime(2026, 12, 29, 22, 0, tzinfo=src.ROME)
TEAMS = {lg: sorted(ALIASES[lg])[:18] for lg in LEAGUES}


def history(teams, season_start="2025-08-16", seed=1):
    """Girone andata e ritorno finto ma plausibile."""
    rng = np.random.default_rng(seed)
    power = np.linspace(0.4, -0.4, len(teams))
    n, rows, day = len(teams), [], pd.Timestamp(season_start)
    pairs = [(i, j) for i in range(n) for j in range(n) if i != j]
    rng.shuffle(pairs)
    for q, (i, j) in enumerate(pairs):
        rows.append((day + pd.Timedelta(days=int(q // 9) * 7), teams[i], teams[j],
                     int(rng.poisson(math.exp(0.35 + power[i] - power[j]))),
                     int(rng.poisson(math.exp(0.10 + power[j] - power[i])))))
    return rows


def season_text(lg, rows):
    return HEAD + "".join(f"{lg},{d:%d/%m/%Y},15:00,{h},{a},{x},{y},H,2.0,3.5,4.0,1.9,1.9\n" for d, h, a, x, y in rows)


class Resp:
    def __init__(self, text="", status=200):
        self.status_code, self.content = status, text.encode()

    def json(self):
        return json.loads(self.content)


class Web:
    """Finti provider: ogni regola e' (pezzo di indirizzo, risposta o eccezione)."""
    def __init__(self, *rules):
        self.rules, self.calls = rules, []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        for part, answer in self.rules:
            if part in url:
                if isinstance(answer, Exception):
                    raise answer
                return answer
        return Resp(status=404)


def calendar(lg, matchday=17, day="2027-01-03"):
    t = [ALIASES[lg][x][0] if ALIASES[lg][x] else x for x in TEAMS[lg]]
    ms = [{"round": f"Matchday {matchday}", "date": day, "team1": t[i], "team2": t[i + 1]} for i in range(0, 18, 2)]
    return Resp(json.dumps({"matches": ms}))


def web_ok(extra=()):
    rules = list(extra)
    for lg in LEAGUES:
        rules += [(f"2526/{lg}.csv", Resp(season_text(lg, history(TEAMS[lg])))),
                  (f"2026-27/{LEAGUES[lg]['of']}.json", calendar(lg))]
    return Web(*rules)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "prova.db"
        self.addCleanup(self.tmp.cleanup)

    def update(self, web, **kw):
        return updater.update_all(path=self.path, now=NOW, api_key=kw.pop("api_key", ""), session=web,
                                  sleep=lambda s: None, **kw)

    def counts(self):
        with db.connect(self.path) as c:
            return tuple(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("results", "fixtures"))


class Quote(unittest.TestCase):
    def test_no_vig_esempio_della_relazione(self):
        self.assertEqual([round(100 * p, 2) for p in engine.no_vig(2.0, 3.5, 4.0)], [48.28, 27.59, 24.14])

    def test_edge_ed_ev_su_numeri_noti(self):
        probs = {"1": .55, "X": .25, "2": .20, "O2.5": .5, "U2.5": .5}
        r = engine.compare_odds(probs, {"B365H": 2.0, "B365D": 3.5, "B365A": 4.0}, 80)
        self.assertAlmostEqual(r["EV_1"], 0.10)
        self.assertAlmostEqual(r["Edge_1"], .55 - .482759, places=5)
        self.assertEqual(r["Value_Pick"], "1")
        self.assertAlmostEqual(r["Value_Score"], 5.38, places=2)

    def test_quote_mancanti_sono_none_mai_zero(self):
        probs = {"1": .5, "X": .3, "2": .2, "O2.5": .5, "U2.5": .5}
        for bad in ({}, {"B365H": None, "B365D": 3, "B365A": 4}, {"B365H": 0, "B365D": 3, "B365A": 4},
                    {"B365H": float("nan"), "B365D": 3, "B365A": 4}, {"B365H": 1.0, "B365D": 3, "B365A": 4},
                    {"B365H": float("inf"), "B365D": 3, "B365A": 4}, {"B365H": "n/d", "B365D": 3, "B365A": 4}):
            r = engine.compare_odds(probs, bad, 80)
            for k in ("Book_1", "Edge_1", "EV_1", "Odds_1", "Value_Score", "Value_Pick"):
                self.assertIn(k, r)
                self.assertIsNone(r[k])
            self.assertFalse(r["odds_available"])


class Motore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.teams = TEAMS["I1"]
        cls.hist = pd.DataFrame(history(cls.teams), columns=["date", "home_team", "away_team", "home_goals", "away_goals"])
        cls.model = engine.fit_league(cls.hist, cls.teams, "2026-12-29")

    def test_probabilita_coerenti(self):
        p = engine.predict_match({"home_team": self.teams[0], "away_team": self.teams[9]}, self.model)
        q = p["probs"]
        self.assertTrue(all(math.isfinite(v) and 0 <= v <= 1 for v in q.values()))
        self.assertAlmostEqual(q["1"] + q["X"] + q["2"], 1, places=9)
        self.assertAlmostEqual(q["1X"], q["1"] + q["X"], places=9)
        self.assertAlmostEqual(q["12"], q["1"] + q["2"], places=9)
        self.assertAlmostEqual(q["GG"] + q["NG"], 1, places=9)
        for n in range(5):
            self.assertAlmostEqual(q[f"O{n}.5"] + q[f"U{n}.5"], 1, places=9)
        self.assertGreater(q["O1.5"], q["O2.5"])
        self.assertAlmostEqual(p["MC_1"] + p["MC_X"] + p["MC_2"], 1, places=9)
        self.assertLess(abs(p["MC_1"] - q["1"]), 0.05)
        self.assertTrue(0 <= p["confidence"] <= 100)

    def test_vince_il_piu_forte_e_casa_conta(self):
        a, z = self.teams[0], self.teams[-1]
        self.assertGreater(engine.predict_match({"home_team": a, "away_team": z}, self.model)["probs"]["1"], .55)
        lh, la = engine.expected_goals(self.model, a, a)
        self.assertGreater(lh, la)

    def test_nessun_dato_futuro(self):
        ref = pd.Timestamp("2026-01-10")
        before = self.hist[self.hist.date < ref]
        a, b = (engine.fit_league(h, self.teams, ref).beta for h in (self.hist, before))
        np.testing.assert_allclose(a, b)

    def test_forma_10_5_3_campionato(self):
        h = engine.clean_history(self.hist)
        t = self.teams[0]
        mine = h[(h.home_team == t) | (h.away_team == t)]
        for have, want in ((12, 10), (7, 5), (4, 3), (2, 0)):
            self.assertEqual(engine.team_form(mine.head(have), t, 1.4, 1.1)["n"], want)

    def test_forma_casa_e_trasferta(self):
        h = pd.DataFrame({"date": pd.to_datetime(["2026-01-01", "2026-01-08", "2026-01-15"]),
                          "home_team": ["A", "B", "A"], "away_team": ["B", "A", "C"],
                          "home_goals": [3, 2, 0], "away_goals": [1, 0, 0]})
        f = engine.team_form(h, "A", 1.4, 1.1)
        self.assertEqual((f["avg_scored"], f["avg_conceded"], f["last"]), (1.0, 1.0, "VPN"))

    def test_squadra_senza_storico(self):
        m = engine.fit_league(self.hist, [*self.teams, "Nuova"], "2026-12-29", promoted={"Nuova"})
        p = engine.predict_match({"home_team": "Nuova", "away_team": self.teams[9]}, m)
        self.assertTrue(p["warnings"])
        self.assertAlmostEqual(sum(p["probs"][k] for k in "1X2"), 1, places=9)

    def test_tiri_in_porta(self):
        h = self.hist.assign(home_sot=4.0, away_sot=4.0)
        t = self.teams[-1]                               # la piu' debole, ma tira tantissimo
        h.loc[h.home_team == t, "home_sot"] = 10
        h.loc[h.away_team == t, "away_sot"] = 10
        att = lambda m: m.beta[2 + m.index[t]]
        con = engine.fit_league(h, self.teams, "2026-12-29")
        self.assertGreater(att(con), att(self.model))
        lh, la = engine.expected_goals(con, self.teams[0], self.teams[1])
        self.assertTrue(0.3 < lh < 5 and 0.1 < la < 5)

    def test_tiri_mancanti_uguale_a_solo_gol(self):
        for col in ({}, {"home_sot": None, "away_sot": None}):
            m = engine.fit_league(self.hist.assign(**col), self.teams, "2026-12-29")
            np.testing.assert_allclose(m.beta, self.model.beta)
        h = self.hist.assign(home_sot=5.0, away_sot=np.nan)
        self.assertTrue(np.isfinite(engine.fit_league(h, self.teams, "2026-12-29").beta).all())

    def test_tiri_non_cambiano_il_totale_dei_gol(self):
        h = self.hist.assign(home_sot=self.hist.home_goals * 2 + 2, away_sot=self.hist.away_goals * 2 + 2)
        w, y = np.ones(len(h)), np.full(len(h), 2025)
        for mixed, real in zip(engine.goals_with_shots(h, w, y, engine.DEFAULT), (h.home_goals, h.away_goals)):
            self.assertAlmostEqual(mixed.sum(), real.sum(), places=6)

    def test_dati_sporchi(self):
        dirty = pd.concat([self.hist, self.hist.head(5), pd.DataFrame(
            {"date": ["boh", "2026-01-01", "2026-01-01"], "home_team": ["A", "A", "A"], "away_team": ["B", "A", "B"],
             "home_goals": [1, 1, -1], "away_goals": [0, 0, 0]})], ignore_index=True)
        self.assertEqual(len(engine.clean_history(dirty)), len(self.hist))

    def test_storico_insufficiente(self):
        with self.assertRaises(ValueError):
            engine.fit_league(self.hist.head(5), self.teams, "2026-12-29")


class Nomi(unittest.TestCase):
    def test_provider_diversi_stessa_squadra(self):
        for lg, name, want in (("E0", "Nottingham Forest FC", "Nott'm Forest"), ("D1", "1. FSV Mainz 05", "Mainz"),
                               ("D1", "Hamburger SV", "Hamburg"), ("D1", "FC Schalke 04", "Schalke 04"),
                               ("SP1", "Club Atlético de Madrid", "Ath Madrid"), ("I1", "FC Internazionale Milano", "Inter")):
            self.assertEqual(resolve(lg, name), want)

    def test_mai_indovinare(self):
        self.assertNotEqual(resolve("F1", "Paris FC"), resolve("F1", "Paris Saint-Germain FC"))
        self.assertIsNone(resolve("I1", "Milan Futuro"))
        self.assertIsNone(resolve("I1", ""))


class Lettura(unittest.TestCase):
    def test_righe_vere_di_fixtures_csv(self):
        text = "\ufeff" + HEAD + "E0,26/12/2026,12:30,Aston Villa,Leeds,,,,2.15,3.5,3.25,1.91,1.91\nE0,26/12/2026,15:00,Everton,Sunderland,,,,,,,,\n"
        _, up, _ = src.parse_co_uk(src.decode(text.encode()), {"E0"})
        self.assertEqual((up[0]["B365H"], up[0]["B365_O25"]), (2.15, 1.91))
        self.assertIn("13:30", up[0]["kickoff"])          # ora italiana
        self.assertIsNone(up[1]["B365H"])

    def test_colonne_in_ordine_diverso(self):
        played, _, _ = src.parse_co_uk("B365A,AwayTeam,FTAG,HomeTeam,FTHG,Date,Div,B365H,B365D\n4,Roma,1,Lazio,2,13/12/26,I1,2,3.5\n")
        self.assertEqual((played[0]["home_team"], played[0]["home_goals"], played[0]["B365H"]), ("Lazio", 2, 2.0))

    def test_lettura_tiri(self):
        head = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST\n"
        rows = src.parse_co_uk(head + "I1,13/12/26,Lazio,Roma,2,1,10,9,5,4\nI1,14/12/26,Milan,Como,0,0,10,9,,4\n")[0]
        self.assertEqual([(r["home_sot"], r["away_sot"]) for r in rows], [(5, 4), (None, None)])
        rows = src.parse_datasets("Date,HomeTeam,AwayTeam,FTHG,FTAG,HST,AST\n2026-12-20,Atalanta,Napoli,2,2,4,5\n", "I1", "2627")[0]
        self.assertEqual((rows[0]["date"], rows[0]["home_sot"], rows[0]["source"]), ("2026-12-20", 4, "football-datasets"))
        with self.assertRaises(src.SourceError):
            src.parse_datasets("<html>", "I1", "2627")

    def test_file_inatteso(self):
        for bad in ("<html>errore</html>", ""):
            with self.assertRaises(src.SourceError):
                src.parse_co_uk(bad)
        for bad in ({}, {"message": "x"}, []):
            with self.assertRaises(src.SourceError):
                src.parse_fdorg(bad, "I1", "2627")

    def test_football_data_org(self):
        d = {"matches": [
            {"utcDate": "2027-01-02T19:45:00Z", "status": "TIMED", "matchday": 17, "homeTeam": {"name": "AC Monza"},
             "awayTeam": {"name": "AC Milan"}, "score": {"fullTime": {"home": None, "away": None}}},
            {"utcDate": "2026-12-20T19:45:00Z", "status": "FINISHED", "matchday": 16, "homeTeam": {"name": "Atalanta BC"},
             "awayTeam": {"name": "SSC Napoli"}, "score": {"fullTime": {"home": 2, "away": 2}}},
            {"utcDate": "2027-01-02T19:45:00Z", "status": "TIMED", "matchday": 17, "homeTeam": {"name": None},
             "awayTeam": {"name": "AC Milan"}}]}
        played, up, issues = src.parse_fdorg(d, "I1", "2627")
        self.assertEqual((len(played), len(up), len(issues)), (1, 1, 1))
        self.assertIn("20:45", up[0]["kickoff"])

    def test_errori_http(self):
        for code, tries in ((401, 1), (403, 1), (404, 1), (429, 3), (500, 3), (503, 3)):
            web = Web(("x", Resp(status=code)))
            with self.assertRaises(src.SourceError) as e:
                src.fetch("x", session=web, sleep=lambda s: None)
            self.assertEqual((e.exception.status, len(web.calls)), (code, tries))
        web = Web(("x", requests.Timeout()))
        with self.assertRaises(src.SourceError):
            src.fetch("x", session=web, sleep=lambda s: None)


class Archivio(Base):
    def test_giro_completo_tutti_i_campionati(self):
        self.update(web_ok())
        for lg in LEAGUES:
            p = service.predict_league(lg, self.path, NOW)
            self.assertEqual((len(p["matches"]), p["matchday"]), (9, 17), lg)
            for m in p["matches"]:
                self.assertIsNone(m["EV_1"])
            self.assertEqual(len(service.summary_table(p)), 9)
            self.assertIn("non ancora pubblicate", report.page(p))

    def test_fonti_giu_o_vuote_non_toccano_i_dati(self):
        self.update(web_ok())
        before = self.counts()
        self.assertGreater(min(before), 0)
        vuoto = Resp(HEAD)
        for web in (Web(), Web(("", requests.ConnectionError())), Web(("", Resp(status=500))),
                    Web((".csv", vuoto), (".json", Resp('{"matches": []}'))), Web(("", Resp("<html>")))):
            rep = self.update(web)
            self.assertEqual(self.counts(), before)
            self.assertFalse(any(r["ok"] for r in rep if "calendario" in r["source"]))

    def test_doppio_aggiornamento_nessun_duplicato(self):
        self.update(web_ok())
        before = self.counts()
        self.update(web_ok())
        self.assertEqual(self.counts(), before)

    def test_quota_salvata_non_viene_cancellata(self):
        h, a = TEAMS["I1"][:2]
        fx = lambda o: ("fixtures.csv", Resp(HEAD + f"I1,02/01/2027,11:30,{h},{a},,,,{o},,\n"))
        self.update(web_ok([fx("2.0,3.5,4.0")]))
        m = next(m for m in service.predict_league("I1", self.path, NOW)["matches"] if m["home_team"] == h)
        self.assertEqual((m["Odds_1"], f"{m['kickoff']:%d %H:%M}", m["time_confirmed"]), (2.0, "02 12:30", True))
        self.assertEqual(m["matchday"], 17)
        self.update(web_ok([fx(",,")]))
        m = next(m for m in service.predict_league("I1", self.path, NOW)["matches"] if m["home_team"] == h)
        self.assertEqual(m["Odds_1"], 2.0)

    def test_partita_giocata_esce_dal_calendario_anche_se_spostata(self):
        self.update(web_ok())
        h, a = TEAMS["I1"][:2]
        with db.connect(self.path) as c:
            db.upsert_results(c, [{"league": "I1", "season": "2627", "home_team": h, "away_team": a,
                                   "date": "2026-12-28", "home_goals": 1, "away_goals": 0, "source": "x"}])
        self.assertEqual(len(service.predict_league("I1", self.path, NOW)["matches"]), 8)

    def test_recupero_isolato_non_nasconde_la_giornata(self):
        self.update(web_ok())
        with db.connect(self.path) as c:
            db.upsert_fixtures(c, [{"league": "I1", "season": "2627", "home_team": TEAMS["I1"][5], "away_team": TEAMS["I1"][0],
                                    "matchday": 12, "kickoff": "2026-12-30T18:00:00+01:00", "time_confirmed": 1, "source": "x"}])
        self.assertEqual(service.predict_league("I1", self.path, NOW)["matchday"], 17)
        self.assertEqual(service.predict_league("I1", self.path, NOW, 12)["matches"][0]["matchday"], 12)
        self.assertEqual(service.matchdays(service.upcoming("I1", self.path, NOW)[0]), [12, 17])

    def test_massimo_dieci_partite(self):
        self.update(web_ok())
        t = TEAMS["I1"]
        with db.connect(self.path) as c:
            db.upsert_fixtures(c, [{"league": "I1", "season": "2627", "home_team": t[i + 1], "away_team": t[i], "matchday": 17,
                                    "kickoff": "2027-01-04T18:00:00+01:00", "time_confirmed": 1, "source": "x"} for i in range(0, 12, 2)])
        self.assertEqual(len(service.predict_league("I1", self.path, NOW)["matches"]), 10)

    def test_fonte_di_riserva_non_copre_quella_principale(self):
        row = {"league": "I1", "season": "2627", "home_team": "Roma", "away_team": "Lazio", "date": "2026-12-01"}
        with db.connect(self.path) as c:
            db.upsert_results(c, [{**row, "home_goals": 2, "away_goals": 0, "B365H": 2.1, "source": "football-data.co.uk"}])
            db.upsert_results(c, [{**row, "home_goals": 9, "away_goals": 9, "source": "openfootball"}])
        r = db.get_results("I1", self.path).iloc[0]
        self.assertEqual((r.home_goals, r.B365H), (2, 2.1))

    def test_riserva_con_i_tiri(self):
        ds = [(f"{LEAGUES[lg]['ds']}/season-2627.csv", Resp("Date,HomeTeam,AwayTeam,FTHG,FTAG,HST,AST\n"
               f"2026-12-20,{TEAMS[lg][2]},{TEAMS[lg][0]},1,0,6,2\n")) for lg in LEAGUES]
        rep = self.update(web_ok(ds))                      # football-data.co.uk 2627 risponde 404
        self.assertTrue(next(r for r in rep if r["source"] == "football-datasets 2627")["ok"])
        r = db.get_results("I1", self.path)
        self.assertEqual(r[r.season == "2627"].home_sot.tolist(), [6])

    def test_archivio_vecchio_viene_aggiornato_senza_perdere_dati(self):
        c = sqlite3.connect(self.path)
        c.execute("""CREATE TABLE results (league TEXT NOT NULL, season TEXT NOT NULL, home_team TEXT NOT NULL,
            away_team TEXT NOT NULL, date TEXT NOT NULL, home_goals INTEGER NOT NULL, away_goals INTEGER NOT NULL,
            B365H REAL, B365D REAL, B365A REAL, B365_O25 REAL, B365_U25 REAL, source TEXT, updated_at TEXT,
            PRIMARY KEY (league, season, home_team, away_team))""")
        c.execute("INSERT INTO results VALUES ('I1','2627','Roma','Lazio','2026-12-01',2,0,2.1,3,4,NULL,NULL,'football-data.co.uk','x')")
        c.commit()
        c.close()
        r = db.get_results("I1", self.path).iloc[0]
        self.assertEqual((r.home_goals, r.B365H, r.home_sot), (2, 2.1, None))
        self.assertEqual(db.count_results("I1", "2627", self.path), 0)      # verra' riscaricata per avere i tiri
        with db.connect(self.path) as con:
            db.upsert_results(con, [{"league": "I1", "season": "2627", "home_team": "Roma", "away_team": "Lazio", "home_sot": 7,
                                     "away_sot": 3, "date": "2026-12-01", "home_goals": 2, "away_goals": 0, "source": "football-datasets"}])
        self.assertEqual(db.get_results("I1", self.path).iloc[0].source, "football-data.co.uk")

    def test_errore_a_meta_scrittura_annulla_tutto(self):
        self.update(web_ok())
        before = self.counts()
        with self.assertRaises(sqlite3.IntegrityError):
            with db.connect(self.path) as c:
                db.upsert_results(c, [{"league": "I1", "season": "2627", "home_team": "A", "away_team": "B",
                                       "date": "2026-12-01", "home_goals": g, "away_goals": 0, "source": "x"} for g in (1, -1)])
        self.assertEqual(self.counts(), before)

    def test_copia_di_sicurezza(self):
        self.update(web_ok())
        before = self.counts()
        copy = db.backup(self.path)
        with sqlite3.connect(copy) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM results").fetchone()[0], before[0])
        c.close()
        for _ in range(12):
            db.backup(self.path)
        self.assertEqual(len(list(copy.parent.glob("*.db"))), db.KEEP_BACKUPS)

    def test_chiave_solo_nell_intestazione(self):
        web = web_ok()
        self.update(web, api_key="segreta")
        org = [c for c in web.calls if "football-data.org" in c[0]]
        self.assertEqual(len(org), 5)
        self.assertEqual(org[0][1]["headers"]["X-Auth-Token"], "segreta")
        self.assertNotIn("segreta", json.dumps([c[0] for c in web.calls]))
        self.assertNotIn("segreta", db.last_log(self.path).to_json())


if __name__ == "__main__":
    unittest.main()
