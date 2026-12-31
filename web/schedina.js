// Schedina: sceglie, fra le partite in pagina, la combinazione piu' probabile che arriva alla quota chiesta.
// La probabilita' viene dalle quote del bookmaker tolto il suo margine, che sul passato si e' dimostrata piu'
// precisa del modello; il modello decide quali esiti possono entrare. Non gioca nulla: propone e basta.
'use strict';
const Schedina = (() => {
  const GRUPPI = [['1', 'X', '2'], ['GG', 'NG'], ['O1.5', 'U1.5'], ['O2.5', 'U2.5'], ['O3.5', 'U3.5']], DC = { '1X': ['1', 'X'], X2: ['X', '2'], 12: ['1', '2'] };
  const nome = k => k.startsWith('cs:') ? 'Risultato ' + k.slice(3) : k.split('+').map(x => /^[OU]\d/.test(x) ? { O: 'Over ', U: 'Under ' }[x[0]] + x.slice(1) : x).join(' + ');

  // ---------------------------------------------------------------- probabilita'
  // Margine tolto in proporzione. Un gruppo incompleto o con somme impossibili (quota vecchia o sbagliata) si ignora.
  const senzaMargine = o => {
    const p = {};
    for (const g of GRUPPI) {
      if (!g.every(k => o[k] > 1)) continue;
      const s = g.reduce((t, k) => t + 1 / o[k], 0); if (s < 0.98 || s > 1.25) continue;
      for (const k of g) p[k] = 1 / o[k] / s;
    }
    if (p[1]) for (const [k, [a, b]] of Object.entries(DC)) p[k] = p[a] + p[b];
    return p;
  };
  const N = 13, vale = (k, h, a) => k.startsWith('cs:') ? k === `cs:${h}-${a}` : k.split('+').every(x => x === 'GG' ? h && a : x === 'NG' ? !h || !a
    : x[0] === 'O' ? h + a > +x.slice(1) : x[0] === 'U' ? h + a < +x.slice(1) : (h > a && x.includes('1')) || (h === a && x.includes('X')) || (h < a && x.includes('2')));
  // Matrice dei risultati del modello (Poisson con correzione Dixon-Coles), adattata alle quote quando ci sono.
  const matrice = (lh, la, rho, mercato = {}) => {
    const f = [1]; for (let i = 1; i < N; i++) f[i] = f[i - 1] * i;
    const m = []; let s = 0;
    for (let h = 0; h < N; h++) for (let a = 0; a < N; a++) {
      let p = Math.exp(-lh - la) * lh ** h * la ** a / f[h] / f[a];
      if (h < 2 && a < 2) p *= h ? (a ? 1 - rho : 1 + la * rho) : (a ? 1 + lh * rho : 1 - lh * la * rho);
      m.push({ h, a, p: Math.max(p, 0) }); s += Math.max(p, 0);
    }
    for (const c of m) c.p /= s;
    const vincoli = GRUPPI.filter(g => g.every(k => mercato[k])).map(g => g.map(k => [mercato[k], m.filter(c => vale(k, c.h, c.a))]));
    for (let i = 0; vincoli.length && i < 15; i++) for (const g of vincoli) for (const [t, celle] of g) {
      const x = celle.reduce((v, c) => v + c.p, 0); if (x > 0) for (const c of celle) c.p *= t / x;
    }
    return m;
  };
  const prob = (m, k) => m.reduce((s, c) => s + (vale(k, c.h, c.a) ? c.p : 0), 0) / m.reduce((s, c) => s + c.p, 0);

  // ---------------------------------------------------------------- scelta delle giocate
  // Un solo esito per partita. Programmazione dinamica su numero di giocate e quota totale (passi dell'1%).
  // Accetta fino al 15% sopra la quota chiesta; se le partite sono poche e non ci arriva, allarga.
  const componi = x => { for (const largo of [1.15, 1.35, 1.7]) { const r = componiEntro(x, largo); if (r) return r; } return null; };
  const componiEntro = ({ partite, quota, minimo = 3, massimo = 6, fisse = [] }, largo) => {
    const base = fisse.reduce((t, g) => t * g.o, 1), resta = quota / base, min = Math.max(minimo - fisse.length, 0), max = Math.max(massimo, minimo) - fisse.length;
    const chiudi = g => g.length ? { giocate: g, quota: g.reduce((t, x) => t * x.o, 1), prob: g.reduce((t, x) => t * x.p, 1) } : null;
    if (resta <= 1.0001 && !min) return chiudi(fisse);
    const P = 0.01, basso = Math.max(Math.ceil(Math.log(resta) / P), 0), alto = Math.max(Math.floor(Math.log(resta * largo) / P), 1), usate = new Set(fisse.map(g => g.id));
    let stati = new Map([['0|0', { n: 0, s: 0, v: 0, g: null }]]);
    for (const m of partite) {
      if (usate.has(m.id)) continue;
      const nuovi = new Map(stati);
      for (const x of stati.values()) if (x.n < max) for (const e of m.esiti) {
        const s = x.s + Math.floor(Math.log(e.o) / P); if (s > alto) continue;
        const k = x.n + 1 + '|' + s, v = x.v + Math.log(e.p), c = nuovi.get(k);
        if (!c || v > c.v) nuovi.set(k, { n: x.n + 1, s, v, g: { m, e, prima: x.g } });
      }
      stati = nuovi;
    }
    let top = null; for (const x of stati.values()) if (x.n >= min && x.s >= basso && (!top || x.v > top.v)) top = x;
    if (!top) return null;
    const g = []; for (let x = top.g; x; x = x.prima) g.unshift({ id: x.m.id, m: x.m, ...x.e });
    return chiudi([...fisse, ...g].sort((a, b) => a.m.t - b.m.t));
  };
  // tipo: 'tutte', 'semplici' o 'combo'. Le combo si contano sulle matrici dei risultati, una dalle quote e una dal modello.
  // Esiti che possono entrare: quotati, credibili e che per il modello valgono almeno quanto dicono le quote.
  const esiti = (o, modello, stretto = true, tipo = 'semplici', gol = null) => {
    const p = tipo === 'combo' ? {} : senzaMargine(o); modello = { ...modello };
    if (tipo !== 'semplici' && gol) {
      const k = Object.keys(o).filter(x => x.includes('+')), a = k.length && matrice(...gol, senzaMargine(o)), b = k.length && matrice(...gol);
      for (const x of k) { const q = prob(a, x); if (q >= 0.05) { p[x] = q; modello[x] = prob(b, x); } }
    }
    return Object.keys(p).filter(k => o[k] >= 1.05 && modello[k] !== undefined && Math.abs(modello[k] - p[k]) <= 0.25 && (!stretto || modello[k] >= p[k]))
      .map(k => ({ k, o: o[k], p: p[k], modello: modello[k] }));
  };

  // ---------------------------------------------------------------- pagina
  const M = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* vietata */ } } };
  const euro = v => v.toLocaleString('it-IT', { minimumFractionDigits: Number.isInteger(v) ? 0 : 2, maximumFractionDigits: 2 }) + ' €', num = v => v.toFixed(2).replace('.', ','),
    perc = v => (100 * v).toFixed(v < 0.1 ? 1 : 0).replace('.', ',') + '%', quando = t => new Date(t).toLocaleString('it-IT', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  const valore = t => { const v = parseFloat(String(t).trim().replace(',', '.')); return Number.isFinite(v) ? v : NaN; };
  let dati = null, fisse = [], viste = new Set(), tolte = new Set(), ultima = null, $ = null;

  const carica = async () => { if (!dati) { const r = await fetch('dati.json', { cache: 'no-cache' }); if (!r.ok) throw 0; dati = await r.json(); } return dati; };
  // Partite del campionato scelto con le quote del bookmaker, non ancora iniziate.
  const pronte = (codice, altro = false) => {
    const out = [];
    for (const c of dati.campionati) {
      if (c.dati_fermi || (codice !== 'TUTTE' && c.codice !== codice)) continue;
      c.partite.forEach((p, i) => {
        const chi = { h: p.nomi_casa, a: p.nomi_ospite, t: Date.parse(p.inizio), k: p.orario_confermato }, e = globalThis.Quote.per(chi, altro);
        if (e && e.t > Date.now() + 12e4) out.push({ id: `${c.codice}-${i}`, nome: `${p.casa} - ${p.ospite}`, t: e.t, dove: c.nome, o: e.o, o2: altro ? {} : globalThis.Quote.per(chi, true)?.o || {}, modello: p.mercati, gol: p.gol });
      });
    }
    return out;
  };
  const el = (tag, testo, classe) => { const x = document.createElement(tag); if (testo !== undefined) x.textContent = testo; if (classe) x.className = classe; return x; };
  const bottone = (testo, f, classe) => { const b = el('button', testo, classe); b.type = 'button'; b.addEventListener('click', f); return b; };
  const avviso = testo => { ultima = null; $('esito').replaceChildren(el('p', testo, 'vuoto')); };

  const disegna = (r, puntata, larga, altro) => {
    const box = el('article'), libro = globalThis.Quote.nome(altro), testa = el('div', undefined, 'pick'), lista = el('ol', undefined, 'giocate');
    const vincita = el('div', euro(Math.round(puntata * r.quota * 100) / 100), 'big'); vincita.append(el('small', `con ${euro(puntata)}`)); testa.append(el('div', 'Quota ' + num(r.quota), 'big'), vincita);
    for (const g of r.giocate) {
      const li = el('li'), a = el('div'), mano = fisse.includes(g);
      a.append(el('small', `${quando(g.m.t)}, ${g.m.dove}`, 't'), el('b', g.m.nome), el('small', mano ? `probabilità ${perc(g.p)}, aggiunta da te` : `probabilità ${perc(g.p)} dalle quote, ${perc(g.modello)} per il modello`, 't'));
      const b = bottone('Togli', () => { if (mano) { fisse = fisse.filter(x => x !== g); elencoFisse(); } else tolte.add(g.id); crea(); }); b.setAttribute('aria-label', 'Togli ' + g.m.nome);
      const c = el('div', undefined, 'scelta'); c.append(el('strong', nome(g.k)), el('span', num(g.o)), b); li.append(a, c); lista.append(li);
    }
    const dl = el('dl'), voce = (k, v) => dl.append(el('dt', k), el('dd', v)), su = Math.round(1 / r.prob);
    voce('Probabilità', `${perc(r.prob)}, circa 1 volta su ${su.toLocaleString('it-IT')}`);
    voce('In media tornano', `${euro(Math.round(puntata * r.quota * r.prob * 100) / 100)} ogni ${euro(puntata)} giocati`);
    voce('Quote ' + libro, `delle ${new Date(globalThis.Quote.quando(altro)).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' })}: controllale prima di giocare`);
    box.append(testa, lista, dl);
    if (altro) box.append(el('p', `${globalThis.Quote.nome()} non ha combo: questa schedina è tutta con quote ${libro}, quindi va giocata lì.`)); if (larga) box.append(el('p', 'Le partite su cui il modello è d\'accordo con le quote non bastavano: qui ci sono anche esiti che per lui valgono meno.', 't'));
    const azioni = el('div', undefined, 'azioni');
    azioni.append(bottone('Un\'altra schedina', () => { r.giocate.forEach(g => { if (!fisse.includes(g)) viste.add(g.id); }); crea(true); })); box.append(azioni);
    $('esito').replaceChildren(box); ultima = r;
  };
  const crea = async altra => {
    const quota = valore($('quotatot').value), puntata = valore($('puntata').value), minimo = +$('numero').value, codice = $('dove').value, tipo = $('tipo').value;
    if (!(quota >= 1.5 && quota <= 1000)) return avviso('Scrivi una quota totale fra 1,5 e 1000.');
    if (!(puntata > 0)) return avviso('Scrivi quanto vuoi giocare.');
    M.set('schedina', JSON.stringify({ quota, puntata, minimo, codice, tipo }));
    try { await carica(); } catch { return avviso('Non riesco a leggere le partite. Controlla la connessione e riprova.'); }
    if (!globalThis.Quote.quando()) return stato();
    const haCombo = v => v.some(p => Object.keys(p.o).some(k => k.includes('+')));
    let tutte = pronte(codice), altro = false;
    if (tipo === 'combo' && !haCombo(tutte)) {                              // mai due bookmaker nella stessa schedina: si passa tutta all'altro
      const v = pronte(codice, true); if (haCombo(v)) { if (fisse.length) return avviso(`${globalThis.Quote.nome()} non ha combo e hai aggiunto una giocata a mano: toglila, oppure scegli "Semplici e combo".`); tutte = v; altro = true; }
    }
    const libro = globalThis.Quote.nome(altro), prova = (stretto, saltaViste) => componi({ quota, minimo, fisse,
      partite: tutte.filter(p => !tolte.has(p.id) && !(saltaViste && viste.has(p.id))).map(p => ({ ...p, esiti: esiti(p.o, p.modello, stretto, tipo, p.gol) })).filter(p => p.esiti.length) });
    if (fisse.length && fisse.reduce((t, g) => t * g.o, 1) > quota * 1.15) return avviso(`Le giocate inserite a mano superano già la quota ${num(quota)}: alza la quota totale o togline una.`);
    if (tipo === 'combo' && !haCombo(tutte)) return avviso('Per queste partite non ci sono ancora quote per le combo: prova con più campionati.');
    let r = prova(true, true); if (r) return disegna(r, puntata, false, altro);
    if (viste.size) { viste.clear(); r = prova(true, false); if (r) return disegna(r, puntata, false, altro); }
    r = prova(false, false); if (r) return disegna(r, puntata, true, altro);
    const n = tutte.filter(p => !tolte.has(p.id)).length;
    avviso(n + fisse.length < minimo ? `Con le quote ${libro} ci sono solo ${n} partite in questo campionato: scegli più campionati o meno partite.`
      : 'Nessuna combinazione arriva a questa quota: prova con più campionati o con una quota diversa.');
  };

  // ---------------------------------------------------------------- combo e risultati esatti inseriti a mano
  const COMBO = ['1', '2'].flatMap(s => ['O1.5', 'O2.5', 'U3.5', 'GG', 'NG'].map(g => `${s}+${g}`)).concat(['X+GG', 'X+U2.5'], ['1X', 'X2', '12'].flatMap(s => ['O1.5', 'O2.5', 'U3.5', 'GG'].map(g => `${s}+${g}`)), 'GG+O2.5');
  const scelta = () => pronte($('dove').value).find(p => p.id === $('mpartita').value);
  const elencoFisse = () => $('fisse').replaceChildren(...fisse.map(g => {
    const li = el('li', `${g.m.nome}: ${nome(g.k)} a ${num(g.o)} `); li.append(bottone('Togli', () => { fisse = fisse.filter(x => x !== g); elencoFisse(); })); return li; }));
  const riempi = async () => {
    try { await carica(); } catch { return; }
    if (!globalThis.Quote.quando()) return;
    const prima = $('mpartita').value, p = pronte($('dove').value);
    $('mpartita').replaceChildren(...p.map(x => new Option(`${x.nome}`, x.id))); if (p.some(x => x.id === prima)) $('mpartita').value = prima;
    giocate();
  };
  const giocate = () => {
    const p = scelta(), prima = $('mgiocata').value; if (!p) return $('mgiocata').replaceChildren();
    const m = matrice(...p.gol, senzaMargine(p.o)), voci = (t, k) => { const g = document.createElement('optgroup'); g.label = t; k.forEach(([x, q]) => g.append(new Option(`${nome(x)} (${perc(q)}` + (p.o[x] ? `, paga ${num(p.o[x])})` : p.o2[x] ? `, su ${globalThis.Quote.nome(true)} ${num(p.o2[x])})` : `, quota giusta ${num(1 / q)})`), x))); return g; };
    const esatti = m.filter(c => c.h < 6 && c.a < 6).sort((a, b) => b.p - a.p).slice(0, 12).map(c => [`cs:${c.h}-${c.a}`, c.p]);
    $('mgiocata').replaceChildren(voci('Combo', COMBO.map(k => [k, prob(m, k)]).filter(x => x[1] > 0.01)), voci('Risultato esatto', esatti));
    if ([...$('mgiocata').options].some(o => o.value === prima)) $('mgiocata').value = prima;
    proponi();
  };
  const proponi = () => { const o = scelta()?.o[$('mgiocata').value]; $('mquota').value = o ? num(o) : ''; };      // quota gia' nota: la scrive da sola
  const aggiungi = () => {
    const p = scelta(), k = $('mgiocata').value, o = valore($('mquota').value), dice = t => { $('mstato').textContent = t; };
    if (!p || !k) return dice('Scegli una partita e una giocata.');
    if (!(o > 1 && o <= 1000)) return dice(`Scrivi la quota che vedi su ${globalThis.Quote.nome()}, per esempio 2,40.`);
    const q = prob(matrice(...p.gol, senzaMargine(p.o)), k); fisse = [...fisse.filter(g => g.id !== p.id), { id: p.id, m: p, k, o, p: q }];
    elencoFisse();
    dice(o * q >= 1 ? 'Aggiunta. La quota è sopra quella giusta: ricontrolla di averla scritta bene.' : `Aggiunta. Quota giusta ${num(1 / q)}: ${globalThis.Quote.nome()} paga ${perc(1 - o * q)} in meno.`);
  };

  const stato = () => {
    if (!$) return;
    const Q = globalThis.Quote, ok = Q.haChiave() && Q.quando(); $('modulo').hidden = !ok; $('servono').hidden = !!ok;
    if (!ok) $('perche').textContent = Q.haChiave() ? 'Sto aspettando le quote: ci vuole qualche secondo.' : 'Per creare la schedina servono le quote del bookmaker, quindi la tua chiave personale.';
    else riempi();
  };
  const avvia = box => {
    if (!box.querySelector('#schedina')) { $ = null; return; }
    $ = id => box.querySelector('#s-' + id); let v = {}; try { v = JSON.parse(M.get('schedina')) || {}; } catch { /* prima volta */ }
    const c = [v.codice, M.get('campionato'), 'I1', 'TUTTE'].find(x => [...$('dove').options].some(o => o.value === x)); if (c) $('dove').value = c;
    if (v.quota) $('quotatot').value = String(v.quota).replace('.', ','); if (v.puntata) $('puntata').value = String(v.puntata).replace('.', ','); if (v.minimo) $('numero').value = v.minimo; if (v.tipo) $('tipo').value = v.tipo;
    fisse = []; viste.clear(); tolte.clear(); ultima = null;
    $('modulo').addEventListener('submit', e => { e.preventDefault(); viste.clear(); tolte.clear(); crea().then(() => $?.('esito').scrollIntoView({ block: 'start', behavior: 'smooth' })); });
    box.querySelectorAll('[data-quota]').forEach(b => b.addEventListener('click', () => { $('quotatot').value = b.dataset.quota; }));
    $('dove').addEventListener('change', () => { fisse = []; elencoFisse(); riempi(); }); $('mpartita').addEventListener('change', giocate); $('mgiocata').addEventListener('change', proponi);
    $('aggiungi').addEventListener('click', aggiungi); $('apriquote').addEventListener('click', () => document.getElementById('quote').click()); stato();
  };
  // Nelle schede: probabilita' di combo e risultati esatti ricalcolate con le quote, quando ci sono.
  const combo = (scheda, e, altro, nomeAltro) => {
    const righe = scheda.querySelectorAll('tr[data-c]'); if (!righe.length || !scheda.dataset.l) return;
    const m = matrice(...scheda.dataset.l.split(' ').map(Number), e || altro ? senzaMargine((e || altro).o) : {});
    for (const r of righe) {
      const p = prob(m, r.dataset.c), t = r.querySelectorAll('td'), o = e?.o[r.dataset.c]; t[0].textContent = Math.round(100 * p) + '%'; t[1].textContent = p > 0.0005 ? num(1 / p) : '-';
      if (o) t[1].append(' ', el('small', `paga ${num(o)}`, 'q')); else if (altro?.o[r.dataset.c]) t[1].append(' ', el('small', `${nomeAltro} ${num(altro.o[r.dataset.c])}`, 'q'));
    }
  };
  return { avvia, aggiornata: stato, combo, componi, esiti, senzaMargine, matrice, prob, nome };
})();
globalThis.Schedina = Schedina;
if (typeof module !== 'undefined') module.exports = Schedina;
