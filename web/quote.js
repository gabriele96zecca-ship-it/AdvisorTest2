// Quote personali dei bookmaker italiani. Le scarica questo telefono con la chiave di chi lo usa:
// non passano dalla pagina pubblica e la chiave va solo a odss-api.com. Nell'app Android 1.2 la
// chiave sta cifrata nel telefono e questa pagina non la legge mai.
'use strict';
const Quote = (() => {
  const BASE = 'https://odss-api.com/api/v1/odds', LIBRI = { sisal: 'Sisal', snai: 'SNAI', goldbet: 'GoldBet' }, GIORNI = 7, PAGINE = 3;
  const ESITI = { '1x2': { HOME: '1', DRAW: 'X', AWAY: '2' }, dc: { '1X': '1X', 12: '12', X2: 'X2' }, btts: { YES: 'GG', NO: 'NG' } };

  // ---------------------------------------------------------------- nomi e abbinamento
  const VUOTE = new Set('fc afc cf sc ac as ss us ssc cd ud sd rcd rc bc sv fk sk bk if cp calcio club de do the and'.split(' '));
  const ALTRE = /\b(u\d\d|women|woman|femm\w*|donne|ladies|riserve|reserves?|primavera|youth)\b|\b(w|ii|b)$/;
  const semplice = n => n.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ø/gi, 'o').replace(/ß/g, 'ss').toLowerCase()
    .replace(/&/g, ' and ').replace(/['’]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
  const parole = n => { const t = semplice(n).split(' ').filter(Boolean), u = t.filter(x => !VUOTE.has(x)); return u.length ? u : t; };
  const uguali = (a, b) => a === b || (a.length >= 3 && b.startsWith(a)) || (b.length >= 3 && a.startsWith(b));
  const simili = (a, b) => {
    const x = parole(a), y = parole(b); let n = 0; const liberi = [...y];
    for (const p of x) { const i = liberi.findIndex(q => uguali(p, q)); if (i >= 0) { n++; liberi.splice(i, 1); } }
    return 2 * n / (x.length + y.length);
  };
  const migliore = (nomi, altro) => {
    const squadra = nomi.some(n => ALTRE.test(semplice(n)));
    return !squadra && ALTRE.test(semplice(altro)) ? 0 : Math.max(...nomi.map(n => simili(n, altro)));
  };
  // Serve somiglianza di ENTRAMBE le squadre, orario compatibile e nessun concorrente vicino.
  // Con la data provvisoria la finestra e' larga, quindi i nomi devono coincidere di piu'.
  const trova = (casa, ospite, inizio, sicuro, eventi) => {
    const finestra = (sicuro ? 4 : 60) * 36e5, soglia = sicuro ? 0.6 : 0.75; let top = null, secondo = 0;
    for (const e of eventi) {
      if (Math.abs(e.t - inizio) > finestra) continue;
      const h = migliore(casa, e.h), a = migliore(ospite, e.a);
      if (h < soglia || a < soglia) continue;
      if (!top || h + a > top.p) { secondo = top ? top.p : 0; top = { p: h + a, e }; } else secondo = Math.max(secondo, h + a);
    }
    return top && top.p - secondo >= 0.2 ? top.e : null;
  };

  // ---------------------------------------------------------------- lettura della risposta
  const valida = v => typeof v === 'number' && Number.isFinite(v) && v > 1;
  const leggi = (righe, eventi = new Map()) => {
    for (const r of righe || []) {
      const libri = (r.bookmakers || []).filter(b => b.key in LIBRI), t = Date.parse(r.commence_time);
      if (!libri.length || !r.home_team || !r.away_team || !Number.isFinite(t) || (r.period && r.period !== 'full_time')) continue;
      const chiave = r.event_id || r.home_team + r.away_team + t;
      const e = eventi.get(chiave) || { h: r.home_team, a: r.away_team, t, q: {} };
      for (const libro of libri) {
        const fermi = new Set(libro.suspended || []), q = e.q[libro.key] || { o: {}, u: 0 };
        for (const [k, v] of Object.entries(libro.outcomes || {})) {
          let m = ESITI[r.market]?.[k];
          if (r.market === 'ou' && [1.5, 2.5, 3.5].includes(Number(r.line))) m = { OVER: 'O', UNDER: 'U' }[k] + Number(r.line);
          if (m && valida(v) && !fermi.has(k)) q.o[m] = v;
        }
        q.u = Math.max(q.u, Date.parse(libro.last_update) || 0);
        if (Object.keys(q.o).length) e.q[libro.key] = q;
      }
      if (Object.keys(e.q).length) eventi.set(chiave, e);
    }
    return eventi;
  };

  // ---------------------------------------------------------------- rete: app Android o browser
  const attese = {}; let giro = 0;
  globalThis.__ponte = (id, stato, limite, resto) => { attese[id]?.({ stato, limite, resto, corpo: globalThis.Ponte.corpo(id) }); delete attese[id]; };
  const nativa = () => typeof globalThis.Ponte?.haChiave === 'function';      // app Android 1.2: chiave cifrata nel telefono
  const chiedi = async (query, chiave) => {
    if (globalThis.Ponte) return new Promise(ok => {
      const id = 'q' + ++giro; attese[id] = ok;
      nativa() ? globalThis.Ponte.quote(query, id) : globalThis.Ponte.chiedi(query, chiave, id);
    });
    const r = await fetch(BASE + '?' + query, { headers: { 'x-api-key': chiave }, cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' });
    return { stato: r.status, limite: r.headers.get('X-Quota-Limit'), resto: r.headers.get('X-Quota-Remaining'), corpo: await r.text() };
  };
  const errore = (stato, corpo) => {
    if (stato === 401 || stato === 403) return 'La chiave non è valida. Controllala e salvala di nuovo.';
    if (stato === 429) return /retry_at/.test(corpo) ? 'Hai finito gli aggiornamenti di questo mese.' : 'Troppe richieste ravvicinate: riprova fra un minuto.';
    if (stato === 0) return globalThis.Ponte ? 'Il servizio delle quote non risponde. Controlla la connessione.'
      : 'Il browser non riesce a leggere il servizio delle quote. Usa l\'app Android Giornata 1.2.';
    return `Il servizio delle quote ha risposto con un errore (${stato}).`;
  };
  const scarica = async (chiave, ora = Date.now()) => {
    const eventi = new Map(), info = { limite: null, resto: null }; let dopo = '', conLinee = true;
    for (let n = 0; n < PAGINE;) {
      const q = new URLSearchParams({ sport: 'calcio', bookmakers: Object.keys(LIBRI).join(','), market: '1x2,dc,btts,ou', period: 'full_time', content: 'match',
        commence_from: new Date(ora).toISOString(), commence_to: new Date(ora + GIORNI * 864e5).toISOString(), limit: '5000', after: dopo });
      if (conLinee) q.set('line', 'none,1.5,2.5,3.5');
      let r; try { r = await chiedi(q.toString(), chiave); } catch { r = { stato: 0, corpo: '' }; }
      info.limite = Number(r.limite) || info.limite; if (r.resto !== null && r.resto !== '' && r.resto !== undefined) info.resto = Number(r.resto);
      if (r.stato === 400 && conLinee) { conLinee = false; continue; }       // filtro sulle linee non accettato
      let d = null; try { d = JSON.parse(r.corpo); } catch { /* sotto */ }
      if (r.stato !== 200 || !d || !Array.isArray(d.odds)) { if (n) break; throw new Error(errore(r.stato === 200 ? 502 : r.stato, r.corpo || '')); }
      leggi(d.odds, eventi); n++; dopo = d.next_after || '';
      if (!dopo) break;
    }
    return { ...info, eventi: [...eventi.values()] };
  };

  // ---------------------------------------------------------------- memoria e pagina
  const M = { get: k => { try { return localStorage.getItem(k); } catch { return null; } },
    set: (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* piena o vietata */ } } };
  let stato = (() => { try { return JSON.parse(M.get('quote')) || {}; } catch { return {}; } })(), corsa = null, messaggio = '';
  if (stato.eventi?.some(e => !e.q)) stato = {};                            // salvate dalla versione solo SNAI
  let libro = M.get('libro') in LIBRI ? M.get('libro') : 'sisal';
  const haChiave = () => nativa() ? globalThis.Ponte.haChiave() : !!M.get('chiaveQuote');
  const quante = k => (stato.eventi || []).filter(e => e.q[k]).length;
  // Il piano gratuito ha 500 richieste al mese: piu' il piano e' grande, piu' spesso si aggiorna.
  const minuti = () => stato.limite >= 100000 ? 1 : stato.limite >= 10000 ? 3 : 15;
  const ora = t => new Date(t).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
  const numero = v => v.toFixed(2).replace('.', ',');

  const applica = (box = document) => {
    const ci = haChiave() && !!stato.eventi, adesso = Date.now();
    for (const el of box.querySelectorAll('[data-h]')) {
      el.querySelectorAll('.q:not(.b)').forEach(x => x.remove()); el.querySelectorAll('.b').forEach(x => { x.hidden = false; });
      const riga = el.querySelector('dd.qs'); if (riga) riga.hidden = riga.previousElementSibling.hidden = !ci;
      if (!ci) continue;
      const t = Date.parse(el.dataset.d), sicuro = !!el.dataset.k;
      const e = sicuro && t < adesso ? null : trova(el.dataset.h.split('|'), el.dataset.o.split('|'), t, sicuro, stato.eventi);
      const q = e?.q[libro];
      if (q) el.querySelectorAll('.b').forEach(x => { x.hidden = true; });      // mai due bookmaker mescolati
      if (q) for (const x of el.querySelectorAll('[data-m]')) {
        const v = q.o[x.dataset.m]; if (!v) continue;
        const s = document.createElement('small'); s.className = 'q'; s.textContent = numero(v); s.setAttribute('aria-label', `quota ${LIBRI[libro]} ${numero(v)}`); x.append(s);
      }
      if (riga) {
        riga.previousElementSibling.textContent = LIBRI[libro];
        riga.textContent = q ? `lette alle ${ora(q.u || stato.quando)}` : e ? 'questa partita non è quotata' : sicuro && t < adesso ? 'partita iniziata' : 'non trovate per questa partita';
      }
    }
  };
  const mostra = () => {
    const b = document.getElementById('quote'), p = document.getElementById('statoquote'), chiave = haChiave(); if (!b) return;
    b.classList.toggle('on', chiave && !!stato.eventi && !messaggio);
    document.getElementById('conchiave').hidden = !chiave; document.getElementById('senzachiave').hidden = chiave;
    document.getElementById('libro').innerHTML = Object.entries(LIBRI).map(([k, n]) =>
      `<option value="${k}"${k === libro ? ' selected' : ''}>${n}${stato.eventi ? ` (${quante(k)} partite)` : ''}</option>`).join('');
    p.textContent = corsa ? 'Aggiorno le quote...' : messaggio || (!chiave ? '' : !stato.quando ? 'Nessuna quota scaricata.'
      : (quante(libro) ? `Aggiornate alle ${ora(stato.quando)}: ${quante(libro)} partite ${LIBRI[libro]} nei prossimi ${GIORNI} giorni.`
        : `${LIBRI[libro]} non ha quote in questo momento: scegline un altro qui sotto.`)
        + (Number.isFinite(stato.resto) ? ` Ti restano ${stato.resto} aggiornamenti questo mese.` : ''));
  };
  const aggiorna = () => corsa ||= (async () => {
    mostra();
    try {
      const r = await scarica(nativa() ? '' : M.get('chiaveQuote'));
      stato = { quando: Date.now(), limite: r.limite ?? stato.limite, resto: r.resto, eventi: r.eventi };
      messaggio = r.eventi.length ? '' : 'Il servizio non ha quote di questi bookmaker in questo momento.'; M.set('quote', JSON.stringify(stato));
    } catch (e) { messaggio = e.message; stato.provato = Date.now(); }
    finally { corsa = null; applica(); mostra(); }
  })();
  const controlla = () => {
    if (document.hidden || !haChiave() || corsa) return;
    if (Number.isFinite(stato.resto) && stato.resto <= 20) return;           // ultimi 20: solo a mano
    if (Date.now() - Math.max(stato.quando || 0, stato.provato || 0) >= minuti() * 6e4) aggiorna();
  };
  const avvia = () => {
    const d = document.getElementById('pannello'), i = document.getElementById('chiave'), su = (id, f) => document.getElementById(id).addEventListener('click', f);
    if (nativa()) {                                                          // la chiave la chiede l'app, non la pagina
      const vecchia = M.get('chiaveQuote'); if (vecchia) { globalThis.Ponte.importa(vecchia); M.set('chiaveQuote', null); }
      document.getElementById('campochiave').hidden = true; document.querySelector('#senzachiave .si').textContent = 'Inserisci la chiave';
      document.getElementById('incolla').textContent = 'Tocca il pulsante e incollala: il telefono la conserva cifrata.';
      globalThis.__chiave = salvata => { if (salvata) { messaggio = ''; aggiorna(); } else mostra(); };
    }
    document.getElementById('libro').addEventListener('change', e => { libro = e.target.value; M.set('libro', libro); applica(); mostra(); });
    su('quote', () => { mostra(); d.showModal(); }); su('chiudi', () => d.close());
    document.getElementById('senzachiave').addEventListener('submit', e => {
      e.preventDefault(); if (nativa()) { globalThis.Ponte.inserisci(); return; }
      const v = i.value.trim(); if (!v) return;
      if (!/^[\w.-]{10,200}$/.test(v)) { messaggio = 'Questa non sembra una chiave: copiala per intero, senza spazi.'; mostra(); return; }
      M.set('chiaveQuote', v); i.value = ''; messaggio = ''; aggiorna();
    });
    su('adesso', () => aggiorna());
    su('togli', () => { if (nativa()) globalThis.Ponte.togli(); M.set('chiaveQuote', null); M.set('quote', null); stato = {}; messaggio = ''; applica(); mostra(); });
    if (globalThis.Ponte || haChiave()) {                                    // per chi usa le quote il pulsante sta in alto
      const b = document.getElementById('quote'); b.textContent = 'Quote'; document.querySelector('nav div').append(b);
    }
    if (nativa() && !haChiave() && !M.get('chiesta')) {                       // primo avvio dell'app: chiede la chiave una volta sola
      M.set('chiesta', '1'); setTimeout(() => globalThis.Ponte.inserisci(), 700);
    }
    document.addEventListener('visibilitychange', controlla); setInterval(controlla, 3e4); mostra(); controlla();
  };
  return { applica, avvia, trova, leggi, simili, scarica };
})();
globalThis.Quote = Quote;      // la pagina la chiama ogni volta che cambia campionato
if (typeof document !== 'undefined' && document.getElementById('pannello')) Quote.avvia();
if (typeof module !== 'undefined') module.exports = Quote;
