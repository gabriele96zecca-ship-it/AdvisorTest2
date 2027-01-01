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
  // Accetta fino al 15% sopra la quota chiesta; se le partite sono poche e non ci arriva, allarga. Mai oltre il tetto.
  const componi = x => { for (const largo of [1.15, 1.35, 1.7]) { const r = componiEntro(x, largo); if (r) return r; } return null; };
  const componiEntro = ({ partite, quota, minimo = 3, massimo = 6, fisse = [], unaCombo = false, tetto = Infinity }, largo) => {
    const base = fisse.reduce((t, g) => t * g.o, 1), resta = quota / base, min = Math.max(minimo - fisse.length, 0), max = Math.max(massimo, minimo) - fisse.length;
    const chiudi = g => g.length ? { giocate: g, quota: g.reduce((t, x) => t * x.o, 1), prob: g.reduce((t, x) => t * x.p, 1) } : null;
    if (base > tetto * 1.000001) return null;
    if (resta <= 1.0001 && !min) return !unaCombo || fisse.some(g => g.k.includes('+')) ? chiudi(fisse) : null;
    // Quota in logaritmo, a gradini dell'1% contati dalla quota chiesta: chi ci arriva e chi no non finiscono mai nello stesso gradino.
    const P = 0.01, L = Math.log(resta) - 1e-9, alto = Math.min(Math.max(Math.log(resta * largo), P), Math.log(tetto / base) + 1e-9), usate = new Set(fisse.map(g => g.id));
    const eCombo = k => k.includes('+'), gia = !unaCombo || fisse.some(g => eCombo(g.k));
    let stati = new Map([[-1, { n: 0, l: 0, v: 0, c: gia, g: null }]]);
    const giro = partite.filter(m => !usate.has(m.id)); let mancano = giro.length;
    for (const m of giro) {
      mancano--;
      // un esito che paga meno ed e' anche meno probabile di un altro della stessa partita non serve
      const utili = m.esiti.filter(e => !m.esiti.some(f => f !== e && f.o >= e.o && f.p >= e.p && (f.o > e.o || f.p > e.p) && (!unaCombo || eCombo(f.k) || !eCombo(e.k))));
      const nuovi = new Map(); for (const [k, x] of stati) if (x.n + mancano >= min) nuovi.set(k, x);      // saltarla si puo' solo se poi ne restano abbastanza
      for (const x of stati.values()) if (x.n < max) for (const e of utili) {
        const l = x.l + Math.log(e.o); if (l > alto) continue;
        const c = x.c || eCombo(e.k), k = ((x.n + 1) * 8192 + Math.floor((l - L) / P) + 4096) * 2 + c, v = x.v + Math.log(e.p), gemello = nuovi.get(k);
        if (!gemello || v > gemello.v) nuovi.set(k, { n: x.n + 1, l, v, c, g: { m, e, prima: x.g } });
      }
      stati = nuovi;
    }
    let top = null; for (const x of stati.values()) if (x.c && x.n >= min && x.l >= L && (!top || x.v > top.v)) top = x;
    if (!top) return null;
    const g = []; for (let x = top.g; x; x = x.prima) g.unshift({ id: x.m.id, m: x.m, ...x.e });
    return chiudi([...fisse, ...g].sort((a, b) => a.m.t - b.m.t));
  };
  // Mai contro una favorita netta (oltre 10 punti sull'altra squadra), ne' per le quote ne' per il modello: con la prima in
  // casa contro l'ultima restano 1, 1X, 12, i gol e le combo con questi, non X2. Fra i risultati esatti il pareggio resta
  // finche' la favorita vince meno di una volta su due: fra squadre vicine 1-1 e' davvero il risultato piu' frequente.
  const controFavorita = (k, p) => {
    const gol = /^cs:(\d+)-(\d+)$/.exec(k), segno = gol ? (+gol[1] > +gol[2] ? '1' : gol[1] === gol[2] ? 'X' : '2') : /^(1X|X2|12|1|X|2)(\+|$)/.exec(k)?.[1], scarto = p[1] - p[2];
    if (!segno || !(Math.abs(scarto) > 0.10)) return false;
    if (gol && segno === 'X') return Math.max(p[1], p[2]) >= 0.5;
    return !segno.includes(scarto > 0 ? '1' : '2');
  };
  // Tipi di giocata. "Fissi" sono i segni 1, X e 2, mai la doppia chance; con 'una' e 'fissi' almeno una giocata e' una combo.
  const TIPI = { tutte: /^[^:]+$/, una: /^[^:]+$/, semplici: /^[^+:]+$/, combo: /\+/, fissi: /^[1X2](\+|$)/, fissisoli: /^[1X2]$/, fissicombo: /^[1X2]\+/, esatti: /^cs:/ };
  const mista = tipo => tipo === 'una' || tipo === 'fissi';
  // Le giocate piu' probabili in assoluto, una per partita, quando la quota la fa il numero di partite.
  const piuProbabili = ({ partite, minimo, fisse = [], unaCombo = false }) => {
    const eCombo = e => e.k.includes('+'), meglio = v => v.reduce((a, b) => b.p > a.p ? b : a), n = Math.max(minimo - fisse.length, 0);
    const g = partite.filter(p => !fisse.some(f => f.id === p.id)).map(m => ({ id: m.id, m, ...meglio(m.esiti) })).sort((a, b) => b.p - a.p); if (g.length < n) return null;
    let v = g.slice(0, n);
    if (unaCombo && ![...fisse, ...v].some(eCombo)) {                       // la combo entra dove si perde meno probabilita'
      let top = 0, con = null;
      for (const x of g) {
        const c = x.m.esiti.filter(eCombo); if (!c.length) continue;
        const e = meglio(c), resto = v.includes(x) ? v.filter(y => y !== x) : v.slice(0, -1), p = resto.reduce((t, y) => t * y.p, e.p); if (p > top) { top = p; con = [{ id: x.id, m: x.m, ...e }, ...resto]; }
      }
      if (!con) return null; v = con;
    }
    const giocate = [...fisse, ...v].sort((a, b) => a.m.t - b.m.t);
    return giocate.length ? { giocate, quota: giocate.reduce((t, x) => t * x.o, 1), prob: giocate.reduce((t, x) => t * x.p, 1) } : null;
  };
  // La schedina piu' probabile se non supera il tetto, altrimenti la migliore che ci sta: si cerca fra le partite che pagano meno.
  const entroTetto = (x, r) => {
    const { quota, minimo, tetto = Infinity } = x, segna = y => y && { ...y, sopra: y.quota > quota * 1.15 }; if (r.quota <= tetto) return segna(r);
    const minima = p => Math.min(...p.esiti.map(e => e.o)), partite = [...x.partite].sort((a, b) => minima(a) - minima(b)).slice(0, Math.max(2 * minimo, 12));
    return segna(componiEntro({ ...x, partite }, tetto / quota));
  };
  // Tutte le partite del campionato, una giocata ciascuna. Se gia' prendendo sempre l'esito piu' probabile si supera la quota
  // chiesta, quella e' la schedina piu' probabile che ci arriva; altrimenti si cerca la combinazione giusta.
  const componiTutte = x => {
    const altre = x.partite.filter(p => !(x.fisse || []).some(g => g.id === p.id)), n = altre.length + (x.fisse || []).length, r = piuProbabili({ ...x, minimo: n });
    if (!r) return null;
    return r.quota >= x.quota ? entroTetto({ ...x, massimo: n, minimo: n }, r) : componi({ ...x, partite: altre, minimo: n, massimo: n });
  };
  // Esiti che possono entrare: quotati, credibili e che il modello non vede molto peggio delle quote. Combo e risultati esatti
  // si contano sulle matrici dei risultati, una dalle quote e una dal modello.
  const esiti = (o, modello, stretto = true, tipo = 'semplici', gol = null) => {
    const va = TIPI[tipo] || TIPI.tutte, base = senzaMargine(o), p = {}; modello = { ...modello };
    for (const k of Object.keys(base)) if (va.test(k)) p[k] = base[k];
    const altri = gol ? Object.keys(o).filter(x => /[+:]/.test(x) && va.test(x)) : [], a = altri.length && matrice(...gol, base), b = altri.length && matrice(...gol);
    // Risultati esatti: il peso di ciascuno lo danno le loro stesse quote (chi paga meno e' il piu' probabile), riportate alla
    // probabilita' che quei risultati hanno insieme nella matrice. Con pochi risultati quotati vale la matrice.
    const cs = altri.filter(x => x.startsWith('cs:')), c = cs.length >= 8 && cs.reduce((t, x) => t + prob(a, x), 0) / cs.reduce((t, x) => t + 1 / o[x], 0);
    // sulle combo Eurobet trattiene circa il 16%: se una sembra costare meno del 10% e' piu' facile che sia ottimista la stima
    for (const x of altri) { const q = Math.min(c && x.startsWith('cs:') ? c / o[x] : prob(a, x), 0.9 / o[x]); if (q >= 0.05) { p[x] = q; modello[x] = prob(b, x); } }
    return Object.keys(p).filter(k => o[k] >= 1.05 && modello[k] !== undefined && Math.abs(modello[k] - p[k]) <= 0.25 && (!stretto || modello[k] >= 0.85 * p[k])
      && !controFavorita(k, base) && !controFavorita(k, modello))
      .map(k => ({ k, o: o[k], p: p[k], modello: modello[k] }));
  };

  // Giocate equilibrate: nessuna porta da sola quasi tutto il rischio e nessuna e' solo un riempitivo. Il massimo dipende
  // dalla quota media che serve a ogni partita (15 in sei partite: circa 1,57 l'una, massimo 2,50).
  // Un risultato esatto paga sempre tanto: li' conta solo la probabilita'.
  const equilibrio = (quota, n, tipo) => { if (tipo === 'esatti') return () => true; const max = Math.max(2.5, 1.5 * quota ** (1 / Math.max(n, 1))); return e => e.o >= 1.15 && e.o <= max; };

  // Le quote del bookmaker scelto, piu' quelle che gli mancano prese dall'altro. Ogni probabilita' viene dalle quote
  // dello stesso bookmaker che paga: mescolandole sembrerebbero convenienti giocate che non lo sono.
  const tutti = (p, stretto, tipo) => {
    const suoi = esiti(p.o, p.modello, stretto, tipo, p.gol);
    return suoi.concat(esiti(p.o2 || {}, p.modello, stretto, tipo, p.gol).filter(x => !(x.k in p.o)).map(x => ({ ...x, altrui: true })));
  };

  // ---------------------------------------------------------------- pagina
  const M = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* vietata */ } } };
  const euro = v => v.toLocaleString('it-IT', { minimumFractionDigits: Number.isInteger(v) ? 0 : 2, maximumFractionDigits: 2 }) + ' €', num = v => v.toFixed(2).replace('.', ','), totale = v => v >= 1e6 ? Math.round(v / 1e6) + ' mln' : v >= 1000 ? Math.round(v).toLocaleString('it-IT') : num(v),
    perc = v => v < 0.0001 ? 'meno dello 0,01%' : (100 * v).toFixed(v < 0.01 ? 2 : v < 0.1 ? 1 : 0).replace('.', ',') + '%', quando = t => new Date(t).toLocaleString('it-IT', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  const valore = t => { const v = parseFloat(String(t).trim().replace(',', '.')); return Number.isFinite(v) ? v : NaN; };
  let dati = null, fisse = [], viste = new Set(), mostrate = new Set(), tolte = new Set(), ultima = null, $ = null;

  const carica = async () => { if (!dati) { const r = await fetch('dati.json', { cache: 'no-cache' }); if (!r.ok) throw 0; dati = await r.json(); } return dati; };
  // Partite del campionato scelto con le quote del bookmaker, non ancora iniziate.
  const pronte = codice => {
    const out = [];
    for (const c of dati.campionati) {
      if (c.dati_fermi || (codice !== 'TUTTE' && c.codice !== codice)) continue;
      c.partite.forEach((p, i) => {
        const chi = { h: p.nomi_casa, a: p.nomi_ospite, t: Date.parse(p.inizio), k: p.orario_confermato }, suo = globalThis.Quote.per(chi), altro = globalThis.Quote.per(chi, true), e = suo || altro;
        if (e && e.t > Date.now() + 12e4) out.push({ id: `${c.codice}-${i}`, nome: `${p.casa} - ${p.ospite}`, t: e.t, dove: c.nome, o: suo?.o || {}, o2: altro?.o || {}, modello: p.mercati, gol: p.gol });
      });
    }
    return out;
  };
  const el = (tag, testo, classe) => { const x = document.createElement(tag); if (testo !== undefined) x.textContent = testo; if (classe) x.className = classe; return x; };
  const bottone = (testo, f, classe) => { const b = el('button', testo, classe); b.type = 'button'; b.addEventListener('click', f); return b; };
  const avviso = testo => { ultima = null; $('esito').replaceChildren(el('p', testo, 'vuoto')); };

  const firma = r => r.giocate.map(g => g.id + ':' + g.k).sort().join();
  // Oltre questa vincita i siti italiani non accettano la schedina (D.M. 1 agosto 2022 n. 145): non si propone.
  const MASSIMA = 50000;
  const troppa = (x, r, puntata) => {
    let k = r.giocate.length - 1; for (; k > fisse.length; k--) { const t = piuProbabili({ ...x, minimo: k }); if (t && t.quota <= x.tetto) break; }
    const bassa = Math.floor(MASSIMA / r.quota * 100) / 100, modi = [k > 0 && k >= fisse.length && `scegli "Almeno ${Math.min(k, 6)}" in Quante partite`, bassa >= 1 && `abbassa la puntata a ${euro(bassa)}`].filter(Boolean);
    avviso(`Con ${r.giocate.length} giocate di questo tipo e ${euro(puntata)} la vincita supera 50.000 €: i siti non accettano la schedina. ${modi.length ? `Per rientrare: ${modi.join(', oppure ')}.` : 'Togli qualche giocata inserita a mano.'}`);
  };
  // Tutto quello che si legge sulla schedina, una volta sola: lo usano la pagina e il PDF.
  const foglio = (r, puntata) => {
    const libro = globalThis.Quote.nome(), aiuto = globalThis.Quote.nome(true), pagata = puntata * r.quota, lette = new Date(globalThis.Quote.quando()), ora = { hour: '2-digit', minute: '2-digit' }, note = [];
    if (r.giocate.some(g => g.altrui)) note.push(`Le quote con scritto ${aiuto} non sono di ${libro}: lì possono essere un po' diverse, e quindi anche il totale.`);
    const consiglio = !r.sopra ? '' : r.giocate.length > 1 ? `Con ${r.giocate.length} giocate di questo tipo si parte da una quota più alta di quella che hai chiesto: per abbassarla scegli meno partite.` : 'Una giocata di questo tipo paga già più della quota che hai chiesto.'; if (consiglio) note.push(consiglio);
    if (r.fuori?.length) note.push(`Fuori dalla schedina: ${r.fuori.join(', ')}.`);
    return {
      creata: `${new Date().toLocaleDateString('it-IT', { day: 'numeric', month: 'long', year: 'numeric' })} alle ${new Date().toLocaleTimeString('it-IT', ora)}`, quota: totale(r.quota), puntata: euro(puntata), vincita: euro(Math.round(pagata * 100) / 100), note, consiglio, lette: lette.toLocaleString('it-IT', { day: 'numeric', month: 'short', ...ora }),
      righe: r.giocate.map(g => ({ quando: `${quando(g.m.t)}, ${g.m.dove}`, nome: g.m.nome, giocata: nome(g.k), quota: num(g.o), libro: g.altrui ? aiuto : libro,
        sotto: fisse.includes(g) ? `probabilità ${perc(g.p)}, aggiunta da te` : `probabilità ${perc(g.p)} dalle quote, ${perc(g.modello)} per il modello` })),
      voci: [['Probabilità', `${perc(r.prob)}, circa 1 volta su ${Math.round(1 / r.prob).toLocaleString('it-IT')}`], ['In media tornano', `${euro(Math.round(pagata * r.prob * 100) / 100)} ogni ${euro(puntata)} giocati`],
        ['Quote ' + libro, `delle ${lette.toLocaleTimeString('it-IT', ora)}: controllale prima di giocare`]],
    };
  };
  const SALVATA = { browser: 'PDF scaricato: lo trovi nei Download.', vecchia: 'Questa versione dell\'app non può salvare file. Installa Giornata 1.4 sopra quella che hai: la chiave resta.', app: '' };
  const disegna = (r, puntata) => {
    const f = foglio(r, puntata), box = el('article'), testa = el('div', undefined, 'pick'), lista = el('ol', undefined, 'giocate'), vincita = el('div', f.vincita, 'big');
    vincita.append(el('small', `con ${f.puntata}`)); testa.append(el('div', 'Quota ' + f.quota, 'big'), vincita);
    r.giocate.forEach((g, i) => {
      const riga = f.righe[i], li = el('li'), a = el('div'); a.append(el('small', riga.quando, 't'), el('b', riga.nome), el('small', riga.sotto, 't'));
      const b = bottone('Togli', () => { if (fisse.includes(g)) { fisse = fisse.filter(x => x !== g); elencoFisse(); } else tolte.add(g.id); crea(); }); b.setAttribute('aria-label', 'Togli ' + riga.nome);
      const c = el('div', undefined, 'scelta'); c.append(el('strong', riga.giocata), el('span', riga.quota)); if (g.altrui) c.append(el('small', riga.libro, 't')); c.append(b); li.append(a, c); lista.append(li);
    });
    const dl = el('dl'); for (const [k, v] of f.voci) dl.append(el('dt', k), el('dd', v));
    box.append(testa, lista, dl, ...f.note.map(t => el('p', t, 't')));
    if (r.stessa) box.append(el('p', 'Con queste scelte non c\'è un\'altra schedina valida: è la stessa di prima.', 't'));
    const azioni = el('div', undefined, 'azioni'), salvata = el('p', '', 't'); salvata.setAttribute('role', 'status');
    // il PDF riporta la schedina che si vede, con l'ora in cui e' stata creata, anche se intanto le quote sono cambiate
    azioni.append(bottone('Salva schedina (PDF)', () => { let esito; try { esito = SALVATA[globalThis.SchedinaPdf.salva({ ...f, note: f.note.filter(t => t !== f.consiglio), voci: [f.voci[0], f.voci[1], [f.voci[2][0], `lette il ${f.lette}`]] })]; } catch { esito = 'Non riesco a creare il PDF.'; } salvata.textContent = esito; }, 'salva'),
      bottone('Un\'altra schedina', () => { r.giocate.forEach(g => { if (!fisse.includes(g)) { viste.add(g.id); viste.add(g.id + ':' + g.k); } }); crea(true); })); box.append(azioni, salvata);
    $('esito').replaceChildren(box); ultima = r; mostrate.add(firma(r));
  };
  // Schedina con tutto il campionato: si gioca ogni partita che ha una quota e non e' ancora iniziata, in qualunque giorno.
  const intero = (tutte, { quota, puntata, codice, tipo, altra }) => {
    const buone = tutte.filter(p => !tolte.has(p.id)), va = equilibrio(quota, buone.length, tipo);
    const scelte = () => buone.map(p => {
      // dal gruppo migliore a quello che c'e': nessuna partita resta fuori finche' ha almeno una quota
      const s = tutti(p, true, tipo), l = tutti(p, false, tipo), pari = [s.filter(va), l.filter(va)], gruppi = (pari.some(x => x.length) ? pari : [s, l]).filter(x => x.length);
      const nuovi = gruppi.map(v => v.filter(e => !viste.has(p.id + ':' + e.k))).find(x => x.length); return { ...p, esiti: nuovi || gruppi[0] || [], ripete: !nuovi };
    }).filter(p => p.esiti.length);
    let partite = scelte(); if (viste.size && partite.every(p => p.ripete)) { viste.clear(); partite = scelte(); }
    const dentro = new Set([...partite, ...fisse].map(p => p.id)); if (dentro.size < 2) return avviso('In questo campionato non ci sono abbastanza partite con le quote: scegline un altro.');
    const x = { partite, quota, fisse, unaCombo: mista(tipo), tetto: MASSIMA / puntata }; let r = componiTutte(x);
    if (!r && viste.size) { viste.clear(); r = componiTutte({ ...x, partite: partite = scelte() }); }
    const minima = !r && piuProbabili({ ...x, partite, minimo: dentro.size }); if (minima && minima.quota > x.tetto) return troppa({ ...x, partite }, minima, puntata);
    if (!r) return avviso(`Con tutte le ${dentro.size} partite non si arriva a quota ${num(quota)} senza giocate troppo azzardate: abbassala un po'.`);
    const c = dati.campionati.find(y => y.codice === codice), fuori = c.partite.map((p, i) => ({ p, id: `${codice}-${i}` })).filter(y => !dentro.has(y.id) && !tolte.has(y.id))
      .map(({ p, id }) => `${p.casa} - ${p.ospite} (${p.orario_confermato && Date.parse(p.inizio) < Date.now() + 12e4 ? 'già iniziata' : tutte.some(t => t.id === id) ? (tipo === 'esatti' ? 'senza risultati esatti' : /combo/.test(tipo) ? 'senza combo' : 'nessuna giocata adatta') : 'senza quota o già iniziata'})`);
    disegna({ ...r, fuori, stessa: altra && ultima && firma(r) === firma(ultima) }, puntata);
  };
  const crea = async altra => {
    const quota = valore($('quotatot').value), puntata = valore($('puntata').value), ogni = $('numero').value === 'tutte', minimo = ogni ? 2 : +$('numero').value, codice = $('dove').value, tipo = $('tipo').value;
    if (!(quota >= 1.5 && quota <= 1000)) return avviso('Scrivi una quota totale fra 1,5 e 1000.');
    if (!(puntata > 0)) return avviso('Scrivi quanto vuoi giocare.');
    M.set('schedina', JSON.stringify({ quota, puntata, minimo: $('numero').value, codice, tipo }));
    try { await carica(); } catch { return avviso('Non riesco a leggere le partite. Controlla la connessione e riprova.'); }
    if (!globalThis.Quote.quando()) return stato();
    const tutte = pronte(codice), libro = globalThis.Quote.nome(), resta = quota / fisse.reduce((t, g) => t * g.o, 1), va = equilibrio(resta, minimo - fisse.length, tipo);
    const tetto = MASSIMA / puntata, aMano = fisse.reduce((t, g) => t * g.o, 1);
    if (quota > tetto) return avviso(`Con ${euro(puntata)} a quota ${num(quota)} vinceresti ${euro(Math.round(puntata * quota))}: oltre 50.000 € i siti non accettano la schedina. Abbassa la puntata o la quota.`);
    if (ogni && codice === 'TUTTE') return avviso('"Tutte" vale per un campionato alla volta: sceglilo in "Partite di".');
    if (!ogni && fisse.length && aMano > quota * 1.15) return avviso(`Le giocate inserite a mano superano già la quota ${num(quota)}: alza la quota totale o togline una.`);
    const serve = tipo === 'esatti' ? TIPI.esatti : tipo.startsWith('fissi') ? TIPI.fissicombo : TIPI.combo;
    if (!['tutte', 'semplici', 'fissisoli'].includes(tipo) && !tutte.some(p => Object.keys({ ...p.o, ...p.o2 }).some(k => serve.test(k)))) return avviso(`Per queste partite non ci sono ancora quote per ${tipo === 'esatti' ? 'i risultati esatti' : 'le combo'}: prova con più campionati.`);
    if (ogni) return intero(tutte, { quota, puntata, codice, tipo, altra });
    let alta = null; const pronti = {}, lista = stretto => pronti[stretto] ||= tutte.filter(p => !tolte.has(p.id)).map(p => ({ ...p, esiti: tutti(p, stretto, tipo) }));
    const cerca = ([stretto, pari, sopra], si = () => true) => {
      const x = { quota, minimo, fisse, unaCombo: mista(tipo), tetto, partite: lista(stretto).map(p => ({ ...p, esiti: p.esiti.filter(e => (!pari || va(e)) && si(p.id, e.k)) })).filter(p => p.esiti.length) };
      if (!sopra) return componi(x);
      const r = piuProbabili(x); if (!r || r.quota < quota) return null;
      if (r.quota > tetto) alta ||= [x, r]; return entroTetto(x, r);
    };
    // Dalla regola piu' severa alla piu' larga: con poche partite meglio sbilanciata che niente. Le ultime due servono quando
    // si parte gia' sopra la quota chiesta (risultati esatti, tanti segni fissi): valgono le giocate piu' probabili.
    let r = null; const livello = [[true, true], [false, true], [true, false], [false, false], [true, false, true], [false, false, true]].find(l => r = cerca(l));
    if (r && viste.size) {
      // un'altra schedina: altre partite, poi altre giocate, poi la migliore che cambia almeno una giocata dell'ultima
      const prima = r, ultime = (ultima?.giocate || []).filter(g => !fisse.includes(g));
      r = cerca(livello, id => !viste.has(id)) || cerca(livello, (id, k) => !viste.has(id + ':' + k))
        || ultime.map(g => cerca(livello, (id, k) => id !== g.id || k !== g.k)).filter(x => x && !mostrate.has(firma(x))).sort((a, b) => b.prob - a.prob)[0];
      if (!r) { viste.clear(); mostrate.clear(); r = { ...prima, stessa: altra && ultima && firma(prima) === firma(ultima) }; }
    }
    if (r) return disegna(r, puntata);
    if (alta) return troppa(...alta, puntata);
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
    const m = matrice(...p.gol, senzaMargine(p.o[1] ? p.o : p.o2)), voci = (t, k) => { const g = document.createElement('optgroup'); g.label = t; k.forEach(([x, q]) => g.append(new Option(`${nome(x)} (${perc(q)}` + (p.o[x] ? `, paga ${num(p.o[x])})` : p.o2[x] ? `, su ${globalThis.Quote.nome(true)} ${num(p.o2[x])})` : `, quota giusta ${num(1 / q)})`), x))); return g; };
    const esatti = m.filter(c => c.h < 6 && c.a < 6).sort((a, b) => b.p - a.p).slice(0, 12).map(c => [`cs:${c.h}-${c.a}`, c.p]);
    $('mgiocata').replaceChildren(voci('Combo', COMBO.map(k => [k, prob(m, k)]).filter(x => x[1] > 0.01)), voci('Risultato esatto', esatti));
    if ([...$('mgiocata').options].some(o => o.value === prima)) $('mgiocata').value = prima;
    proponi();
  };
  const proponi = () => { const p = scelta(), k = $('mgiocata').value, o = p?.o[k] || p?.o2[k]; $('mquota').value = o ? num(o) : ''; };      // quota gia' nota: la scrive da sola
  const aggiungi = () => {
    const p = scelta(), k = $('mgiocata').value, o = valore($('mquota').value), dice = t => { $('mstato').textContent = t; };
    if (!p || !k) return dice('Scegli una partita e una giocata.');
    if (!(o > 1 && o <= 1000)) return dice(`Scrivi la quota che vedi su ${globalThis.Quote.nome()}, per esempio 2,40.`);
    const q = prob(matrice(...p.gol, senzaMargine(p.o[1] ? p.o : p.o2)), k); fisse = [...fisse.filter(g => g.id !== p.id), { id: p.id, m: p, k, o, p: q, altrui: !p.o[k] && num(o) === num(p.o2[k] || 0) }];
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
    fisse = []; viste.clear(); mostrate.clear(); tolte.clear(); ultima = null;
    $('modulo').addEventListener('submit', e => { e.preventDefault(); viste.clear(); mostrate.clear(); tolte.clear(); crea().then(() => $?.('esito').scrollIntoView({ block: 'start', behavior: 'smooth' })); });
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
  return { avvia, aggiornata: stato, combo, componi, componiTutte, piuProbabili, entroTetto, esiti, tutti, equilibrio, senzaMargine, matrice, prob, nome };
})();
globalThis.Schedina = Schedina;
if (typeof module !== 'undefined') module.exports = Schedina;
