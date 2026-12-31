"""Pronostici della prossima giornata. Avvio: streamlit run app_giornata.py

Funziona uguale sul PC e su un server (Streamlit Community Cloud): i dati si
aggiornano da soli quando qualcuno apre la pagina e sono piu' vecchi di 6 ore.
"""
import os
import threading
import time
from datetime import datetime, timedelta

import streamlit as st

os.environ["TZ"] = "Europe/Rome"      # i server sono in UTC: orari del registro in ora italiana
if hasattr(time, "tzset"):
    time.tzset()

from calibro import database as db                    # noqa: E402
from calibro import report, service, updater          # noqa: E402
from calibro.names import LEAGUES                     # noqa: E402

OGNI = timedelta(hours=6)         # aggiornamento automatico
PAUSA = timedelta(minutes=5)      # fra due aggiornamenti a mano: i siti dei dati sono gratuiti

st.set_page_config(page_title="Prossima giornata", page_icon="⚽", layout="wide")
updater.load_env()


@st.cache_resource
def condiviso() -> dict:
    """Stato unico per tutti i visitatori: un solo aggiornamento alla volta."""
    return {"lucchetto": threading.Lock(), "rapporto": []}


def eta_dati() -> timedelta | None:
    """Tempo passato dall'ultimo tentativo di aggiornamento (None = mai)."""
    log = db.last_log()
    return None if log.empty else datetime.now() - datetime.fromisoformat(log.ts.max())


def aggiorna(se_piu_vecchi_di: timedelta) -> bool:
    stato = condiviso()
    with st.spinner("Aggiorno risultati, calendario e quote..."), stato["lucchetto"]:
        eta = eta_dati()          # ricontrollo: un altro visitatore puo' averlo appena fatto
        if eta is not None and eta < se_piu_vecchi_di:
            return False
        try:
            stato["rapporto"] = updater.update_all()
        except Exception as e:    # l'archivio resta com'era: ogni scrittura e' una transazione
            st.error(f"Aggiornamento interrotto: {e}. I dati precedenti sono intatti.")
        return True


eta = eta_dati()
if eta is None or eta > OGNI:
    aggiorna(OGNI)

c1, c2, c3 = st.columns([3, 2, 2], vertical_alignment="bottom")
lega = c1.selectbox("Campionato", list(LEAGUES), format_func=lambda k: f"{LEAGUES[k]['country']}: {LEAGUES[k]['name']}")
if c3.button("Aggiorna dati", type="primary", width="stretch") and not aggiorna(PAUSA):
    st.toast("I dati sono stati aggiornati da meno di 5 minuti.")
eta = eta_dati()
if eta is not None:
    st.caption(f"Ultimo controllo dei dati: {datetime.now() - eta:%d/%m alle %H:%M}. Se hanno più di 6 ore si aggiornano da soli all'apertura.")

prossime, _ = service.upcoming(lega)
giornate = service.matchdays(prossime)
scelta = c2.selectbox("Giornata", [None, *giornate], key=f"giornata_{lega}",
                      format_func=lambda g: "Prossima" if g is None else f"{g}ª giornata")

errori = [r for r in condiviso()["rapporto"] if not r["ok"] and r["league"] == lega]
if errori:
    st.warning("Alcune fonti non hanno risposto (dettagli in Stato dati): "
               + "; ".join(f"{r['source']}: {r['message']}" for r in errori[:3]))

pred = service.predict_league(lega, matchday=scelta)
t1, t2, t3 = st.tabs(["Pronostici", "Tabella", "Stato dati"])

with t1:
    if pred["matches"]:
        st.html(f"<style>{report.CSS}</style>{report.body(pred)}")
    else:
        for n in pred["notes"] or ["Nessuna partita da mostrare."]:
            st.info(n)

with t2:
    if pred["matches"]:
        tab = service.summary_table(pred)
        st.dataframe(tab, hide_index=True, width="stretch")
        nome = f"pronostici_{lega}_{pred['matchday'] or 'prossima'}"
        a, b = st.columns(2)
        a.download_button("Scarica tabella (Excel/CSV)", tab.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                          f"{nome}.csv", "text/csv", width="stretch")
        b.download_button("Scarica pagina per il telefono", report.page(pred).encode(), f"{nome}.html",
                          "text/html", width="stretch")
        st.caption("EV = probabilità del modello × quota − 1. Nella verifica sulla Serie A 2026/27 puntare su ogni EV "
                   f"positivo avrebbe perso circa il {-report.ACCURACY['ev_roi']}%: un EV alto segnala di solito un errore "
                   "del modello, non un affare.")
    else:
        st.info("Nessuna partita da mostrare.")

with t3:
    st.subheader("Archivio")
    st.dataframe(db.integrity_report(), hide_index=True, width="stretch")
    st.subheader("Ultimi aggiornamenti")
    st.dataframe(db.last_log(), hide_index=True, width="stretch")
