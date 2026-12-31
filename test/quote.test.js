// node test/quote.test.js  (lo esegue anche unittest, se Node e' installato)
const Q = require('../web/quote.js'), assert = require('assert');
const T = Date.parse('2027-01-02T19:45:00Z'), H = 36e5;
const ev = (h, a, t = T) => ({ h, a, t, q: {} });
const si = (...x) => assert(Q.trova(...x)), no = (...x) => assert.strictEqual(Q.trova(...x), null);
si(['Man City', 'Manchester City FC'], ['Wolves', 'Wolverhampton'], T, true, [ev('Manchester City', 'Wolverhampton')]);
si(['Bayern Munich', 'Bayern Monaco'], ['FC Koln', 'Colonia'], T, true, [ev('Bayern Monaco', 'Colonia')]);
si(['Inter', 'FC Internazionale Milano'], ['Milan', 'AC Milan'], T, true, [ev('Inter', 'Milan')]);
no(['Milan', 'AC Milan'], ['Inter'], T, true, [ev('Inter', 'Milan')]);                       // campo invertito
no(['Man City', 'Manchester City FC'], ['Arsenal'], T, true, [ev('Manchester United', 'Arsenal')]);
no(['Paris FC'], ['Lens', 'RC Lens'], T, true, [ev('Paris Saint Germain', 'Lens')]);
no(['Roma'], ['Lazio'], T, true, [ev('Roma U19', 'Lazio U19'), ev('Roma Women', 'Lazio Women'), ev('Roma (W)', 'Lazio (W)')]);
no(['Roma'], ['Lazio'], T, true, [ev('Roma', 'Lazio', T + 5 * H)]);                          // altro orario
si(['Roma'], ['Lazio'], T, false, [ev('Roma', 'Lazio', T + 30 * H)]);                        // data provvisoria
no(['Roma'], ['Lazio'], T, false, [ev('Roma', 'Lazio', T + 90 * H)]);
no(['Roma'], ['Lazio'], T, false, [ev('Roma', 'Lazio'), ev('Roma', 'Lazio', T + 48 * H)]);   // due candidate uguali: nessuna
const riga = (market, line, outcomes, x = {}) => ({ event_id: 'e', home_team: 'Roma', away_team: 'Lazio', commence_time: '2027-01-02T19:45:00.000Z',
  market, line, period: 'full_time', bookmakers: [{ key: 'pinnacle', outcomes: { HOME: 9 } }, { key: 'snai', outcomes: { HOME: 7 } }, { key: 'sisal', outcomes, last_update: '2027-01-02T10:00:00Z', ...x }] });
const e = [...Q.leggi([riga('1x2', null, { HOME: 2.1, DRAW: 0, AWAY: '3' }), riga('dc', null, { '1X': 1.3, 12: 1.32, X2: 1.7 }), riga('btts', null, { YES: 1.8, NO: 1.9 }),
  riga('ou', 2.5, { OVER: 1.9, UNDER: 1.8 }, { suspended: ['OVER'] }), riga('ou', 2.25, { OVER: 1.7 }), riga('ou', '1.5', { OVER: 1.25 }),
  { ...riga('1x2', null, { HOME: 5 }), period: 'first_half' }, { ...riga('1x2', null, {}), bookmakers: [] }, { market: '1x2' }]).values()];
assert.deepStrictEqual(e[0].q.sisal.o, { 1: 2.1, '1X': 1.3, 12: 1.32, X2: 1.7, GG: 1.8, NG: 1.9, 'U2.5': 1.8, 'O1.5': 1.25 });
assert.strictEqual(e.length, 1);
assert.deepStrictEqual(Object.keys(e[0].q).sort(), ['sisal', 'snai']);      // gli altri bookmaker sono ignorati
assert.strictEqual(e[0].q.snai.o[1], 7);
console.log('quote ok');
