// node test/quote.test.js  (lo esegue anche unittest, se Node e' installato)
const Q = require('../web/quote.js'), assert = require('assert');
const T = Date.parse('2027-01-02T19:45:00Z'), H = 36e5, G = 24 * H;
const ev = (h, a, t = T, o = { 1: 2 }) => ({ h, a, t, o });
const si = (...x) => { const e = Q.trova(...x); assert(e, JSON.stringify(x)); return e; }, no = (...x) => assert.strictEqual(Q.trova(...x), null, JSON.stringify(x));
si(['Man City', 'Manchester City FC'], ['Wolves', 'Wolverhampton'], T, true, [ev('Manchester City', 'Wolverhampton')]);
si(['Bayern Munich', 'Bayern Monaco'], ['FC Koln', 'Colonia'], T, true, [ev('Bayern Monaco', 'Colonia')]);
si(['Inter', 'FC Internazionale Milano'], ['Milan', 'AC Milan'], T, true, [ev('Inter', 'Milan')]);
si(['Ein Frankfurt', 'Eintracht Francoforte'], ['Paris SG', 'PSG'], T, true, [ev('E. Francoforte', 'P.S.G.')]);
no(['Milan', 'AC Milan'], ['Inter'], T, true, [ev('Inter', 'Milan')]);                       // campo invertito
no(['Man City', 'Manchester City FC'], ['Arsenal'], T, true, [ev('Manchester United', 'Arsenal')]);
no(['Paris FC'], ['Lens', 'RC Lens'], T, true, [ev('Paris Saint Germain', 'Lens')]);
no(['Roma'], ['Lazio'], T, true, [ev('Roma U19', 'Lazio U19'), ev('Roma Women', 'Lazio Women'), ev('Roma (W)', 'Lazio (W)'), ev('Roma SRL', 'Lazio SRL')]);
no(['Roma'], ['Lazio'], T, true, [ev('Roma', 'Lazio', T + 5 * H)]);                          // altro orario
si(['Roma'], ['Lazio'], T, false, [ev('Roma', 'Lazio', T + 5 * G)]);                         // data provvisoria: vale quella del bookmaker
no(['Roma'], ['Lazio'], T, false, [ev('Roma', 'Lazio', T + 7 * G)]);
no(['Roma'], ['Lazio'], T, false, [ev('Roma', 'Lazio'), ev('Roma', 'Lazio', T + 48 * H)]);   // due partite diverse: nessuna
assert.strictEqual(si(['Inter', 'Inter Milan'], ['Roma', 'AS Roma'], T, true, [ev('Inter', 'Roma'), ev('Inter Milano', 'AS Roma', T, { 1: 2, X: 3 })]).o.X, 3);   // stessa partita scritta due volte
si(['Man United', 'Manchester United FC'], ['Leeds'], T, false, [ev('Manchester Utd', 'Leeds Utd', T + G)]);
no(['Paris FC'], ['Nice', 'Nizza'], T, false, [ev('Paris SG', 'Nizza', T + G)]);
no(['Roma'], ['Lazio'], T, true, [ev('Roma (F)', 'Lazio (F)')]);
si(['Real Madrid'], ['Getafe'], T, false, [ev('R. Madrid', 'Getafe')]);
no(['Vallecano', 'Rayo Vallecano de Madrid'], ['Getafe'], T, false, [ev('R. Madrid', 'Getafe')]);
no(['Bayern Munich', 'Bayern Monaco', 'Bayern'], ['Mainz'], T, false, [ev('Bayer Leverkusen', 'Mainz')]);
no(['Espanol', 'RCD Espanyol de Barcelona'], ['Elche'], T, false, [ev('Barcellona', 'Elche')]);
no(['Sempronio'], ['Napoli'], T, true, [ev('Caio', 'Napoli')]);
const riga = (market, line, outcomes, x = {}) => ({ event_id: 'e', home_team: 'Roma', away_team: 'Lazio', commence_time: '2027-01-02T19:45:00.000Z',
  market, line, scope: null, period: null, bookmakers: [{ key: 'pinnacle', outcomes: { HOME: 9 } }, { key: 'snai', outcomes: { HOME: 7 } }, { key: 'sisal', outcomes, last_update: '2027-01-02T10:00:00Z', ...x }] });
const righe = [riga('1x2', null, { HOME: 2.1, DRAW: 0, AWAY: '3' }), riga('dc', null, { '1X': 1.3, 12: 1.32, X2: 1.7 }), riga('btts', null, { YES: 1.8, NO: 1.9 }),
  riga('ou', 2.5, { OVER: 1.9, UNDER: 1.8 }, { suspended: ['OVER'] }), riga('ou', 2.25, { OVER: 1.7 }), riga('ou', '1.5', { OVER: 1.25 }),
  { ...riga('ou', 1.5, { OVER: 4 }), scope: 'home_team' }, { ...riga('1x2', null, { HOME: 5 }), period: '1st_half' }, { ...riga('1x2', null, {}), bookmakers: [] }, { market: '1x2' }];
const e = [...Q.leggi(righe, 'sisal').values()];
assert.strictEqual(e.length, 1);
assert.deepStrictEqual(e[0].o, { 1: 2.1, '1X': 1.3, 12: 1.32, X2: 1.7, GG: 1.8, NG: 1.9, 'U2.5': 1.8, 'O1.5': 1.25 });
assert.strictEqual([...Q.leggi(righe, 'snai').values()][0].o[1], 7);
assert.strictEqual(Q.leggi(righe, 'goldbet').size, 0);
assert.strictEqual([...Q.leggi([{ ...riga('1x2', null, { HOME: 2 }), home_team: null, away_team: null, event: 'Roma - Lazio' }], 'sisal').values()][0].a, 'Lazio');
// combo: tante scritture, un solo significato; quello che non si capisce si scarta
const S = require('../web/schedina.js'), c = Q.combinata;
for (const [m, l, k, r] of [['1x2_u_o', 2.5, '1 + OVER', '1+O2.5'], ['1x2_u_o', '2.5', 'HOME_UNDER', '1+U2.5'], ['1x2_u_o', null, 'X_OVER_1_5', 'X+O1.5'], ['1x2_u_o', 3.5, '2OV', '2+O3.5'], ['1x2_u_o', 1.5, '1 e Over 1,5', '1+O1.5'],
  ['1x_u_o', 2.5, 'OVER', '1X+O2.5'], ['1x_u_o', 2.5, '1X + UNDER 2.5', '1X+U2.5'], ['x2_u_o', 3.5, 'X2/UN', 'X2+U3.5'], ['12_u_o', 1.5, '12OVER', '12+O1.5'], ['1x2_gg_ng', null, '1GG', '1+GG'], ['1x2_gg_ng', null, 'X + NO GOAL', 'X+NG'],
  ['1x2_gg_ng', null, 'AWAY_YES', '2+GG'], ['1x_gg_ng', null, 'GOAL', '1X+GG'], ['12_gg_ng', null, '12_NO', '12+NG'], ['gg_ng_u_o', 2.5, 'GG_OVER', 'GG+O2.5'], ['gg_ng_u_o', 2.5, 'NOGOAL UNDER', 'NG+U2.5']]) assert.strictEqual(c(m, l, k), r, k);
for (const [m, l, k] of [['1x2_u_o', 2.5, '1'], ['1x2_u_o', 2.5, '1X + OVER'], ['1x2_u_o', null, '1 + OVER'], ['1x_u_o', 2.5, 'X2 + OVER'], ['1x2_u_o', 2.5, '1 + OVER 1.5'], ['1x2_gg_ng', null, 'PIPPO'], ['1x2_gg_ng', null, '1 GG NG'], ['1_o_over', 2.5, 'YES'], ['gg_ng_u_o', 2.5, 'OVER']]) assert.strictEqual(c(m, l, k), null, k);
assert.strictEqual(c('1x2_u_o', 4.5, '1 + OVER'), undefined);                                 // capita, ma e' una linea che non serve
// righe vere di Eurobet, viste il 31/12/2026: le doppie chance si leggono, i doppioni si saltano senza avvisi
const vere = [['12_gg_ng', null, { '12 + GOAL': 2, '12 + NOGOAL': 2.1, 'X + GOAL': 6, 'X + NOGOAL': 18.5 }], ['12_u_o', 1.5, { '12 + UNDER': 8.4, '12 + OVER': 1.17, 'X + UNDER': 18.5, 'X + OVER': 6 }],
  ['1x_gg_ng', null, { '1X - GG': 1.73, '1X + NG': 2.15, '2 + GG': 12.5, '2 + NG': 16 }], ['1x_u_o', 1.5, { '1X + UNDER': 7.8, '1X + OVER': 1.09, '2 + UNDER': 26.5, '2 + OVER': 10 }],
  ['x2_gg_ng', null, { 'X2 + GG': 4.6, 'X2 + NG': 11.5, '1 + GG': 2.2, '1 + NG': 2.3 }], ['x2_u_o', 1.5, { '1 + UNDER': 9.8, '1 + OVER': 1.25, 'X2 + UNDER': 14.5, 'X2 + OVER': 4.2 }]], nessuna = {};
const lette = Q.leggi(vere.map(([m, l, o]) => riga('other:' + m, l, o)), 'sisal', new Map(), nessuna);
assert.deepStrictEqual([...lette.values()][0].o, { '12+GG': 2, '12+NG': 2.1, '12+U1.5': 8.4, '12+O1.5': 1.17, '1X+GG': 1.73, '1X+NG': 2.15, '1X+U1.5': 7.8, '1X+O1.5': 1.09, 'X2+GG': 4.6, 'X2+NG': 11.5, 'X2+U1.5': 14.5, 'X2+O1.5': 4.2 });
assert.deepStrictEqual(nessuna, {});
const base = { 1: 2.1, X: 3.3, 2: 3.5, 'O2.5': 1.9, 'U2.5': 1.85, GG: 1.75, NG: 1.95 }, prova = [{ o: { ...base, '1+O2.5': 3.6, '2+O2.5': 1.3, '1+GG': 30, 'cs:1-1': 6.5 } }, { o: { '1+GG': 3 } }];
assert.deepStrictEqual(Q.controllaCombo(prova), { lette: 2, scartate: 3 }); assert.strictEqual(prova[0].o['1+O2.5'], 3.6); assert.strictEqual(prova[0].o['2+O2.5'], undefined);
const ig = {}; const ce = Q.leggi([{ ...riga('other:1x2_u_o', 2.5, { '1 + OVER': 3.6, '1 + UNDER': 4 }) }, { ...riga('other:1x2_gg_ng', null, { E1: 3 }) }], 'sisal', new Map(), ig);
assert.deepStrictEqual([...ce.values()][0].o, { '1+O2.5': 3.6, '1+U2.5': 4 }); assert.deepStrictEqual(ig, { 'other:1x2_gg_ng': '1x2_gg_ng : E1 3' });
// Sportium: doppia chance e risultati esatti nella stessa partita
const sp = [riga('1x2', null, {}), riga('dc', null, {}), riga('cs', null, {})]; [{ HOME: 2.1, DRAW: 3.3, AWAY: 3.5 }, { '1X': 1.3, 12: 1.32, X2: 1.7 }, { '1-1': 6.5, OTHER: 15 }].forEach((o, i) => { sp[i].bookmakers = [{ key: 'sportium', outcomes: o, suspended: [] }]; });
assert.deepStrictEqual([...Q.leggi(sp, 'sportium').values()][0].o, { 1: 2.1, X: 3.3, 2: 3.5, '1X': 1.3, 12: 1.32, X2: 1.7, 'cs:1-1': 6.5 });
console.log('quote ok');
