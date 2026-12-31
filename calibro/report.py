"""Pagina dei pronostici: usata dentro l'app e come file HTML da portare sul telefono."""
from __future__ import annotations

from datetime import datetime
from html import escape

from .names import BIG5, LEAGUES

DAYS = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
MONTHS = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]

LABELS = {"1": "1", "X": "X", "2": "2", "1X": "1X", "X2": "X2", "12": "12", "GG": "GG", "NG": "NG",
          **{f"O{n}.5": f"Over {n}.5" for n in range(5)}, **{f"U{n}.5": f"Under {n}.5" for n in range(5)}}
GROUPS = [("Doppia chance", ("1X", "X2", "12")), ("Goal", ("GG", "NG")),
          ("1.5 gol", ("O1.5", "U1.5")), ("2.5 gol", ("O2.5", "U2.5")), ("3.5 gol", ("O3.5", "U3.5"))]

# Misurato su stagioni non usate per la taratura: ACCURACY i 5 campionati maggiori (con i tiri
# in porta), OTHERS altri 15 campionati (solo gol).
OTHERS = {"n": 5150, "pick": 71.7, "sign": 48.8}
VERIFIED = {"E1", "E2", "E3", "D2", "I2", "SP2", "F2", "N1", "P1", "B1", "T1", "G1", "SC0", "AUT", "BRA"}
ACCURACY = {"n": 4258, "pick": 73.9, "pick_exp": 72.1, "sign": 52.5, "ou": 57.2, "gg": 55.8,
            "ev_n": 160, "ev_bets": 188, "ev_roi": -11}


def explain(k: str, home: str, away: str) -> str:
    return {"1": f"vince {home}", "X": "pareggio", "2": f"vince {away}",
            "1X": f"{home} non perde", "X2": f"{away} non perde", "12": "non finisce pari",
            "GG": "segnano entrambe", "NG": "almeno una non segna",
            "O1.5": "almeno 2 gol", "O2.5": "almeno 3 gol", "U2.5": "al massimo 2 gol",
            "U3.5": "al massimo 3 gol"}.get(k, LABELS[k])


def thousands(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def trust(league: str) -> str:
    """Quanto e' stato verificato il metodo su questo campionato."""
    if league in BIG5:
        a = ACCURACY
        return (f"Nella verifica su {thousands(a['n'])} partite passate dei 5 campionati maggiori il pronostico principale "
                f"è uscito il {a['pick']:.0f}% delle volte e il segno secco 1X2 il {a['sign']:.0f}%.")
    o = OTHERS
    text = (f"su {thousands(o['n'])} partite di 15 campionati minori il pronostico principale è uscito il "
            f"{o['pick']:.0f}% delle volte e il segno secco 1X2 il {o['sign']:.0f}%.")
    if league in VERIFIED:
        return ("Nella verifica " + text
                + (" Le serie inferiori sono più equilibrate e quindi più difficili da prevedere." if "up" in LEAGUES[league] else ""))
    return "Su questo campionato il metodo non è stato verificato. Altrove, " + text


def orario(m: dict) -> str:
    """Giorno e ora accanto alla partita. Se l'ora non e' confermata la pagina la prende dal bookmaker (web/quote.js)."""
    k = m["kickoff"]
    ora = f"{k:%H:%M}" if m["time_confirmed"] else "ora da confermare"
    return f'<time class="w{" certo" if m["time_confirmed"] else ""}"><span>{DAYS[k.weekday()]} {k.day} {MONTHS[k.month - 1]}</span> <b>{ora}</b></time>'


def pct(p: float) -> str:
    return f"{100 * p:.0f}%"


def when(m: dict) -> str:
    k = m["kickoff"]
    day = f"{DAYS[k.weekday()]} {k.day} {MONTHS[k.month - 1]}"
    return f"{day}, {k:%H:%M}" if m["time_confirmed"] else f"{day}, ora da confermare"


def level(conf: float) -> str:
    return "alta" if conf >= 85 else "media" if conf >= 70 else "bassa"


CSS = """
.cb{--field:#0a5c36;--stripe:#0c6a3f;--card:#fff;--ink:#0d1f16;--soft:#51645a;--line:#d9e3dd;--tile:#eef4f0;
 --mark:#ffd21f;--markink:#1c1600;--b1:#0a5c36;--bx:#93a89c;--b2:#12324f;color:var(--ink);
 background:repeating-linear-gradient(90deg,var(--field) 0 90px,var(--stripe) 90px 180px);
 font:16px/1.45 Barlow,'Segoe UI',system-ui,sans-serif;padding:28px max(16px,3vw) 32px}
.cb *{box-sizing:border-box;min-width:0;margin:0}
.cb h1,.cb h2,.cb .big{font-family:'Barlow Condensed','Arial Narrow',sans-serif;font-weight:700;line-height:1.05}
.cb header{max-width:1240px;margin:0 auto 22px;color:#fff}
.cb h1{font-size:clamp(34px,7vw,52px);color:#fff;padding:0}
.cb header p{margin-top:8px;max-width:64ch;color:#e4f2ea}
.cb header .al{background:#b3261e;color:#fff;padding:10px 14px;border-radius:4px;font-weight:600}
.cb .grid{max-width:1240px;margin:auto;display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(min(100%,340px),1fr))}
.cb article{background:var(--card);border-radius:6px;padding:16px;display:flex;flex-direction:column;gap:14px}
.cb .t{color:var(--soft);font-size:14px}
.cb h2{font-size:27px;color:var(--ink);padding:0;margin-top:2px}
.cb .pick{background:var(--mark);color:var(--markink);display:flex;align-items:center;gap:12px;padding:10px 14px;border-radius:4px}
.cb .pick .big{font-size:32px;white-space:nowrap;flex:none}
.cb .pick .big:last-child{margin-left:auto}
.cb .pick span{font-size:15px;line-height:1.25}
.cb .bar{display:flex;height:10px;gap:2px;margin-bottom:6px}
.cb .bar i{display:block}
.cb .s{display:grid;grid-template-columns:repeat(3,1fr);text-align:center}
.cb .s div:first-child{text-align:left}.cb .s div:last-child{text-align:right}
.cb .s b{font-size:20px;font-variant-numeric:tabular-nums}
.cb .g{display:grid;grid-template-columns:112px 1fr;gap:6px 10px;align-items:center;font-size:15px}
.cb .g>span{color:var(--soft);font-size:14px}
.cb .g div{display:flex;gap:6px}
.cb .g em{flex:1;font-style:normal;background:var(--tile);padding:5px 2px;border-radius:3px;text-align:center;white-space:nowrap;font-variant-numeric:tabular-nums}
.cb .g em.on{background:var(--ink);color:var(--card);font-weight:600}
.cb dl{display:grid;grid-template-columns:112px 1fr;gap:4px 10px;font-size:14px;border-top:1px solid var(--line);margin:0;padding:12px 0 0}
.cb dt{color:var(--soft);font-weight:400}.cb dd{margin:0;font-size:14px;font-variant-numeric:tabular-nums}
.cb .q{display:block;font-size:14px;font-weight:600;line-height:1.2;font-variant-numeric:tabular-nums}.cb .q[hidden]{display:none}
.cb em .q{border-top:1px solid color-mix(in srgb,currentColor 25%,transparent);margin-top:3px;padding-top:3px}
.cb .pick .q{font:600 15px/1.2 Barlow,'Segoe UI',system-ui,sans-serif;text-align:right}.cb .pick .q::before{content:'quota '}
.cb .w{display:block;font-size:17px;font-variant-numeric:tabular-nums}.cb .w b{font-weight:600}
.cb .q i{display:block;font-size:12px;font-style:normal;font-weight:400;line-height:1.2}
.cb .x{border-top:1px solid var(--line);font-size:15px}.cb .x summary{padding:12px 0 4px;font-weight:600;cursor:pointer}
.cb .x table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}.cb .x th,.cb .x td{padding:6px 0;text-align:right;font-weight:400}
.cb .x th:first-child{text-align:left}.cb .x th[scope=col]{color:var(--soft);font-size:14px;padding-top:12px}.cb .x tr[data-c]{border-top:1px solid var(--line)}
.cb .x .q{display:inline;margin-left:8px}.cb .x p{margin-top:8px}
.cb .note{max-width:1240px;margin:22px auto 0;color:#e4f2ea;font-size:15px;display:grid;gap:8px}
@media(max-width:480px){.cb .g{grid-template-columns:84px 1fr}.cb .g div{gap:4px}.cb .g em{font-size:14px}
 .cb .pick .big{font-size:28px}}
.cb .note p{max-width:78ch}.cb .note b{color:#fff}
"""
DARK = """{--field:#062a1a;--stripe:#08321f;--card:#10201a;--ink:#eaf4ee;--soft:#a3b8ad;--line:#284036;--tile:#1b3027;
 --b1:#38b97c;--bx:#6d8478;--b2:#6fa8dc}"""


def title_of(pred: dict) -> str:
    return pred["name"] + (f", {pred['matchday']}ª giornata" if pred["matchday"] else ", prossime partite")


def tags(m: dict) -> str:
    """Attributi con cui il telefono riconosce la partita quando scarica le quote."""
    h, a = ("|".join(n.replace("|", " ") for n in names) for names in m.get("names") or ([m["home_team"]], [m["away_team"]]))
    start = m["kickoff"].isoformat()
    return (f'data-k="{start if m["time_confirmed"] else ""}" data-d="{start}" '
            f'data-h="{escape(h)}" data-o="{escape(a)}" data-l="{m["lambda_home"]:.4f} {m["lambda_away"]:.4f} {m["rho"]}"')


def odd(m: dict, k: str) -> str:
    """Quota Bet365 pubblica, solo dove esiste davvero: 1, X, 2 e Over/Under 2.5."""
    v = m.get(f"Odds_{k.replace('.', '')}")
    return f'<small class="q b" aria-label="quota Bet365">{v:.2f}</small>'.replace(".", ",") if v else ""


def combo_label(c: str) -> str:
    return " + ".join(LABELS[k] for k in c.split("+"))


def fair(p: float) -> str:
    """Quota giusta: quella che, a lungo andare, non fa vincere ne' perdere. Sotto questa si perde."""
    return f"{1 / p:.2f}".replace(".", ",") if p > 0.0005 else "-"


def extra(m: dict) -> str:
    """Combo della squadra favorita e risultati esatti, chiusi finche' non si toccano."""
    p, c = m["probs"], m["combos"]
    s, d = ("1", "1X") if p["1"] >= p["2"] else ("2", "X2")
    keys = [f"{s}+{g}" for g in ("O1.5", "O2.5", "GG", "NG")] + [f"{d}+{g}" for g in ("O1.5", "O2.5", "GG", "U3.5")] + ["GG+O2.5"]
    line = lambda k, label, q: f'<tr data-c="{k}"><th scope="row">{label}</th><td>{pct(q)}</td><td>{fair(q)}</td></tr>'
    head = lambda t: f'<tr><th scope="col">{t}</th><th scope="col">Probabilità</th><th scope="col">Quota giusta</th></tr>'
    return (f'<details class="x"><summary>Combo e risultati esatti</summary><table>{head("Combo")}'
            + "".join(line(k, combo_label(k), c[k]) for k in keys) + head("Risultato")
            + "".join(line(f"cs:{r}", r, q) for r, q in m["scores"][:6])
            + '</table><p class="t">La quota giusta è il punto di pareggio: se il bookmaker paga meno, a lungo andare si perde.</p></details>')


def card(m: dict, anchor: str = "") -> str:
    e, p = escape, m["probs"]
    h, a = e(m["home_team"]), e(m["away_team"])
    bar = "".join(f'<i style="width:{100 * p[k]:.1f}%;background:var(--b{c})"></i>'
                  for k, c in (("1", "1"), ("X", "x"), ("2", "2")))
    signs = "".join(f"<div data-m='{k}'><b>{pct(p[k])}</b><br><span class='t'>{k}</span>{odd(m, k)}</div>" for k in "1X2")
    groups = ""
    for title, keys in GROUPS:
        best = max(keys, key=lambda k: p[k])
        cells = "".join(f'<em data-m="{k}" class="{"on" if k == best else ""}">'
                        f'{LABELS[k].split()[0] if " " in LABELS[k] else k} {pct(p[k])}{odd(m, k)}</em>' for k in keys)
        groups += f"<span>{title}</span><div>{cells}</div>"
    scores = ", ".join(f"{s} ({pct(q)})" for s, q in m["scores"][:3])
    rows = [("Risultati esatti", scores),
            ("Gol attesi", f"{m['lambda_home']:.1f} - {m['lambda_away']:.1f}"),
            ("Ultime 5", f"{m['form_home']['last'] or 'n.d.'} / {m['form_away']['last'] or 'n.d.'}"),
            ("Solidità stima", f"{level(m['confidence'])} ({m['confidence']:.0f}/100)")]
    if m["odds_available"]:
        rows.append(("Quote Bet365", "raccolte prima del turno: possono essere cambiate"))
        rows.append(("Secondo Bet365", " · ".join(f"{k} {pct(m[f'Book_{k}'])}" for k in "1X2")))
    else:
        rows.append(("Quote Bet365", "non ancora pubblicate"))
    if m["warnings"]:
        rows.append(("Attenzione", e("; ".join(m["warnings"]))))
    info = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    return (f'<article id="{anchor}" {tags(m)}><div>{orario(m)}<h2>{h} - {a}</h2></div>'
            f'<div class="pick"><div class="big">{LABELS[m["pick"]]}</div>'
            f'<span>{e(explain(m["pick"], m["home_team"], m["away_team"]))}</span>'
            f'<div class="big" data-m="{m["pick"]}">{pct(m["pick_prob"])}{odd(m, m["pick"])}</div></div>'
            f'<div><div class="bar">{bar}</div><div class="s">{signs}</div></div>'
            f'<div class="g">{groups}</div><dl>{info}<dt class="qs" hidden>Quote personali</dt><dd class="qs" hidden></dd></dl>{extra(m)}</article>')


def body(pred: dict) -> str:
    title = escape(title_of(pred))
    upd = ""
    if pred["last_result"]:
        d = datetime.fromisoformat(pred["last_result"])
        upd = f" Risultati aggiornati al {d.day} {MONTHS[d.month - 1]} {d.year}."
    alert, rest = (pred["notes"][:1], pred["notes"][1:]) if pred.get("stale") else ([], pred["notes"])
    alert = "".join(f'<p class="al">{escape(x)}</p>' for x in alert)
    notes = "".join(f"<p>{escape(x)}</p>" for x in rest)
    if pred.get("record") and pred["record"]["n"]:
        r = pred["record"]
        notes += (f"<p><b>Bilancio reale.</b> Pronostici principali usciti finora: {r['won']} su {r['n']} "
                  f"({100 * r['won'] / r['n']:.0f}%).</p>")
    return (f'<div class="cb"><header><h1>{title}</h1><p>In giallo il pronostico principale: l\'esito più '
            f'significativo fra quelli sopra il 60%.{upd}</p>{alert}</header>'
            f'<div class="grid">{"".join(card(m, f"{pred['league']}-{i}") for i, m in enumerate(pred["matches"]))}</div>'
            f'<div class="note">{notes}<p><b>Quanto fidarsi.</b> {escape(trust(pred["league"]))} '
            f'Le quote Bet365 restano più precise del modello: sono stime statistiche, non certezze.</p>'
            f'<p>Dati: football-data.co.uk, football-datasets, football-data.org, openfootball.</p></div></div>')


def page(pred: dict) -> str:
    title = f"Pronostici {title_of(pred)}"
    return f"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><title>{escape(title)}</title>
<meta name="claude:search" content="Pronostici di calcio partita per partita: per ogni incontro 1, X, 2, doppia chance, GG/NG, Over e Under con la percentuale, risultati esatti e gol attesi. Schede bianche su un campo da calcio verde, pronostico principale evidenziato in giallo.">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700&family=Barlow:wght@400;600&display=swap">
<style>:root{{color-scheme:light dark}}:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
body{{margin:0;background:#0a5c36;overflow-x:clip}}{CSS}
@media(prefers-color-scheme:dark){{:root:not([data-theme=light]) .cb{DARK}:root:not([data-theme=light]) body{{background:#062a1a}}}}
:root[data-theme=dark] .cb{DARK}:root[data-theme=dark] body{{background:#062a1a}}
.cb{{min-height:100vh}}</style></head><body>{body(pred)}</body></html>"""
