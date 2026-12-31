"""Eseguito da GitHub ogni 6 ore: scarica i dati, calcola e prepara la pagina.

    python pubblica.py            crea la cartella sito/ e registra le giornate vicine
    python pubblica.py --avvisa   manda su Telegram le giornate appena registrate
"""
import json
import os
import sys
from datetime import datetime

from calibro import archivio, database as db, service, sito, telegram, updater
from calibro.names import BIG5, LEAGUES
from calibro.sources import ROME

SITO, AVVISI = db.ROOT / "sito", db.ROOT / "data" / "avvisi.json"


def codici(variabile: str, altrimenti) -> list[str]:
    """Elenco di campionati da una variabile d'ambiente, per esempio 'I1,I2,E0'."""
    scelte = [x.strip().upper() for x in os.getenv(variabile, "").split(",") if x.strip()]
    ignote = [x for x in scelte if x not in LEAGUES]
    if ignote:
        sys.exit(f"{variabile} contiene codici sconosciuti: {ignote}. Validi: {list(LEAGUES)}")
    return scelte or list(altrimenti)


def prepara(now=None, db_path=None, storico=None, dest=None, avvisi=None, **fetch_kw) -> list[dict]:
    now = now or datetime.now(ROME)
    calcolo, con_avviso = codici("CAMPIONATI", LEAGUES), codici("LEGHE", BIG5)
    rapporto = updater.update_all(calcolo, path=db_path, now=now, **fetch_kw)
    for r in rapporto:
        print(f"{'ok ' if r['ok'] else 'NO '} {r['league']:4}{r['source']:30} risultati {r['results']:4} "
              f"calendario {r['fixtures']:4} quote {r['odds']:3}  {r['message']}")
    if not any(r["ok"] and (r["results"] or r["fixtures"]) for r in rapporto):
        sys.exit("Nessuna fonte ha risposto: la pagina pubblicata resta quella di prima.")
    preds = [service.predict_league(lg, db_path, now) for lg in calcolo]
    for p in preds:
        p["record"] = archivio.bilancio(p["league"], db_path, storico)
        print(f"{p['name']}: {len(p['matches'])} pronostici, risultati fino al {p['last_result']}"
              + ("  ATTENZIONE: DATI FERMI" if p["stale"] else ""))
    nuove = archivio.registra(preds, now, storico)
    sito.costruisci(preds, now, dest or SITO)
    avvisi = avvisi or AVVISI
    avvisi.parent.mkdir(parents=True, exist_ok=True)
    avvisi.write_text(json.dumps([telegram.messaggio(p) for p in nuove if p["league"] in con_avviso],
                                 ensure_ascii=False), encoding="utf-8")
    print("Registrate adesso: " + (", ".join(f"{p['name']} ({len(p['matches'])})" for p in nuove) or "nessuna partita"))
    return nuove


def avvisa(session=None, avvisi=None) -> None:
    token, chat = (os.getenv(k, "").strip() for k in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"))
    if not token:
        print("Telegram non configurato (manca TELEGRAM_TOKEN): nessun avviso.")
        return
    bot = telegram.Bot(token, **({"session": session, "sleep": lambda s: None} if session else {}))
    url = os.getenv("PAGINA", "")
    try:
        if url:
            bot.pulsante_app(url)
        if not chat:
            print(f"Manca TELEGRAM_CHAT_ID: codice inviato a {bot.manda_codici()} chat.")
            return
        testi = json.loads((avvisi or AVVISI).read_text(encoding="utf-8"))
        for t in testi:
            bot.manda(chat, t, url)
        print(f"Avvisi inviati: {len(testi)}")
    except telegram.TelegramError as e:
        sys.exit(f"Telegram ha rifiutato: {e}")


if __name__ == "__main__":
    updater.load_env()
    avvisa() if "--avvisa" in sys.argv else prepara()
