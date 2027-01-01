// node test/pdf.test.js  (lo esegue anche unittest, se Node e' installato)
const P = require('../web/pdf.js'), assert = require('assert');
const riga = { quando: 'sab 2 gen, 20:45, Serie A', nome: "Nott'm Forest - Beşiktaş (B) \\ Łódź", sotto: 'probabilità 71%', giocata: '1 + Over 2.5', quota: '1,34', libro: 'Eurobet' };
const f = n => ({ creata: '1 gennaio 2027 alle 16:43', quota: '8,02', puntata: '5 €', vincita: '40,09\u00a0€', righe: Array(n).fill(riga), voci: [['Probabilità', '10%']], note: ['parola '.repeat(20).trim()] });
for (const n of [1, 10, 30]) {
  const s = P.componi(f(n)); assert(s.startsWith('%PDF-1.4\n') && s.endsWith('%%EOF\n')); assert(/^[\x0a\x20-\x7e]*$/.test(s));      // tutto ASCII: le posizioni valgono anche in byte
  const x = +/startxref\n(\d+)/.exec(s)[1]; assert(s.startsWith('xref', x)); const voci = s.slice(x).match(/^\d{10} 00000 n $/gm);
  voci.forEach((v, i) => assert(s.startsWith(`${i + 1} 0 obj`, +v.slice(0, 10)))); assert(s.includes(`/Size ${voci.length + 1} `));
  for (const m of s.matchAll(/\/Length (\d+) >>\nstream\n/g)) assert(s.startsWith('endstream', m.index + m[0].length + +m[1]));
  const pagine = s.match(/\/Type \/Page /g).length; assert(s.includes(`/Count ${pagine} `)); assert(n === 30 ? pagine > 2 : pagine === 1); assert.strictEqual(s.split("(Nott'm Forest - Besiktas \\050B\\051 \\134 L\\363dz)").length - 1, n);
  for (const m of s.matchAll(/Tf ([\d.-]+) ([\d.-]+) Td/g)) assert(+m[1] >= 39 && +m[1] < 560 && +m[2] > 20 && +m[2] < 830);      // niente fuori dal foglio
}
assert.strictEqual(P.largo('Serie A', 10), 32.79); assert(P.acapo('una riga troppo lunga per starci', 12, 60).every(r => P.largo(r, 12) <= 60));
// app Android: nome semplice e PDF in base64; con l'app vecchia si avvisa
let preso; globalThis.Ponte = { salvaPdf: (n, b) => { preso = [n, atob(b)]; } }; assert.strictEqual(P.salva(f(2), new Date(2027, 0, 1, 16, 5)), 'app');
assert.strictEqual(preso[0], 'Schedina_2027-01-01_16-05.pdf'); assert(/^[A-Za-z0-9_-]{1,60}[.]pdf$/.test(preso[0])); assert.strictEqual(preso[1], P.componi(f(2)));
globalThis.Ponte = {}; assert.strictEqual(P.salva(f(2)), 'vecchia');
console.log('pdf ok');
