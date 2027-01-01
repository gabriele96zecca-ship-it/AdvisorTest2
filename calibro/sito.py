"""Costruisce la pagina pubblica, installabile sul telefono come un'app."""
from __future__ import annotations

import json
import zlib
import shutil
from datetime import datetime
from html import escape
from pathlib import Path

from . import database as db
from . import engine
from .names import LEAGUES
from .report import CSS, DARK, DAYS, LABELS, MONTHS, body, odd, orario, pct, tags, thousands

WEB = db.ROOT / "web"
TUTTE = "TUTTE"
SCHEDINA = "SCHEDINA"
SCRIPT = ("quote.js", "schedina.js", "pdf.js")

# Prova su 11.406 partite dal 2008 al 2019 (5 campionati maggiori) con quote reali 1X2 e Over/Under 2.5.
ESATTI = {"n": "11.406", "detto": "12,6", "uscito": "12,2", "tre": "circa 1 volta su 400"}
SCHEDINE = {"n": "3.390", "detta": "10,4", "vinta": "10,9", "resa": 89, "resa5": 73, "tutte": 54}

EXTRA = """
:root{color-scheme:light dark}body{margin:0;background:#0a5c36;overflow-x:clip;font:16px/1.45 Barlow,'Segoe UI',system-ui,sans-serif}
nav{position:sticky;top:0;z-index:2;background:#07402a;padding:8px max(16px,3vw)}
nav div{display:flex;align-items:center;gap:10px;max-width:1240px;margin:auto;color:#e4f2ea}
nav select{flex:1;min-width:0;max-width:460px;min-height:48px;font:600 17px Barlow,'Segoe UI',system-ui,sans-serif;color:#1c1600;
 background:#ffd21f url("data:image/svg+xml,%%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='9'%%3E%%3Cpath d='M1 1l6 6 6-6' fill='none' stroke='%%231c1600' stroke-width='2'/%%3E%%3C/svg%%3E") no-repeat right 14px center;
 border:0;border-radius:4px;padding:0 38px 0 14px;appearance:none;-webkit-appearance:none;text-overflow:ellipsis}
nav select:focus-visible{outline:3px solid #fff;outline-offset:2px}
nav button{flex:none;min-height:48px;padding:0 14px;border:2px solid #e4f2ea;border-radius:4px;background:none;color:#fff;font:600 16px Barlow,'Segoe UI',system-ui,sans-serif}
nav button.on{background:#fff;color:#07402a;border-color:#fff}
@media(max-width:560px){nav:has(button) label{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%%)}}
details summary{padding:12px 0;font-weight:600;cursor:pointer}
#mancanti ul,#esempi ul{margin:0;padding-left:18px;max-height:40vh;overflow:auto}#esempi li{overflow-wrap:anywhere}#mancanti li,#esempi li{margin:6px 0}
.vai{display:inline-block;margin-top:14px;padding:12px 18px;border-radius:4px;background:#ffd21f;color:#1c1600;font-weight:600;text-decoration:none}
.stretta{max-width:620px;margin:auto;display:grid;gap:16px}#schedina label{display:block;margin-bottom:4px;font-weight:600;font-size:15px}
#schedina input,#schedina article select{width:100%%;min-height:48px;padding:0 12px;border:1px solid var(--soft);border-radius:4px;background:var(--card);color:var(--ink);font:17px Barlow,'Segoe UI',system-ui,sans-serif}
#schedina button{min-height:48px;padding:0 14px;border:1px solid var(--soft);border-radius:4px;background:var(--tile);color:var(--ink);font:600 16px Barlow,'Segoe UI',system-ui,sans-serif}
#schedina .si{background:#ffd21f;border-color:#ffd21f;color:#1c1600;font-size:18px}#schedina details>*{margin-top:10px}#schedina details ul{list-style:none;padding:0;display:grid;gap:8px}
.chip{display:flex;flex-wrap:wrap;gap:6px}.chip input{flex:1 1 80px}.chip button{flex:none}.due{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.giocate{list-style:none;padding:0;display:grid}.giocate li{display:flex;gap:12px;justify-content:space-between;align-items:center;padding:12px 0;border-top:1px solid var(--line)}
.giocate li:first-child{border-top:0;padding-top:0}.giocate b,.giocate small{display:block}.giocate b{font-size:17px}.scelta{text-align:right;flex:none}.scelta strong,.scelta span{display:block}
.scelta span{font-size:20px;font-weight:600;font-variant-numeric:tabular-nums}#schedina .scelta button{min-height:44px;padding:0;border:0;background:none;font-weight:400;font-size:15px;color:var(--soft);text-decoration:underline}
#schedina [hidden]{display:none}#s-esito{scroll-margin-top:80px}#schedina .pick{justify-content:space-between}#schedina .pick small{display:block;font:15px/1.2 Barlow,'Segoe UI',system-ui,sans-serif;text-align:right}.azioni{display:flex;gap:8px;flex-wrap:wrap}#s-esito .vuoto{background:var(--card);border-radius:6px;padding:16px}
footer button{display:block;min-height:44px;margin-top:8px;padding:0;border:0;background:none;color:inherit;font:inherit;text-decoration:underline;text-align:left}
.cb .day strong{text-align:center}.cb .day .q{color:inherit}
dialog{box-sizing:border-box;border:0;border-radius:8px;padding:22px;width:min(440px,calc(100vw - 32px));background:light-dark(#fff,#10201a);color:light-dark(#0d1f16,#eaf4ee)}
dialog::backdrop{background:#000a}
dialog h2{font:700 30px/1.05 'Barlow Condensed','Arial Narrow',sans-serif;margin:0 0 10px}dialog p{margin:0 0 12px}
dialog a{color:light-dark(#0a5c36,#6fd6a2)}dialog label{display:block;font-weight:600;margin-bottom:6px}
dialog input,dialog select{width:100%%;box-sizing:border-box;min-height:48px;font-size:16px;padding:0 12px;border:2px solid #93a89c;border-radius:4px;background:light-dark(#fff,#1b3027);color:inherit;margin-bottom:12px}
dialog button{min-height:48px;padding:0 16px;border:0;border-radius:4px;font:600 16px Barlow,'Segoe UI',system-ui,sans-serif;background:light-dark(#eef4f0,#1b3027);color:inherit;margin:0 6px 8px 0}
dialog button.si{background:#ffd21f;color:#1c1600}dialog small{display:block;font-size:14px;color:light-dark(#51645a,#a3b8ad)}
#statoquote:empty{display:none}
nav option,nav optgroup{background:#fff;color:#0d1f16}
main{min-height:70vh}
.cb article{scroll-margin-top:76px}.cb article.via{opacity:.6}
.cb .day{max-width:1240px;margin:0 auto 16px;background:var(--card);border-radius:6px;padding:14px 16px 6px}
.cb .day h2{margin:0 0 6px}
.cb .day a{display:grid;grid-template-columns:76px 1fr auto;gap:2px 12px;align-items:center;padding:10px 0;border-top:1px solid var(--line);color:var(--ink);text-decoration:none}
.cb .day a.via{display:none}article.via .w::after{content:' (già iniziata)'}
.cb .day .w{font-size:14px;color:var(--soft);line-height:1.3}.cb .day .w b{display:block;color:var(--ink)}.cb .day .w:not(.certo) b{font-weight:400;font-size:13px;color:var(--soft)}
.cb .day b{font-weight:600;overflow-wrap:anywhere}.cb .day small{display:block;color:var(--soft);font-size:14px}
.cb .day strong{background:var(--mark);color:var(--markink);border-radius:3px;padding:4px 8px;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}
.msg{color:#fff;padding:32px max(16px,3vw);max-width:60ch}
footer{color:#e4f2ea;padding:0 max(16px,3vw) 28px;font-size:14px}
.cb{padding-bottom:16px}
@media(prefers-color-scheme:dark){.cb%s body,footer{background:#062a1a}nav{background:#04190f}}
""" % DARK

JS = """{
const sel=document.getElementById('campionato'),box=document.querySelector('main');
const codes=[...sel.options].map(o=>o.value);
const save=v=>{try{localStorage.setItem('campionato',v)}catch{}},load=()=>{try{return localStorage.getItem('campionato')}catch{return null}};
const pick=()=>[location.hash.slice(1),load()].find(v=>codes.includes(v))||sel.value;
const started=()=>box.querySelectorAll('[data-k]:not(.via)').forEach(a=>{
 if(a.dataset.k&&Date.parse(a.dataset.k)<Date.now()){a.classList.add('via')}
 }),empty=()=>box.querySelectorAll('.day').forEach(d=>{d.hidden=!d.querySelector('a:not(.via)')});
let now='',turn=0;
const show=async goto=>{const c=pick(),mine=++turn;sel.value=c;if(c!=='SCHEDINA')save(c);
 if(c!==now){try{const r=await fetch('c/'+c+'.html',{cache:'no-cache'});if(!r.ok)throw 0;const t=await r.text();if(mine!==turn)return;box.innerHTML=t;now=c}
  catch{if(mine!==turn)return;now='';box.innerHTML='<p class="msg">Questo campionato non è ancora salvato sul telefono. Controlla la connessione e sceglilo di nuovo.</p>'}
  started();empty();globalThis.Quote?.applica(box);globalThis.Schedina?.avvia(box)}
 const el=goto&&document.getElementById(goto);el?el.scrollIntoView():scrollTo(0,0)};
sel.addEventListener('change',()=>{history.replaceState(null,'','#'+sel.value);show()});
box.addEventListener('click',e=>{const a=e.target.closest('a[data-a]');if(!a)return;e.preventDefault();
 history.pushState(null,'','#'+a.dataset.a.replace(/-\\d+$/,''));show(a.dataset.a)});
addEventListener('popstate',()=>show());
if(!codes.includes(location.hash.slice(1)))history.replaceState(null,'','#'+pick());
show();
const mine=document.body.dataset.v;
const check=async()=>{started();empty();try{const r=await fetch('versione.json',{cache:'no-store'});if(r.ok&&(await r.json()).generato!==mine)location.reload()}catch{}};
document.addEventListener('visibilitychange',()=>{if(!document.hidden)check()});
if('serviceWorker'in navigator)navigator.serviceWorker.register('sw.js').catch(()=>{});
}"""

# Prima la rete, poi la copia salvata: senza connessione restano i campionati gia' aperti.
SW = """const C='giornata-6';
self.addEventListener('install',e=>e.waitUntil(caches.open(C).then(c=>c.addAll(['./','versione.json','dati.json','quote.js','schedina.js','pdf.js','c/SCHEDINA.html','icona-192.png','c/TUTTE.html','c/I1.html'])).catch(()=>{}).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==location.origin)return;
 e.respondWith(fetch(e.request,{cache:'no-cache'}).then(r=>{if(r.ok){const k=r.clone();e.waitUntil(caches.open(C).then(c=>c.put(e.request,k)))}return r})
 .catch(()=>caches.match(e.request,{ignoreSearch:true}).then(r=>r||Response.error())))});
"""

MANIFEST = {
    "name": "Prossima giornata", "short_name": "Giornata", "lang": "it", "id": "./", "start_url": "./", "scope": "./",
    "display": "standalone", "background_color": "#0a5c36", "theme_color": "#07402a",
    "description": "Pronostici della prossima giornata con le percentuali.",
    "icons": [{"src": "icona-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "icona-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "icona-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}


def vuota(pred: dict) -> str:
    notes = "".join(f"<p>{escape(n)}</p>" for n in pred["notes"])
    return (f'<div class="cb"><header><h1>{escape(pred["name"])}</h1><p>Nessuna partita da mostrare.</p></header>'
            f'<div class="note">{notes}</div></div>')


def tutte(preds: list[dict], record: dict) -> str:
    """Elenco di tutte le partite in ordine di orario; toccandone una si apre la sua scheda."""
    righe = sorted(((m["kickoff"], p["league"], i, p, m) for p in preds if not p["stale"]
                    for i, m in enumerate(p["matches"])), key=lambda x: x[:3])
    giorni: dict = {}
    for k, _, i, p, m in righe:
        dove = p["name"] if f"({p['country']})" in p["name"] else f"{p['name']}, {p['country']}"
        giorni.setdefault(k.date(), []).append(
            f'<a href="#{p["league"]}" data-a="{p["league"]}-{i}" {tags(m)}>'
            f'{orario(m)}'
            f'<span><b>{escape(m["home_team"])} - {escape(m["away_team"])}</b><small>{escape(dove)}</small></span>'
            f'<strong data-m="{m["pick"]}">{LABELS[m["pick"]]} {pct(m["pick_prob"])}{odd(m, m["pick"])}</strong></a>')
    blocchi = "".join(f'<section class="day"><h2>{DAYS[g.weekday()]} {g.day} {MONTHS[g.month - 1]}</h2>{"".join(r)}</section>'
                      for g, r in giorni.items())
    n = len({p["league"] for *_, p, _ in righe})
    fermi = [p["name"] for p in preds if p["stale"] and p["matches"]]
    note = f"<p>Esclusi perché i risultati non si aggiornano: {escape(', '.join(fermi))}.</p>" if fermi else ""
    if record["n"]:
        note += (f"<p><b>Bilancio reale, tutti i campionati.</b> Pronostici principali usciti finora: {thousands(record['won'])} su "
                 f"{thousands(record['n'])} ({100 * record['won'] / record['n']:.0f}%).</p>")
    return (f'<div class="cb"><header><h1>Tutte le partite</h1><p>{len(righe)} partite in {n} campionati, in ordine di orario. '
            f'Tocca una partita per vedere tutti i mercati.</p>{VAI}</header>{blocchi}'
            f'<div class="note">{note}<p>Le ore mancanti arrivano dal bookmaker, appena apre la partita. Stime statistiche, non certezze.</p></div></div>')


VAI = '<a class="vai" href="#SCHEDINA" data-a="SCHEDINA">Crea una schedina</a>'


def schedina(preds: list[dict]) -> str:
    """Modulo della schedina: i calcoli li fa web/schedina.js con le quote scaricate dal telefono."""
    con = [p for p in preds if p["matches"] and not p["stale"]]
    dove = "".join(f'<option value="{p["league"]}">{escape(p["name"])} ({len(p["matches"])})</option>' for p in con)
    chip = "".join(f'<button type="button" data-quota="{q}">{q}</button>' for q in (3, 5, 8, 15, 30))
    return f"""<div class="cb" id="schedina"><header><h1>Crea una schedina</h1><p>Scegli a che quota vuoi arrivare: cerco la combinazione con più probabilità di uscire.</p></header>
<div class="stretta"><article id="s-servono" hidden><p id="s-perche"></p><button class="si" id="s-apriquote" type="button">Apri Quote</button></article>
<form id="s-modulo" hidden><article>
<div><label for="s-dove">Partite di</label><select id="s-dove">{dove}<option value="{TUTTE}">Tutti i campionati</option></select></div>
<div><label for="s-quotatot">Quota totale</label><div class="chip"><input id="s-quotatot" inputmode="decimal" autocomplete="off" value="8">{chip}</div></div>
<div class="due"><div><label for="s-puntata">Puntata in euro</label><input id="s-puntata" inputmode="decimal" autocomplete="off" value="5"></div>
<div><label for="s-numero">Quante partite</label><select id="s-numero"><option value="1">Almeno 1</option><option value="2">Almeno 2</option><option value="3" selected>Almeno 3</option><option value="4">Almeno 4</option><option value="5">Almeno 5</option><option value="6">Almeno 6</option><option value="tutte">Tutte</option></select></div></div>
<div><label for="s-tipo">Tipo di giocate</label><select id="s-tipo"><option value="tutte">Semplici e combo, le migliori</option><option value="una">Con almeno una combo</option><option value="combo">Solo combo</option><option value="semplici">Solo semplici</option><optgroup label="Segni fissi, senza doppia chance"><option value="fissi">Fissi normali e combo</option><option value="fissisoli">Solo fissi normali: 1, X, 2</option><option value="fissicombo">Solo fissi in combo: 1 + Over</option></optgroup><optgroup label="Gol"><option value="esatti">Solo risultati esatti: 1-0, 2-1</option></optgroup></select></div>
<details><summary>Aggiungi una combo o un risultato esatto</summary><p class="t">Se la quota non compare da sola, o vuoi quella precisa, leggila nell\'app del bookmaker e scrivila.</p>
<div><label for="s-mpartita">Partita</label><select id="s-mpartita"></select></div><div><label for="s-mgiocata">Giocata</label><select id="s-mgiocata"></select></div>
<div><label for="s-mquota">Quota che vedi</label><div class="chip"><input id="s-mquota" inputmode="decimal" autocomplete="off"><button type="button" id="s-aggiungi">Aggiungi</button></div></div>
<p id="s-mstato" role="status"></p><ul id="s-fisse"></ul></details>
<button class="si">Crea la schedina</button></article></form><div id="s-esito" aria-live="polite"></div></div>
<div class="note stretta"><p><b>Come sceglie.</b> La probabilità viene dalle quote, tolto il margine del bookmaker. Non propone mai giocate contro una favorita netta, scarta gli esiti che il modello vede molto peggio delle quote e divide il rischio fra le partite.</p>
<p><b>Quanto rende davvero.</b> Su {SCHEDINE["n"]} schedine di prova a quota 8, fatte con partite e quote vere del passato, ne dichiarava vincenti il {SCHEDINE["detta"]}% e ne ha vinte il {SCHEDINE["vinta"]}%.
Su 100 € giocati ne sono tornati {SCHEDINE["resa"]}. Più partite metti, più si perde: con almeno 5 ne tornavano {SCHEDINE["resa5"]}, con tutte quelle di un campionato {SCHEDINE["tutte"]}. La prova riguarda le giocate semplici.</p>
<p><b>Le combo costano di più.</b> Su quelle di Eurobet il margine è circa il 16%, contro il 5% di una giocata semplice: con tre combo tornano in media 59 € su 100.</p>
<p><b>I risultati esatti escono di rado.</b> Su {ESATTI["n"]} partite passate il più probabile, calcolato dalle quote 1X2 e Under/Over, doveva uscire il {ESATTI["detto"]}% delle volte ed è uscito il {ESATTI["uscito"]}%. Tre insieme si prendono {ESATTI["tre"]}.</p>
<p>Il gioco è vietato ai minori di 18 anni e può causare dipendenza. Gioca solo quello che puoi permetterti di perdere.</p></div></div>"""


def tendina(preds: list[dict]) -> str:
    """Menu a tendina: prima 'tutte', poi un gruppo per paese con il numero di partite."""
    totale = sum(len(p["matches"]) for p in preds if not p["stale"])
    out, paese = [f'<option value="{TUTTE}">Tutte le partite ({totale})</option><option value="{SCHEDINA}">Crea una schedina</option>'], None
    scelta = next((p["league"] for p in preds if p["matches"]), TUTTE)
    for p in preds:
        if p["country"] != paese:
            out.append(("</optgroup>" if paese else "") + f'<optgroup label="{escape(p["country"])}">')
            paese = p["country"]
        quante = f"({len(p['matches'])})" if p["matches"] else "- in attesa"
        out.append(f'<option value="{p["league"]}"{" selected" if p["league"] == scelta else ""}>'
                   f'{escape(LEAGUES[p["league"]]["name"])} {quante}</option>')
    return "".join(out) + ("</optgroup>" if paese else "")


def dati(preds: list[dict], generato: str) -> dict:
    """Gli stessi numeri in formato leggibile da altri programmi."""
    return {"generato": generato, "campionati": [{
        "codice": p["league"], "paese": p["country"], "nome": p["name"], "giornata": p["matchday"], "ultimo_risultato": p["last_result"],
        "dati_fermi": p["stale"], "partite": [{
            "inizio": m["kickoff"].isoformat(), "orario_confermato": m["time_confirmed"],
            "casa": m["home_team"], "ospite": m["away_team"], "nomi_casa": (m.get("names") or [[m["home_team"]]])[0],
            "nomi_ospite": (m.get("names") or [0, [m["away_team"]]])[1],
            "gol": [round(m["lambda_home"], 4), round(m["lambda_away"], 4), m["rho"]], "pronostico": m["pick"],
            "probabilita": round(m["pick_prob"], 4), "mercati": {k: round(m["probs"][k], 4) for k in engine.MARKETS}}
            for m in p["matches"]]} for p in preds]}


# Cambia insieme ai file: il telefono non puo' tenersi uno script vecchio con una pagina nuova.
VERSIONE = f"{zlib.crc32(b''.join((WEB / f).read_bytes() for f in SCRIPT)):08x}"

PANNELLO = """<dialog id="pannello" aria-labelledby="titoloquote"><h2 id="titoloquote">Quote</h2>
<p id="statoquote" role="status"></p>
<form id="senzachiave"><p>Le quote le scarica il tuo telefono da odss-api.com con una chiave tua. Restano qui: gli altri che aprono la pagina non le vedono.</p>
<p>1. Crea la chiave gratuita su <a href="https://odss-api.com/en/signup" target="_blank" rel="noopener">odss-api.com</a> (500 richieste al mese).<br>2. <span id="incolla">Incollala qui sotto.</span></p>
<div id="campochiave"><label for="chiave">Chiave personale</label><input id="chiave" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="odss_live_..."></div>
<button class="si">Salva</button></form>
<div id="conchiave" hidden><label for="libro">Bookmaker</label><select id="libro"></select>
<button class="si" id="adesso" type="button">Aggiorna ora</button><button id="togli" type="button">Togli la chiave</button>
<p>Con la pagina aperta si aggiornano da sole ogni 15 minuti, più spesso con i piani a pagamento.</p>
<details id="mancanti" hidden><summary></summary><ul></ul></details>
<details id="esempi" hidden><summary>Combo non riconosciute</summary><ul></ul></details></div>
<button id="chiudi" type="button">Chiudi</button>
<small>Prima di giocare controlla la quota sul sito del bookmaker. Il gioco è vietato ai minori di 18 anni e può causare dipendenza.</small></dialog>"""


def costruisci(preds: list[dict], now: datetime, dest: Path) -> Path:
    dest = Path(dest)
    (dest / "c").mkdir(parents=True, exist_ok=True)
    generato = now.isoformat(timespec="seconds")
    record = {k: sum(p.get("record", {}).get(k, 0) for p in preds) for k in ("n", "won")}
    pagine = {p["league"]: body(p).replace("</header>", VAI + "</header>", 1) if p["matches"] else vuota(p) for p in preds}
    pagine[TUTTE] = tutte(preds, record)
    pagine[SCHEDINA] = schedina(preds)
    for code, testo in pagine.items():
        (dest / "c" / f"{code}.html").write_text(testo, encoding="utf-8")
    html = f"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><title>Prossima giornata</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="Pronostici della prossima giornata con le percentuali."><meta name="theme-color" content="#07402a">
<link rel="manifest" href="manifest.webmanifest"><link rel="icon" href="icona-192.png"><link rel="apple-touch-icon" href="icona-192.png">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700&family=Barlow:wght@400;600&display=swap">
<style>{CSS}{EXTRA}</style></head><body data-v="{generato}">
<nav><div><label for="campionato">Campionato</label><select id="campionato">{tendina(preds)}</select></div></nav>
<main><p class="msg">Carico i pronostici...</p></main>
<footer>Pagina calcolata il {now.day} {MONTHS[now.month - 1]} alle {now:%H:%M}.<button id="quote" type="button">Facoltativo: quote Eurobet e SNAI con una chiave personale</button></footer>{PANNELLO}
{"".join(f'<script src="{f}?v={VERSIONE}"></script>' for f in SCRIPT)}<script>{JS}</script></body></html>"""
    (dest / "index.html").write_text(html, encoding="utf-8")
    (dest / "versione.json").write_text(json.dumps({"generato": generato}), encoding="utf-8")
    (dest / "dati.json").write_text(json.dumps(dati(preds, generato), ensure_ascii=False), encoding="utf-8")
    (dest / "manifest.webmanifest").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=1), encoding="utf-8")
    (dest / "sw.js").write_text(SW, encoding="utf-8")
    for f in (*WEB.glob("*.png"), *(WEB / f for f in SCRIPT)):
        shutil.copy(f, dest / f.name)
    return dest
