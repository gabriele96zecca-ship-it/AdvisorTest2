// node test/schedina.test.js  (lo esegue anche unittest, se Node e' installato)
const S = require('../web/schedina.js'), assert = require('assert');
const vicino = (a, b, e = 1e-6) => assert(Math.abs(a - b) < e, `${a} invece di ${b}`);
// margine
const o = { 1: 2, X: 3.4, 2: 3.8, '1X': 1.25, X2: 1.8, 12: 1.3, GG: 1.8, NG: 1.9, 'O2.5': 1.9 };
const p = S.senzaMargine(o); vicino(p[1] + p.X + p[2], 1); vicino(p['1X'], p[1] + p.X); vicino(p.GG + p.NG, 1);
assert.strictEqual(p['O2.5'], undefined);                                     // manca l'Under: gruppo incompleto
assert.deepStrictEqual(S.senzaMargine({ GG: 1.2, NG: 1.2 }), {});             // somma impossibile: quota sbagliata
// matrice: senza quote e' quella del modello, con le quote le rispetta
const m = S.matrice(1.6, 1.1, -0.08); vicino(m.reduce((s, c) => s + c.p, 0), 1); vicino(S.prob(m, '1+O2.5'), 0.29602, 1e-5); vicino(S.prob(m, 'cs:1-1'), 0.12774, 1e-5);
vicino(S.prob(m, '1+GG') + S.prob(m, '1+NG'), S.prob(m, '1'));
const q = S.matrice(1.6, 1.1, -0.08, p); for (const k of ['1', 'X', '2', 'GG']) vicino(S.prob(q, k), p[k], 1e-3);
// esiti: solo dove il modello e' d'accordo, mai con uno scarto da partita sbagliata
const mod = { 1: 0.6, X: 0.2, 2: 0.2, GG: 0.9, NG: 0.1, '1X': 0.8, X2: 0.4, 12: 0.8 };
assert.deepStrictEqual(S.esiti(o, mod).map(e => e.k).sort(), ['1', '12', '1X']);
assert(!S.esiti(o, mod, false).some(e => e.k === 'X')); assert(!S.esiti(o, mod, false).some(e => e.k === 'GG'));
const cb = { 1: 2.1, X: 3.3, 2: 3.5, 'O2.5': 1.9, 'U2.5': 1.85, '1+O2.5': 3.6 }, soloCombo = S.esiti(cb, { 1: 0.5 }, false, 'combo', [1.6, 1.1, -0.08]);
assert.deepStrictEqual(soloCombo.map(e => e.k), ['1+O2.5']); vicino(soloCombo[0].modello, 0.29602, 1e-5); assert(soloCombo[0].p > 0.2 && soloCombo[0].p < 0.32);
assert(!S.esiti(cb, { 1: 0.5 }, false, 'semplici', [1.6, 1.1, -0.08]).some(e => e.k.includes('+')));
// Middlesbrough (prima) - Preston (ultima), 1 gennaio 2027: niente X2, 2 o X, nemmeno dentro le combo
const boro = { 1: 1.42, X: 4.6, 2: 7, '1X': 1.1, X2: 2.7, 12: 1.17, 'O2.5': 1.7, 'U2.5': 2.1, GG: 1.85, NG: 1.9, 'O1.5': 1.2, 'U1.5': 4.2, 'X2+O1.5': 3.1, '1+O1.5': 1.6, 'X+GG': 5.5, 'GG+O2.5': 2.05, '12+O1.5': 1.4 };
const mboro = { 1: 0.63, X: 0.22, 2: 0.15, '1X': 0.85, X2: 0.37, 12: 0.78, 'O2.5': 0.56, 'U2.5': 0.44, GG: 0.52, NG: 0.48, 'O1.5': 0.8, 'U1.5': 0.2 };
for (const stretto of [true, false]) for (const tipo of ['tutte', 'combo', 'semplici']) {
  const k = S.esiti(boro, mboro, stretto, tipo, [2.0, 0.9, -0.08]).map(e => e.k); assert(k.length); assert(!k.some(x => /^(X2|X|2)(\+|$)/.test(x)), k.join());
  if (tipo !== 'combo') assert(k.includes('1')); if (tipo !== 'semplici') assert(k.includes('1+O1.5') && k.includes('GG+O2.5'));
}
assert(S.esiti({ 1: 2.7, X: 3.2, 2: 2.8 }, { 1: 0.36, X: 0.29, 2: 0.35 }, true).some(e => e.k === '2'));      // partita equilibrata: vale tutto
// scelta: confronto con tutte le combinazioni possibili
let seme = 7; const caso = () => (seme = seme * 16807 % 2147483647) / 2147483647;
for (let giro = 0; giro < 60; giro++) {
  const partite = Array.from({ length: 6 }, (_, i) => ({ id: 'p' + i, t: i, esiti: Array.from({ length: 4 }, (_, k) => { const x = 0.2 + 0.65 * caso(); return { k: 'e' + k, p: x, o: 0.95 / x }; }) }));
  const quota = [3, 8, 15][giro % 3], min = 3 + giro % 2; let top = 0;
  const tutte = (i, n, a, b) => { if (i === 6) { if (n >= min && a >= quota && a <= quota * 1.15) top = Math.max(top, b); return; } tutte(i + 1, n, a, b); for (const e of partite[i].esiti) tutte(i + 1, n + 1, a * e.o, b * e.p); };
  tutte(0, 0, 1, 1); const r = S.componi({ partite, quota, minimo: min });
  if (top) { assert(r && r.prob >= top * 0.97, `${r?.prob} ${top}`); }
  if (r) { assert(r.quota >= quota * 0.9999 && r.quota <= quota * (top ? 1.151 : 1.71) && r.giocate.length >= min && r.giocate.length <= 6); assert.strictEqual(new Set(r.giocate.map(g => g.id)).size, r.giocate.length); vicino(r.quota, r.giocate.reduce((t, g) => t * g.o, 1)); }
}
// giocata inserita a mano: resta, conta nella quota e la sua partita non torna due volte
const partite = [0, 1, 2, 3].map(i => ({ id: 'p' + i, t: i, esiti: [{ k: '1', p: 0.6, o: 1.6 }, { k: '2', p: 0.3, o: 3 }] })), fissa = { id: 'p0', m: partite[0], k: '1+O2.5', o: 2.5, p: 0.38 };
const r = S.componi({ partite, quota: 8, fisse: [fissa] }); assert(r.giocate.includes(fissa)); assert.strictEqual(r.giocate.filter(g => g.id === 'p0').length, 1); assert(r.quota >= 8);
assert.strictEqual(S.componi({ partite: partite.slice(0, 2), quota: 8 }), null);
assert.strictEqual(S.nome('1X+O2.5'), '1X + Over 2.5'); assert.strictEqual(S.nome('cs:2-1'), 'Risultato 2-1');
// almeno una combo: confronto con tutte le combinazioni; quote dell'altro solo dove mancano le proprie
for (let giro = 0; giro < 30; giro++) {
  const v = Array.from({ length: 5 }, (_, i) => ({ id: 'c' + i, t: i, esiti: ['1', 'X', '1+GG'].map(k => { const x = 0.2 + 0.6 * caso(); return { k, p: x, o: (k.includes('+') ? 0.84 : 0.95) / x }; }) })); let top = 0;
  const tutte = (i, n, a, b, c) => { if (i === 5) { if (c && n >= 3 && a >= 8 && a <= 9.2) top = Math.max(top, b); return; } tutte(i + 1, n, a, b, c); for (const e of v[i].esiti) tutte(i + 1, n + 1, a * e.o, b * e.p, c || e.k.includes('+')); };
  tutte(0, 0, 1, 1, false); const x = S.componi({ partite: v, quota: 8, unaCombo: true }); if (top) assert(x.prob >= top * 0.97); if (x) assert(x.giocate.some(g => g.k.includes('+')));
}
const mia = { 1: 2.1, X: 3.3, 2: 3.5, 'O2.5': 1.9, 'U2.5': 1.85 }, sua = { ...mia, 1: 2.2, '1X': 1.3, '1+O2.5': 3.6 }, mix = S.tutti({ o: mia, o2: sua, modello: { 1: 0.5, '1X': 0.75 }, gol: [1.6, 1.1, -0.08] }, false, 'tutte');
assert.deepStrictEqual(mix.map(e => [e.k, e.o, !!e.altrui]), [['1', 2.1, false], ['1X', 1.3, true], ['1+O2.5', 3.6, true]]);
// equilibrio: la schedina a quota 15 in 6 partite del 31/12/2026 aveva 12 + Over 3.5 a 4,40 e 1X a 1,05
const va = S.equilibrio(15, 6); assert.deepStrictEqual([4.40, 1.15, 1.30, 1.05, 1.95, 2.5].map(o => va({ o })), [false, true, true, false, true, true]);
assert(S.equilibrio(8, 3)({ o: 3 }) && !S.equilibrio(8, 3)({ o: 3.2 }) && S.equilibrio(30, 3)({ o: 4.6 }));
// tutte le partite del campionato: una giocata ciascuna, confronto con tutte le combinazioni
for (let giro = 0; giro < 40; giro++) {
  const v = Array.from({ length: 6 }, (_, i) => ({ id: 't' + i, t: i, esiti: ['1', '1X', 'O2.5', '1+GG'].map(k => { const x = 0.3 + 0.55 * caso(); return { k, p: x, o: 0.93 / x }; }) })), quota = [4, 15, 40][giro % 3], una = giro % 2 === 1; let top = 0;
  const tutte = (i, a, b, c) => { if (i === 6) { if (a >= quota && (c || !una)) top = Math.max(top, b); return; } for (const e of v[i].esiti) tutte(i + 1, a * e.o, b * e.p, c || e.k.includes('+')); };
  tutte(0, 1, 1, false); const x = S.componiTutte({ partite: v, quota, unaCombo: una });
  if (top) { assert(x && x.giocate.length === 6 && new Set(x.giocate.map(g => g.id)).size === 6 && x.quota >= quota * 0.9999 && x.prob >= top * 0.96, `${x?.prob} ${top}`); if (una) assert(x.giocate.some(g => g.k.includes('+'))); }
}
const alta = S.componiTutte({ partite: Array.from({ length: 12 }, (_, i) => ({ id: i, t: i, esiti: [{ k: '1X', p: 0.75, o: 1.27 }, { k: '1', p: 0.5, o: 1.9 }] })), quota: 8 }); assert(alta.sopra && alta.giocate.length === 12 && alta.giocate.every(g => g.k === '1X'));
// segni fissi e risultati esatti: solo quelli, e mai contro una favorita netta
const fis = (q, t) => S.esiti(q, mboro, true, t, [2.0, 0.9, -0.08]).map(e => e.k).sort(), conGol = { ...boro, 'cs:1-1': 8, 'cs:1-0': 8, 'cs:2-0': 7.5, 'cs:2-1': 8.5, 'cs:0-1': 19 };
assert.deepStrictEqual(fis(conGol, 'fissi'), ['1', '1+O1.5']); assert.deepStrictEqual(fis(conGol, 'fissisoli'), ['1']); assert.deepStrictEqual(fis(conGol, 'fissicombo'), ['1+O1.5']);
assert.deepStrictEqual(fis(conGol, 'esatti'), ['cs:1-0', 'cs:2-0', 'cs:2-1']); for (const t of ['tutte', 'una', 'combo', 'semplici']) assert(!fis(conGol, t).some(k => k.startsWith('cs:')));
const pari = S.esiti({ 1: 2.3, X: 3.2, 2: 3.2, 'cs:1-1': 6, 'cs:1-0': 7.5, 'cs:0-1': 9.5 }, { 1: 0.42, X: 0.29, 2: 0.29 }, true, 'esatti', [1.45, 1.15, -0.08]).map(e => e.k); assert(pari.includes('cs:1-1') && pari.includes('cs:1-0') && !pari.includes('cs:0-1'));
// con tanti risultati quotati decidono le loro quote: Roma - Frosinone, 2-1 a 8,78 prima di 2-0 a 12,16
const roma = S.esiti({ 1: 1.55, X: 4.2, 2: 5.5, 'O2.5': 1.6, 'U2.5': 2.3, GG: 1.85, NG: 1.9, 'cs:1-1': 9.6, 'cs:2-0': 12.16, 'cs:2-1': 8.78, 'cs:1-0': 13, 'cs:3-1': 11, 'cs:3-0': 14, 'cs:2-2': 12.7, 'cs:0-0': 21, 'cs:0-1': 19, 'cs:1-2': 15 }, { 1: 0.59, X: 0.21, 2: 0.2 }, true, 'esatti', [2.3644, 1.3845, -0.08]).sort((a, b) => b.p - a.p);
assert.strictEqual(roma[0].k, 'cs:2-1'); assert(roma.every((e, i) => !i || e.o >= roma[i - 1].o) && roma.every(e => e.p * e.o <= 0.9001));
// le piu' probabili: confronto con tutte le combinazioni, anche con una combo obbligatoria
for (let giro = 0; giro < 40; giro++) {
  const v = Array.from({ length: 6 }, (_, i) => ({ id: 'g' + i, t: i, esiti: ['1', '2', '1+GG'].filter((_, j) => j < 2 || caso() > 0.4).map(k => ({ k, p: 0.1 + 0.5 * caso(), o: 3 })) })), n = 1 + giro % 4, una = giro % 2 === 1; let top = 0;
  const tutte = (i, m, b, c) => { if (i === 6) { if (m === n && (c || !una)) top = Math.max(top, b); return; } tutte(i + 1, m, b, c); for (const e of v[i].esiti) tutte(i + 1, m + 1, b * e.p, c || e.k.includes('+')); };
  tutte(0, 0, 1, false); const x = S.piuProbabili({ partite: v, minimo: n, unaCombo: una }); if (top) { assert.strictEqual(x.giocate.length, n); vicino(x.prob, top); } else assert.strictEqual(x, null);
}
// tetto: nessuna schedina lo supera e, se ce n'e' una che ci sta, si trova la piu' probabile (confronto con tutte)
for (let giro = 0; giro < 60; giro++) {
  const v = Array.from({ length: 5 }, (_, i) => ({ id: 'z' + i, t: i, esiti: [0, 1, 2].map(j => { const x = 0.07 + 0.11 * caso(); return { k: 'cs:' + j + '-0', p: x, o: (0.7 + 0.2 * caso()) / x }; }) })), n = 3 + giro % 3, quota = 8, tetto = [250, 900, 4000][giro % 3] * (0.5 + caso()); let top = 0;
  const tutte = (i, m, a, b) => { if (i === 5) { if (m >= n && a >= quota && a <= tetto) top = Math.max(top, b); return; } tutte(i + 1, m, a, b); for (const e of v[i].esiti) tutte(i + 1, m + 1, a * e.o, b * e.p); };
  tutte(0, 0, 1, 1); const x = { partite: v, quota, minimo: n, tetto }, y = S.entroTetto(x, S.piuProbabili(x));
  if (top) assert(y && y.quota <= tetto * 1.000001 && y.giocate.length >= n && y.prob >= top * 0.95, `${y?.prob} ${top}`); else assert(!y);
  const z = S.componiTutte({ partite: v, quota, tetto }); assert(!z || (z.quota <= tetto * 1.000001 && z.giocate.length === 5)); const w = S.componi({ partite: v, quota: 200, tetto: 210 }); assert(!w || w.quota <= 210.001);
}
assert.strictEqual(S.componi({ partite, quota: 2, minimo: 1, fisse: [fissa], tetto: 2.4 }), null);
console.log('schedina ok');
