"""Prove della versione sul server: registro, pagina, Telegram. Senza Internet."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

import requests

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
import pubblica                                                             # noqa: E402
from calibro import archivio, database as db, service, telegram             # noqa: E402
from calibro.names import BIG5, LEAGUES                                     # noqa: E402
from test_app import HEAD, NOW, TEAMS, Base, Resp, Web, web_ok              # noqa: E402

VIGILIA = NOW.replace(year=2027, month=1, day=2, hour=11, minute=17)       # il giorno prima del 3 gennaio


class Tg:
    """Finto Telegram."""
    def __init__(self, *errors):
        self.errors, self.sent = list(errors), []

    def post(self, url, json=None, timeout=None):
        if self.errors:
            e = self.errors.pop(0)
            if isinstance(e, Exception):
                raise e
            return e
        self.sent.append((url.rsplit("/", 1)[1], json))
        result = [{"message": {"chat": {"id": 42}}}, {"message": {"chat": {"id": 42}}}, {"altro": 1}] \
            if url.endswith("getUpdates") else True
        return Resp(json_text({"ok": True, "result": result}))


def json_text(x):
    return json.dumps(x)


class Server(Base):
    def setUp(self):
        super().setUp()
        t = Path(self.tmp.name)
        self.storico, self.dest, self.avvisi = t / "storico" / "p.csv", t / "sito", t / "avvisi.json"

    def gira(self, now, web=None):
        with mock.patch("builtins.print"):
            return pubblica.prepara(now, self.path, self.storico, self.dest, self.avvisi, api_key="",
                                    session=web or web_ok(), sleep=lambda s: None)

    def test_registra_una_volta_sola_e_prima_della_partita(self):
        self.assertEqual(self.gira(NOW), [])                                  # troppo presto
        self.assertEqual(self.gira(VIGILIA.replace(hour=5)), [])              # di notte
        self.assertEqual(len(self.gira(VIGILIA)), 5)
        self.assertEqual(len(json.loads(self.avvisi.read_text(encoding="utf-8"))), 5)
        self.assertEqual(self.gira(VIGILIA + timedelta(hours=6)), [])         # nessun doppione
        self.assertEqual(json.loads(self.avvisi.read_text(encoding="utf-8")), [])
        self.assertEqual(len(archivio.leggi(self.storico)), 45)

    def test_bilancio(self):
        self.gira(VIGILIA)
        r = next(r for r in archivio.leggi(self.storico) if r["league"] == "I1")
        self.assertEqual(archivio.bilancio("I1", self.path, self.storico), {"n": 0, "won": 0})
        with db.connect(self.path) as c:
            db.upsert_results(c, [{"league": "I1", "season": r["season"], "home_team": r["home_team"], "source": "x",
                                   "away_team": r["away_team"], "date": "2027-01-03", "home_goals": 1, "away_goals": 0}])
        vinto = r["pick"] in ("1", "1X", "12", "NG", "U2.5", "U3.5")
        self.assertEqual(archivio.bilancio("I1", self.path, self.storico), {"n": 1, "won": int(vinto)})

    def test_pagina_completa(self):
        self.gira(NOW)
        html = (self.dest / "index.html").read_text(encoding="utf-8")
        self.assertEqual(sum((self.dest / "c" / f"{lg}.html").read_text(encoding="utf-8").count("<article") for lg in LEAGUES), 45)
        self.assertEqual(html.count("<option"), len(LEAGUES) + 2)          # piu' "Tutte le partite" e "Crea una schedina"
        self.assertEqual(html.count("<optgroup"), len({x["country"] for x in LEAGUES.values()}))
        self.assertIn('<option value="I1" selected>Serie A (9)</option>', html)
        self.assertIn('<option value="I2">Serie B - in attesa</option>', html)
        for lg in [*LEAGUES, "TUTTE"]:
            self.assertTrue((self.dest / "c" / f"{lg}.html").exists())
        tutte = (self.dest / "c" / "TUTTE.html").read_text(encoding="utf-8")
        self.assertEqual(tutte.count("data-a="), 45 + 1)
        scheda = (self.dest / "c" / "SCHEDINA.html").read_text(encoding="utf-8")
        self.assertEqual(scheda.count("<option"), 5 + 1 + 7 + 8)          # campionati, tutti, quante partite, tipo
        self.assertIn('data-a="SCHEDINA"', (self.dest / "c" / "I1.html").read_text(encoding="utf-8"))
        self.assertIn("45 partite in 5 campionati", tutte)
        serie_a = (self.dest / "c" / "I1.html").read_text(encoding="utf-8")
        for i in range(9):          # ogni riga dell'elenco porta a una scheda esistente
            self.assertIn(f'id="I1-{i}"', serie_a)
        d = json.loads((self.dest / "dati.json").read_text(encoding="utf-8"))
        self.assertEqual({c["codice"]: len(c["partite"]) for c in d["campionati"] if c["partite"]}, dict.fromkeys(BIG5, 9))
        for c in d["campionati"]:
            for p in c["partite"]:
                self.assertEqual(len(p["gol"]), 3)
                self.assertIn(p["casa"], p["nomi_casa"])
                self.assertIn(p["ospite"], p["nomi_ospite"])
        man = json.loads((self.dest / "manifest.webmanifest").read_text(encoding="utf-8"))
        for i in man["icons"]:
            self.assertTrue((self.dest / i["src"]).exists())
        self.assertTrue((self.dest / "sw.js").exists())

    def test_quote_personali_mai_nella_pagina_pubblica(self):
        self.gira(NOW)
        serie_a = (self.dest / "c" / "I1.html").read_text(encoding="utf-8")
        self.assertIn('data-h="Atalanta|Atalanta BC"', serie_a)
        for k in ("1", "X", "2", "1X", "GG", "O2.5", "U3.5"):
            self.assertIn(f'data-m="{k}"' if len(k) > 1 else f"data-m='{k}'", serie_a)
        self.assertNotIn('class="q"', serie_a)                       # le aggiunge solo il telefono
        for f in ("quote.js", "schedina.js", "pdf.js"):
            self.assertTrue((self.dest / f).exists())
            self.assertIn(f"'{f}'", (self.dest / "sw.js").read_text(encoding="utf-8"))
        for f in self.dest.rglob("*.*"):
            if f.suffix in (".html", ".js", ".json"):
                self.assertNotRegex(f.read_text(encoding="utf-8"), r"odss_live_\w")

    @unittest.skipUnless(shutil.which("node"), "Node non installato")
    def test_abbinamento_delle_quote(self):
        r = subprocess.run(["node", str(Path(__file__).with_name("quote.test.js"))], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "quote ok"), r.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node non installato")
    def test_schedina(self):
        r = subprocess.run(["node", str(Path(__file__).with_name("schedina.test.js"))], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "schedina ok"), r.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node non installato")
    def test_pdf(self):
        r = subprocess.run(["node", str(Path(__file__).with_name("pdf.test.js"))], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "pdf ok"), r.stderr)

    def test_tutte_le_fonti_giu_non_pubblica_nulla(self):
        for web in (Web(), Web(("", requests.ConnectionError())), Web(("", Resp(HEAD)))):
            with self.assertRaises(SystemExit):
                self.gira(NOW, web)
        self.assertFalse(self.dest.exists())

    def test_dati_fermi_avviso_visibile_e_niente_telegram(self):
        self.gira(VIGILIA)
        t = TEAMS["I1"]
        with db.connect(self.path) as c:
            db.upsert_fixtures(c, [{"league": "I1", "season": "2627", "home_team": t[i + 1], "away_team": t[i], "matchday": 15,
                                    "kickoff": "2026-12-20T18:00:00+01:00", "time_confirmed": 0, "source": "x"} for i in range(0, 10, 2)])
        self.storico.unlink()
        self.assertNotIn("I1", [p["league"] for p in self.gira(VIGILIA)])
        self.assertIn("non usarli", (self.dest / "c" / "I1.html").read_text(encoding="utf-8"))
        self.assertIn("Esclusi perché i risultati non si aggiornano: Serie A.", (self.dest / "c" / "TUTTE.html").read_text(encoding="utf-8"))

    def test_sosta_invernale_non_e_un_allarme(self):
        self.gira(NOW)
        self.assertFalse(service.predict_league("I1", self.path, NOW)["stale"])

    def test_leghe_scelte(self):
        with mock.patch.dict(os.environ, {"LEGHE": "i1, e0"}):
            self.assertEqual(pubblica.codici("LEGHE", BIG5), ["I1", "E0"])
        with mock.patch.dict(os.environ, {"LEGHE": "XX"}), self.assertRaises(SystemExit):
            pubblica.codici("LEGHE", BIG5)

    def test_avvisi_solo_per_i_campionati_scelti(self):
        with mock.patch.dict(os.environ, {"LEGHE": "I1"}):
            self.assertEqual(len(self.gira(VIGILIA)), 5)                      # registrati tutti
        self.assertEqual(len(json.loads(self.avvisi.read_text(encoding="utf-8"))), 1)

    def test_partita_rinviata_di_poco_non_registrata_due_volte(self):
        self.gira(VIGILIA)
        with db.connect(self.path) as c:
            c.execute("UPDATE fixtures SET kickoff = '2027-01-06T18:00:00+01:00', time_confirmed = 1 WHERE league = 'I1'")
        self.assertEqual(self.gira(VIGILIA.replace(day=5)), [])

    def avvisa(self, tg, **env):
        base = {"TELEGRAM_TOKEN": "123:SEGRETO", "TELEGRAM_CHAT_ID": "7", "PAGINA": "https://x.github.io/y/"}
        with mock.patch.dict(os.environ, {**base, **env}), mock.patch("builtins.print") as p:
            pubblica.avvisa(tg, self.avvisi)
        return p

    def test_telegram(self):
        self.gira(VIGILIA)
        tg = Tg(Resp('{"ok": false, "description": "piano"}', 429), requests.Timeout())
        self.avvisa(tg)
        self.assertEqual([m for m, _ in tg.sent], ["setChatMenuButton"] + ["sendMessage"] * 5)
        testo = tg.sent[1][1]["text"]
        self.assertIn("Serie A, 17ª giornata", testo)
        self.assertLess(len(testo), 4096)

    def test_telegram_primo_contatto(self):
        tg = Tg()
        self.avvisa(tg, TELEGRAM_CHAT_ID="")
        self.assertEqual([m for m, _ in tg.sent], ["setChatMenuButton", "getUpdates", "sendMessage"])
        self.assertEqual(tg.sent[-1][1]["chat_id"], 42)

    def test_token_mai_negli_errori(self):
        err = requests.ConnectionError("https://api.telegram.org/bot123:SEGRETO/sendMessage")
        with self.assertRaises(SystemExit) as e:
            self.avvisa(Tg(err, err, err))
        self.assertNotIn("SEGRETO", str(e.exception))
        self.assertIn("non configurato", str(self.avvisa(Tg(), TELEGRAM_TOKEN="").call_args))

    def test_nomi_con_caratteri_speciali(self):
        self.gira(NOW)
        p = service.predict_league("E0", self.path, NOW)
        p["matches"][0]["home_team"] = "A & <b>"
        self.assertIn("A &amp; &lt;b&gt;", telegram.messaggio(p))


if __name__ == "__main__":
    unittest.main()
