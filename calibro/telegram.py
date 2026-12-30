"""Avvisi Telegram. Il token arriva solo dall'ambiente e non finisce mai nei messaggi d'errore."""
from __future__ import annotations

import time
from html import escape

import requests

from .report import LABELS, pct, when


class TelegramError(Exception):
    pass


class Bot:
    def __init__(self, token: str, session=requests, sleep=time.sleep):
        self._base, self._s, self._sleep = f"https://api.telegram.org/bot{token}/", session, sleep

    def call(self, method: str, **data):
        why = ""
        for attempt in range(3):
            try:
                r = self._s.post(self._base + method, json=data, timeout=20)
                body = r.json()
            except (requests.RequestException, ValueError) as e:
                why = type(e).__name__          # il testo dell'errore conterrebbe l'indirizzo col token
            else:
                if body.get("ok"):
                    return body["result"]
                why = f"{r.status_code} {body.get('description', '')}"
                if r.status_code != 429 and r.status_code < 500:
                    break
            self._sleep(3 * (attempt + 1))
        raise TelegramError(f"{method}: {why}")

    def manda(self, chat: str, testo: str, url: str = "") -> None:
        extra = {"reply_markup": {"inline_keyboard": [[{"text": "Tutti i mercati", "url": url}]]}} if url else {}
        self.call("sendMessage", chat_id=chat, text=testo, parse_mode="HTML",
                  link_preview_options={"is_disabled": True}, **extra)

    def pulsante_app(self, url: str) -> None:
        """Mette nel bot il pulsante 'Pronostici', che apre la pagina dentro Telegram."""
        self.call("setChatMenuButton", menu_button={"type": "web_app", "text": "Pronostici", "web_app": {"url": url}})

    def manda_codici(self) -> int:
        """A chi ha scritto al bot nelle ultime 24 ore risponde con il suo codice chat."""
        chats = {u["message"]["chat"]["id"] for u in self.call("getUpdates") if u.get("message")}
        for c in chats:
            self.call("sendMessage", chat_id=c, parse_mode="HTML",
                      text=f"Il tuo codice è <code>{c}</code>. Salvalo su GitHub come TELEGRAM_CHAT_ID.")
        return len(chats)


def messaggio(pred: dict) -> str:
    righe = [f"<b>{escape(pred['name'])}, {pred['matchday']}ª giornata</b>"]
    giorno = None
    for m in pred["matches"]:
        data, _, ora = when(m).partition(", ")
        if data != giorno:
            righe.append(f"\n<i>{escape(data)}</i>")
            giorno = data
        righe.append(f"{ora + ' ' if ora else ''}{escape(m['home_team'])} - {escape(m['away_team'])}: "
                     f"<b>{LABELS[m['pick']]}</b> {pct(m['pick_prob'])}")
    r = pred.get("record") or {"n": 0}
    if r["n"]:
        righe.append(f"\nBilancio finora: {r['won']} su {r['n']} ({100 * r['won'] / r['n']:.0f}%)")
    righe.append("\nStime statistiche, non certezze.")
    return "\n".join(righe)
