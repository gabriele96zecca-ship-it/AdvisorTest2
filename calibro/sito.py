"""Costruisce la pagina pubblica, installabile sul telefono come un'app."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from html import escape
from pathlib import Path

from . import database as db
from . import engine
from .report import CSS, DARK, MONTHS, body

WEB = db.ROOT / "web"

EXTRA = """
:root{color-scheme:light dark}body{margin:0;background:#0a5c36;overflow-x:clip;font:16px/1.45 Barlow,'Segoe UI',system-ui,sans-serif}
nav{position:sticky;top:0;z-index:2;background:#07402a;display:flex;gap:4px;overflow-x:auto;padding:8px max(12px,3vw);scrollbar-width:none}
nav a{flex:none;color:#e4f2ea;text-decoration:none;padding:10px 14px;border-radius:4px;min-height:44px;box-sizing:border-box;white-space:nowrap}
nav a[aria-current]{background:#ffd21f;color:#1c1600;font-weight:600}
nav a:focus-visible{outline:3px solid #fff;outline-offset:-3px}
.js section{display:none}.js section.on{display:block}
.cb article.via{opacity:.6}
footer{color:#e4f2ea;padding:0 max(16px,3vw) 28px;font-size:14px}
.cb{padding-bottom:16px}
@media(prefers-color-scheme:dark){.cb%s body,footer{background:#062a1a}nav{background:#04190f}}
""" % DARK

JS = """{
document.documentElement.classList.add('js');
const links=[...document.querySelectorAll('nav a')],secs=[...document.querySelectorAll('section')];
const save=v=>{try{localStorage.setItem('lega',v)}catch{}},load=()=>{try{return localStorage.getItem('lega')}catch{return null}};
const show=()=>{const want=location.hash.slice(1)||load(),s=secs.find(x=>x.id===want)||secs[0];if(!s)return;
 secs.forEach(x=>x.classList.toggle('on',x===s));
 links.forEach(a=>a.hash==='#'+s.id?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));save(s.id)};
links.forEach(a=>a.addEventListener('click',e=>{e.preventDefault();history.replaceState(null,'',a.hash);show();scrollTo(0,0)}));
addEventListener('hashchange',show);show();
const started=()=>document.querySelectorAll('article[data-k]:not(.via)').forEach(a=>{
 if(a.dataset.k&&Date.parse(a.dataset.k)<Date.now()){a.classList.add('via');a.querySelector('.t').append(' (già iniziata)')}});
started();
const mine=document.body.dataset.v;
const check=async()=>{started();try{const r=await fetch('dati.json',{cache:'no-store'});if(r.ok&&(await r.json()).generato!==mine)location.reload()}catch{}};
document.addEventListener('visibilitychange',()=>{if(!document.hidden)check()});
if('serviceWorker'in navigator)navigator.serviceWorker.register('sw.js').catch(()=>{});
}"""

# Prima la rete, poi la copia salvata: senza connessione resta l'ultima versione vista.
SW = """const C='giornata-1';
self.addEventListener('install',e=>e.waitUntil(caches.open(C).then(c=>c.addAll(['./','dati.json','icona-192.png'])).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==location.origin)return;
 e.respondWith(fetch(e.request).then(r=>{if(r.ok){const k=r.clone();e.waitUntil(caches.open(C).then(c=>c.put(e.request,k)))}return r})
 .catch(()=>caches.match(e.request,{ignoreSearch:true}).then(r=>r||Response.error())))});
"""

MANIFEST = {
    "name": "Prossima giornata", "short_name": "Giornata", "lang": "it", "id": "./", "start_url": "./", "scope": "./",
    "display": "standalone", "background_color": "#0a5c36", "theme_color": "#07402a",
    "description": "Pronostici della prossima giornata con le percentuali.",
    "icons": [{"src": "icona-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "icona-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "icona-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}


def slug(name: str) -> str:
    return name.lower().replace(" ", "-")


def vuota(pred: dict) -> str:
    notes = "".join(f"<p>{escape(n)}</p>" for n in pred["notes"])
    return f'<div class="cb"><header><h1>{escape(pred["name"])}</h1><p>Nessuna partita in programma.</p></header><div class="note">{notes}</div></div>'


def dati(preds: list[dict], generato: str) -> dict:
    """Gli stessi numeri in formato leggibile da altri programmi."""
    return {"generato": generato, "campionati": [{
        "codice": p["league"], "nome": p["name"], "giornata": p["matchday"], "ultimo_risultato": p["last_result"],
        "dati_fermi": p["stale"], "partite": [{
            "inizio": m["kickoff"].isoformat(), "orario_confermato": m["time_confirmed"],
            "casa": m["home_team"], "ospite": m["away_team"], "pronostico": m["pick"],
            "probabilita": round(m["pick_prob"], 4), "mercati": {k: round(m["probs"][k], 4) for k in engine.MARKETS}}
            for m in p["matches"]]} for p in preds]}


def costruisci(preds: list[dict], now: datetime, dest: Path) -> Path:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    generato = now.isoformat(timespec="seconds")
    nav = "".join(f'<a href="#{slug(p["name"])}">{escape(p["name"])}</a>' for p in preds)
    secs = "".join(f'<section id="{slug(p["name"])}">{body(p) if p["matches"] else vuota(p)}</section>' for p in preds)
    html = f"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><title>Prossima giornata</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="Pronostici della prossima giornata con le percentuali."><meta name="theme-color" content="#07402a">
<link rel="manifest" href="manifest.webmanifest"><link rel="icon" href="icona-192.png"><link rel="apple-touch-icon" href="icona-192.png">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700&family=Barlow:wght@400;600&display=swap">
<style>{CSS}{EXTRA}</style></head><body data-v="{generato}"><nav aria-label="Campionati">{nav}</nav><main>{secs}</main>
<footer>Pagina calcolata il {now.day} {MONTHS[now.month - 1]} alle {now:%H:%M}.</footer>
<script>{JS}</script></body></html>"""
    (dest / "index.html").write_text(html, encoding="utf-8")
    (dest / "dati.json").write_text(json.dumps(dati(preds, generato), ensure_ascii=False), encoding="utf-8")
    (dest / "manifest.webmanifest").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=1), encoding="utf-8")
    (dest / "sw.js").write_text(SW, encoding="utf-8")
    for f in WEB.glob("*.png"):
        shutil.copy(f, dest / f.name)
    return dest
