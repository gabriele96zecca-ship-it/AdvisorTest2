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
console.log('quote ok');
