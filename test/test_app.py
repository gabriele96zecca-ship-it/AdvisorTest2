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
from calibro.names import ALIASES, BIG5, key, label, LEAGUES, learn, resolve      # noqa: E402

HEAD = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,B365H,B365D,B365A,B365>2.5,B365<2.5\n"
NOW = datetime(2026, 12, 29, 22, 0, tzinfo=src.ROME)
TEAMS = {lg: sorted(ALIASES[lg])[:18] for lg in BIG5}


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
    for lg in BIG5:
        rules += [(f"2526/{lg}.csv", Resp(season_text(lg, history(TEAMS[lg])))),
                  (f"2026-27/{LEAGUES[lg]['of']}.json", calendar(lg))]
    return Web(*rules)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "prova.db"
        self.addCleanup(self.tmp.cleanup)

    def update(self, web, **kw):
        kw.setdefault("leagues", BIG5)
        return updater.update_all(path=self.path, now=NOW, api_key=kw.pop("api_key", ""), session=web,
                                  sleep=lambda s: None, **kw)

    def counts(self):
        with db.connect(self.path) as c:
            return tuple(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("results", "fixtures"))


class Quote(unittest.TestCase):
    def test_combo(self):
        m = engine.score_matrix(1.6, 1.1, -0.08)
        p, c = engine.markets_from_matrix(m), engine.combos_from_matrix(m)
        self.assertAlmostEqual(c["1+GG"] + c["1+NG"], p["1"])
        self.assertAlmostEqual(c["12+GG"] + c["X+GG"], p["GG"])
        self.assertAlmostEqual(c["1+O2.5"], sum(m[i, j] for i in range(13) for j in range(13) if i > j and i + j > 2))
        self.assertGreater(c["1+O2.5"], p["1"] * p["O2.5"])           # non sono indipendenti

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
    def test_giro_completo_i_cinque_maggiori(self):
        self.update(web_ok())
        for lg in BIG5:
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
            rep = self.update(web, leagues=list(LEAGUES))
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
        html = report.card(m)                          # la quota pubblica compare da sola, senza chiavi
        self.assertIn('<small class="q b" aria-label="quota Bet365">2,00</small>', html)
        self.assertEqual(html.count('class="q b"'), 3 + (m["pick"] in ("1", "X", "2")))      # niente quote inventate per gli altri mercati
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

    def test_turno_lungo_mostrato_per_intero(self):
        self.update(web_ok())
        t = TEAMS["I1"]
        with db.connect(self.path) as c:
            db.upsert_fixtures(c, [{"league": "I1", "season": "2627", "home_team": t[i + 1], "away_team": t[i], "matchday": 17,
                                    "kickoff": "2027-01-04T18:00:00+01:00", "time_confirmed": 1, "source": "x"} for i in range(0, 12, 2)])
        self.assertEqual(len(service.predict_league("I1", self.path, NOW)["matches"]), 15)

    def test_fonte_di_riserva_non_copre_quella_principale(self):
        row = {"league": "I1", "season": "2627", "home_team": "Roma", "away_team": "Lazio", "date": "2026-12-01"}
        with db.connect(self.path) as c:
            db.upsert_results(c, [{**row, "home_goals": 2, "away_goals": 0, "B365H": 2.1, "source": "football-data.co.uk"}])
            db.upsert_results(c, [{**row, "home_goals": 9, "away_goals": 9, "source": "openfootball"}])
        r = db.get_results("I1", self.path).iloc[0]
        self.assertEqual((r.home_goals, r.B365H), (2, 2.1))

    def test_riserva_con_i_tiri(self):
        ds = [(f"{LEAGUES[lg]['ds']}/season-2627.csv", Resp("Date,HomeTeam,AwayTeam,FTHG,FTAG,HST,AST\n"
               f"2026-12-20,{TEAMS[lg][2]},{TEAMS[lg][0]},1,0,6,2\n")) for lg in BIG5]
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
        self.assertFalse(db.is_done("I1", "2627", self.path))      # verra' riscaricata per avere i tiri
        with db.connect(self.path) as con:                          # l'originale resta
            self.assertEqual(con.execute("SELECT COUNT(*) FROM results_v1").fetchone()[0], 1)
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


EXTRA = "Country,League,Season,Date,Time,Home,Away,HG,AG,Res,PSCH,PSCD,PSCA\n"
NEXT = "Country,League,Date,Time,Home,Away,PSH,PSD,PSA,B365H,B365D,B365A\n"


class TuttiICampionati(Base):
    """Campionati senza calendario completo, ad anno solare, con incontri ripetuti."""

    def extra(self, country, season, start, seed=3):
        teams = [f"{country} {i}" for i in range(12)]
        rows = history(teams, start, seed)
        return teams, "".join(f"{country},X,{season},{d:%d/%m/%Y},18:00,{h},{a},{x},{y},H,2,3,4\n" for d, h, a, x, y in rows)

    def test_campionato_extra(self):
        t, rows = self.extra("Japan", "2026", "2026-08-20")
        nxt = NEXT + f"Japan,J1 League,02/01/2027,05:00,{t[0]},{t[1]},2,3,4,2.0,3.5,4.0\nJapan,J1 League,02/01/2027,06:00,{t[2]},{t[3]},,,,,,\n" \
            f"Marte,Serie A,02/01/2027,06:00,A,B,,,,,,\n"
        web = Web(("new/JPN.csv", Resp(EXTRA + rows)), ("new_league_fixtures", Resp(nxt)))
        self.update(web, leagues=["JPN"])
        p = service.predict_league("JPN", self.path, NOW)
        self.assertEqual((len(p["matches"]), p["season"], p["matchday"]), (2, "A2026", None))
        self.assertEqual(f"{p['matches'][0]['kickoff']:%H:%M}", "06:00")          # 05:00 inglesi
        self.assertEqual((p["matches"][0]["Odds_1"], p["matches"][1]["Odds_1"]), (2.0, None))
        self.assertIn("prossime partite", report.page(p))
        self.assertIn("non è stato verificato", report.page(p))

    def test_stagione_dal_file(self):
        self.assertEqual([src.season_code(x) for x in ("2026/2027", "2026", "2099/2100", "boh", "")],
                         ["2627", "A2026", "9900", None, None])

    def test_incontri_ripetuti_nella_stessa_stagione(self):
        t = [f"S{i}" for i in range(12)]
        rows = history(t, "2026-03-01")
        text = season_text("SC0", rows) + season_text("SC0", [(pd.Timestamp("2026-12-26"), t[0], t[1], 5, 0)])[len(HEAD):]
        fx = Resp(HEAD + f"SC0,02/01/2027,15:00,{t[0]},{t[1]},,,,2,3,4,,\nSC0,26/12/2026,15:00,{t[2]},{t[3]},,,,2,3,4,,\n")
        self.update(Web(("2627/SC0.csv", Resp(text)), ("co.uk/fixtures.csv", fx)), leagues=["SC0"])
        r = db.get_results("SC0", self.path)
        pair = r[(r.home_team == t[0]) & (r.away_team == t[1])]
        self.assertEqual(sorted(pair.n), [1, 2])                 # nessuna partita persa
        with db.connect(self.path) as c:
            ns = {(x["home_team"], x["n"]) for x in c.execute("SELECT home_team, n FROM fixtures")}
        self.assertEqual(ns, {(t[0], 3), (t[2], 2)})
        p = service.predict_league("SC0", self.path, NOW)
        self.assertEqual([m["home_team"] for m in p["matches"]], [t[0]])

    def test_partita_gia_giocata_non_torna_in_programma(self):
        t = [f"S{i}" for i in range(12)]
        rows = history(t, "2026-03-01") + [(pd.Timestamp("2026-12-29"), t[4], t[5], 1, 0)]
        fx = Resp(HEAD + f"SC0,30/12/2026,19:45,{t[4]},{t[5]},,,,2,3,4,,\n")
        self.update(Web(("2627/SC0.csv", Resp(season_text("SC0", rows))), ("co.uk/fixtures.csv", fx)), leagues=["SC0"])
        self.assertEqual(service.predict_league("SC0", self.path, NOW)["matches"], [])

    def test_retrocesse_e_neopromosse(self):
        a, b = [f"A{i}" for i in range(12)], [f"B{i}" for i in range(12)]
        with db.connect(self.path) as c:
            for lg, teams in (("I1", a), ("I2", b)):
                db.upsert_results(c, src.parse_co_uk(season_text(lg, history(teams)), season="2526")[0])
        now = set(b[:9]) | {a[11], "Salita"}
        up, down = service.newcomers("I2", "2627", db.get_results("I2", self.path), now, self.path)
        self.assertEqual((up, down), ({"Salita"}, {a[11]}))
        h = db.get_results("I2", self.path)
        m = engine.fit_league(h, sorted(now), "2026-12-29", promoted=up, relegated=down, season="2627")
        att = lambda t: m.beta[2 + m.index[t]]
        self.assertGreater(att(a[11]), att("Salita"))

    def test_nomi_imparati_dai_risultati(self):
        off = [(700000 + i // 3, f"T{i % 7}", f"T{(i + 1 + i // 7) % 7}", i % 4, (i * 3) % 5) for i in range(60)
               if i % 7 != (i + 1 + i // 7) % 7]
        other = [(d, f"{h} Football Club", f"{a} Football Club", x, y) for d, h, a, x, y in off]
        got = learn(off, other)
        self.assertEqual(got, {key(f"T{i} Football Club"): f"T{i}" for i in range(7)})
        self.assertEqual(learn(off, other[:3]), {})                 # poche prove: nessuna ipotesi
        self.assertEqual(resolve("N1", "T3 Football Club", None, got), "T3")
        self.assertIsNone(resolve("N1", "Altra", None, got))

    def test_calendario_con_nomi_diversi(self):
        t = [f"Club {i}" for i in range(18)]
        rows = history(t, "2026-05-02")
        of = lambda n: f"FC {n} 1900"
        ms = [{"round": "Matchday 1", "date": f"{d:%Y-%m-%d}", "team1": of(h), "team2": of(a), "score": {"ft": [x, y]}} for d, h, a, x, y in rows]
        ms += [{"round": "Matchday 18", "date": "2027-01-03", "team1": of(t[i]), "team2": of(t[i + 1])} for i in range(0, 18, 2)]
        web = Web(("2627/N1.csv", Resp(season_text("N1", rows))), ("2026-27/nl.1.json", Resp(json.dumps({"matches": ms}))))
        self.update(web, leagues=["N1"])
        p = service.predict_league("N1", self.path, NOW)
        self.assertEqual((len(p["matches"]), p["matchday"], p["matches"][0]["home_team"][:4]), (9, 18, "Club"))

    def test_file_non_cambiato_non_si_riscarica(self):
        class Tagged(Resp):
            headers = {"ETag": '"abc"'}
        t, rows = self.extra("Japan", "2026", "2026-02-20")

        class Once(Web):
            def get(self, url, **kw):
                self.calls.append((url, kw))
                if "new/JPN.csv" not in url:
                    return Resp(status=404)
                return Resp(status=304) if kw["headers"].get("If-None-Match") == '"abc"' else Tagged(EXTRA + rows)
        self.update(Once(), leagues=["JPN"])
        before = self.counts()
        rep = self.update(Once(), leagues=["JPN"])
        self.assertTrue(rep[0]["ok"])
        self.assertIn("non cambiato", rep[0]["message"])
        self.assertEqual(self.counts(), before)

    def test_sito_spento_non_si_insiste(self):
        web = web_ok([("co.uk/", requests.ConnectionError())])
        rep = self.update(web, leagues=list(LEAGUES))
        files = {u for u, _ in web.calls if "co.uk/mmz" in u or "co.uk/new/" in u}
        self.assertEqual(len(files), updater.MAX_DOWN)
        self.assertTrue(any("saltato" in r["message"] for r in rep))

    def test_nomi_dei_campionati_mai_ambigui(self):
        self.assertEqual(len({label(c) for c in LEAGUES}), len(LEAGUES))
        self.assertEqual((label("E0"), label("RUS")), ("Premier League", "Premier League (Russia)"))
        for c, x in LEAGUES.items():
            self.assertIn(x.get("up", "I1"), LEAGUES)

    def test_campionato_senza_partite(self):
        self.update(Web(), leagues=["FIN"])
        p = service.predict_league("FIN", self.path, NOW)
        self.assertEqual((p["matches"], p["notes"]), ([], ["Nessun dato scaricato per questo campionato."]))


if __name__ == "__main__":
    unittest.main()
