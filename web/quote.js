// Quote personali dei bookmaker italiani. Le scarica questo telefono con la chiave di chi lo usa:
// non passano dalla pagina pubblica e la chiave va solo a odss-api.com. Nell'app Android la
// chiave sta cifrata nel telefono e questa pagina non la legge mai.
'use strict';
const Quote = (() => {
  const BASE = 'https://odss-api.com/api/v1/odds', LIBRI = { snai: 'SNAI', sisal: 'Sisal', goldbet: 'GoldBet' }, GIORNI = 14, PAGINE = 6;
  const ESITI = { '1x2': { HOME: '1', DRAW: 'X', AWAY: '2' }, dc: { '1X': '1X', 12: '12', X2: 'X2' }, btts: { YES: 'GG', NO: 'NG' } };

  // ---------------------------------------------------------------- nomi e abbinamento
  const VUOTE = new Set('fc afc cf sc ac as ss us ssc cd ud sd rcd rc bc sv fk sk bk if cp calcio club de do the and'.split(' '));
  // Giovanili, femminili, riserve e partite simulate: mai scambiate per la prima squadra.
  const ALTRE = /\b(u\d\d|women|woman|femm\w*|donne|ladies|riserve|reserves?|primavera|youth|next gen|jong|srl|e?sports?|virtual\w*|cyber)\b|\b(w|ii|iii|b)$/, TRAPARENTESI = /\((w|f|d)\)\s*$/i;
  const semplice = n => n.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ø/gi, 'o').replace(/ß/g, 'ss').toLowerCase()
    .replace(/&/g, ' and ').replace(/['’]/g, '').replace(/[^a-z0-9]+/g, ' ').trim().replace(/\b([a-z]) (?=[a-z]\b)/g, '$1');      // P.S.G. = PSG
  // Abbreviazioni inglesi e tedesche piu' comuni, riportate alla stessa forma.
  const FORME = { utd: 'united', wed: 'wednesday', weds: 'wednesday', st: 'saint', sankt: 'saint', san: 'saint', koeln: 'koln', nottm: 'nottingham' };
  // Parole che molte squadre hanno in comune: da sole non bastano a riconoscerne una.
  const COMUNI = new Set(('paris milan real borussia racing deportivo sporting sparta union dundee manchester sheffield bristol athletic atletico olympique stade '
    + 'city united rovers county town saint nacional queens west new york los angeles independiente universidad dinamo dynamo inter fortuna eintracht rapid viktoria madrid barcelona barcellona sevilla siviglia lisbona berlin berlino rotterdam praga belgrado istanbul glasgow').split(' '));
  const parole = n => { const t = semplice(n).split(' ').filter(Boolean).map(x => FORME[x] || x), u = t.filter(x => !VUOTE.has(x)); return u.length ? u : t; };
  const distanza = (a, b) => {
    let r = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) { const v = [i]; for (let j = 1; j <= b.length; j++) v[j] = Math.min(r[j] + 1, v[j - 1] + 1, r[j - 1] + (a[i - 1] !== b[j - 1])); r = v; }
    return r[b.length];
  };
  // 1 = stessa parola (anche abbreviata o con una lettera diversa), 0.7 = sola iniziale (E. Francoforte), 0 = diversa
  const peso = (a, b) => {
    if (a === b) return 1;
    if (a + b === 'bayerbayern' || a + b === 'bayernbayer') return 0;
    const [c, l] = a.length < b.length ? [a, b] : [b, a];
    if (l.startsWith(c)) return c.length >= 3 ? 1 : 0.7;
    return c.length >= 5 && distanza(a, b) <= (c.length >= 9 ? 2 : 1) ? 1 : 0;
  };
  const simili = (a, b) => {
    const x = parole(a), y = parole(b), liberi = [...y]; let n = 0, proprie = 0;
    for (const p of x) {
      let k = -1, m = 0; liberi.forEach((q, i) => { const v = peso(p, q); if (v > m) { m = v; k = i; } });
      if (k >= 0) { n += m; if (m === 1 && !COMUNI.has(p) && !COMUNI.has(liberi[k])) proprie++; liberi.splice(k, 1); }
    }
    const s = 2 * n / (x.length + y.length);
    return proprie || (x.length === y.length && !liberi.length) ? s : Math.min(s, 0.5);
  };
  const migliore = (nomi, altro) => {
    const seconda = n => ALTRE.test(semplice(n)) || TRAPARENTESI.test(n);
    return seconda(altro) && !nomi.some(seconda) ? 0 : Math.max(...nomi.map(n => simili(n, altro)));
  };
  // Gli eventi sono di UN solo bookmaker. Servono squadre simili nello stesso ordine casa/ospite, orario
  // compatibile e nessun concorrente vicino. Con la data provvisoria la finestra e' larga, quindi almeno
  // una delle due deve coincidere quasi del tutto.
  const trova = (casa, ospite, inizio, sicuro, eventi) => {
    const finestra = sicuro ? 4 * 36e5 : 6 * 864e5, r = [];
    for (const e of eventi) {
      if (Math.abs(e.t - inizio) > finestra) continue;
      const h = migliore(casa, e.h), a = migliore(ospite, e.a);
      if (Math.min(h, a) >= 0.6 && (sicuro || h + a >= 1.5)) r.push({ p: h + a, e });
    }
    r.sort((x, y) => y.p - x.p || Object.keys(y.e.o).length - Object.keys(x.e.o).length);
    if (!r.length) return null;
    const uguale = e => Math.abs(e.t - r[0].e.t) <= 9e5;      // stesso minuto: e' la stessa partita, scritta due volte
    const altro = r.slice(1).find(x => !uguale(x.e));
    return !altro || r[0].p - altro.p >= 0.2 ? r[0].e : null;
  };
  const vicina = (casa, ospite, inizio, sicuro, eventi) => {               // solo per spiegare una quota che manca
    let top = null, p = 0.8;
    for (const e of eventi) if (Math.abs(e.t - inizio) <= (sicuro ? 1 : 6) * 864e5) { const v = migliore(casa, e.h) + migliore(ospite, e.a); if (v > p) { p = v; top = e; } }
    return top;
  };

  // ---------------------------------------------------------------- lettura della risposta
  const valida = v => typeof v === 'number' && Number.isFinite(v) && v > 1;
  const leggi = (righe, libro, eventi = new Map()) => {
    for (const r of righe || []) {
      const b = (r.bookmakers || []).filter(x => x.key === libro), t = Date.parse(r.commence_time), due = String(r.event || '').split(' - ');
      const h = r.home_team || (due.length === 2 ? due[0] : ''), a = r.away_team || (due.length === 2 ? due[1] : '');
      // solo partita intera: niente primo tempo e niente gol di una sola squadra
      if (!b.length || !h || !a || !Number.isFinite(t) || (r.period && r.period !== 'full_time') || (r.scope && r.scope !== 'match')) continue;
      const chiave = r.event_id || h + a + t, e = eventi.get(chiave) || { id: r.event_id || '', h, a, t, o: {} };
      for (const x of b) {
        const fermi = new Set(x.suspended || []);
        for (const [k, v] of Object.entries(x.outcomes || {})) {
          let m = ESITI[r.market]?.[k];
          if (r.market === 'ou' && [1.5, 2.5, 3.5].includes(Number(r.line)) && (k === 'OVER' || k === 'UNDER')) m = k[0] + Number(r.line);
          if (m && valida(v) && !fermi.has(k)) e.o[m] = v;
        }
      }
      if (Object.keys(e.o).length) eventi.set(chiave, e);
    }
    return eventi;
  };

  // ---------------------------------------------------------------- rete: app Android o browser
  const attese = {}; let giro = 0;
  globalThis.__ponte = (id, stato, limite, resto) => { attese[id]?.({ stato, limite, resto, corpo: globalThis.Ponte.corpo(id) }); delete attese[id]; };
  const nativa = () => typeof globalThis.Ponte?.haChiave === 'function';      // app Android: chiave cifrata nel telefono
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
      : 'Il browser non riesce a leggere il servizio delle quote. Usa l\'app Android Giornata 1.3.';
    return `Il servizio delle quote ha risposto con un errore (${stato}).`;
  };
  const scarica = async (chiave, libro, fine, ids = [], ora = Date.now()) => {
    const eventi = new Map(), info = { limite: null, resto: null, parziale: false }; let dopo = '', conLinee = true;
    for (let n = 0; ;) {
      const q = new URLSearchParams({ sport: 'calcio', bookmakers: libro, market: '1x2,dc,btts,ou', period: 'full_time', scope: 'match', content: 'match',
        commence_from: new Date(ora).toISOString(), commence_to: new Date(fine).toISOString(), limit: '5000', after: dopo });
      if (ids.length) q.set('event_id', ids.join(','));
      if (conLinee) q.set('line', 'none,1.5,2.5,3.5');
      let r; try { r = await chiedi(q.toString(), chiave); } catch { r = { stato: 0, corpo: '' }; }
      info.limite = Number(r.limite) || info.limite; if (r.resto !== null && r.resto !== '' && r.resto !== undefined) info.resto = Number(r.resto);
      if (r.stato === 400 && conLinee) { conLinee = false; continue; }       // filtro sulle linee non accettato
      let d = null; try { d = JSON.parse(r.corpo); } catch { /* sotto */ }
      if (r.stato !== 200 || !d || !Array.isArray(d.odds)) {
        if (n) { info.parziale = true; break; }
        throw new Error(errore(r.stato === 200 ? 502 : r.stato, r.corpo || ''));
      }
      leggi(d.odds, libro, eventi); dopo = d.next_after || '';
      if (!dopo) break;
      if (++n >= PAGINE) { info.parziale = true; break; }
    }
    return { ...info, eventi: [...eventi.values()] };
  };

  // ---------------------------------------------------------------- memoria e pagina
  const M = { get: k => { try { return localStorage.getItem(k); } catch { return null; } },
    set: (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* piena o vietata */ } } };
  let stato = (() => { try { return JSON.parse(M.get('quote')) || {}; } catch { return {}; } })(), corsa = null, messaggio = '', partite = [];
  if (!stato.libri) stato = { libri: {} };                                  // salvate da una versione precedente
  let libro = M.get('libro') in LIBRI ? M.get('libro') : 'snai';
  const haChiave = () => nativa() ? globalThis.Ponte.haChiave() : !!M.get('chiaveQuote');
  const dati = () => stato.libri[libro];
  // Il piano gratuito ha 500 richieste al mese: piu' il piano e' grande, piu' spesso si aggiorna.
  const minuti = () => stato.limite >= 100000 ? 1 : stato.limite >= 10000 ? 3 : 15;
  const ora = t => new Date(t).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
  const giorno = t => new Date(t).toLocaleDateString('it-IT', { weekday: 'short', day: 'numeric', month: 'short' });
  const numero = v => v.toFixed(2).replace('.', ',');
  const leggiPartita = el => ({ h: el.dataset.h.split('|'), a: el.dataset.o.split('|'), t: Date.parse(el.dataset.d), k: !!el.dataset.k });
  const iniziata = p => p.k && p.t < Date.now();

  // Tutte le partite della pagina: dicono fino a che giorno chiedere le quote e quali restano senza.
  const elenco = async () => {
    try {
      const r = await fetch('c/TUTTE.html', { cache: 'no-cache' }); if (!r.ok) return;
      partite = [...new DOMParser().parseFromString(await r.text(), 'text/html').querySelectorAll('[data-h]')].map(leggiPartita);
    } catch { /* senza rete resta l'elenco di prima */ }
  };
  const fine = () => {
    const adesso = Date.now(); if (!partite.length) return adesso + GIORNI * 864e5;
    return Math.min(Math.max(adesso + 864e5, ...partite.map(p => p.t + (p.k ? 6 * 36e5 : 3 * 864e5))), adesso + 30 * 864e5);
  };

  const mie = () => partite.filter(p => !iniziata(p));
  const quota = p => trova(p.h, p.a, p.t, p.k, dati().eventi);

  const applica = (box = document) => {
    const d = haChiave() ? dati() : null;
    for (const el of box.querySelectorAll('[data-h]')) {
      el.querySelectorAll('.q:not(.b)').forEach(x => x.remove()); el.querySelectorAll('.b').forEach(x => { x.hidden = false; });
      const riga = el.querySelector('dd.qs'); if (riga) riga.hidden = riga.previousElementSibling.hidden = !d;
      if (!d) continue;
      const p = leggiPartita(el), e = iniziata(p) ? null : quota(p);
      if (e) {
        el.querySelectorAll('.b').forEach(x => { x.hidden = true; });       // mai due bookmaker mescolati
        for (const x of el.querySelectorAll('[data-m]')) {
          const v = e.o[x.dataset.m]; if (!v) continue;
          const s = document.createElement('small'); s.className = 'q'; s.textContent = numero(v); s.setAttribute('aria-label', `quota ${LIBRI[libro]} ${numero(v)}`); x.append(s);
        }
      }
      if (riga) {
        riga.previousElementSibling.textContent = LIBRI[libro];
        riga.textContent = e ? `aggiornate alle ${ora(d.quando)}` + (Math.abs(e.t - p.t) > 18e5 ? `, partita ${giorno(e.t)} alle ${ora(e.t)}` : '')
          : iniziata(p) ? 'partita iniziata' : `partita non trovata su ${LIBRI[libro]}`;
      }
    }
  };
  const mostra = () => {
    const b = document.getElementById('quote'), p = document.getElementById('statoquote'), chiave = haChiave(), d = dati(); if (!b) return;
    b.classList.toggle('on', chiave && !!d && !messaggio);
    document.getElementById('conchiave').hidden = !chiave; document.getElementById('senzachiave').hidden = chiave;
    document.getElementById('libro').innerHTML = Object.entries(LIBRI).map(([k, n]) => `<option value="${k}"${k === libro ? ' selected' : ''}>${n}</option>`).join('');
    const tutte = mie(), senza = d ? tutte.filter(x => !quota(x)) : [];
    p.textContent = corsa ? 'Aggiorno le quote...' : messaggio || (!chiave ? '' : !d ? 'Nessuna quota scaricata.'
      : (d.eventi.length ? `Aggiornate alle ${ora(d.quando)}. ` + (tutte.length ? `Quote ${LIBRI[libro]} per ${tutte.length - senza.length} partite su ${tutte.length}.` : '')
        : `${LIBRI[libro]} non ha quote in questo momento: scegline un altro qui sotto.`)
        + (d.parziale ? ' La risposta era incompleta: tocca Aggiorna ora.' : '')
        + (Number.isFinite(stato.resto) ? ` Ti restano ${stato.resto} richieste questo mese.` : ''));
    const box = document.getElementById('mancanti'); if (!box) return;
    box.hidden = !chiave || !d || !d.eventi.length || !senza.length; if (box.hidden) return;
    box.querySelector('summary').textContent = `Partite senza quota ${LIBRI[libro]}: ${senza.length}`;
    box.querySelector('ul').replaceChildren(...senza.map(x => {
      const li = document.createElement('li'), v = vicina(x.h, x.a, x.t, x.k, d.eventi);
      li.textContent = `${x.h[0]} - ${x.a[0]}, ${giorno(x.t)}` + (v ? `. Simile su ${LIBRI[libro]}: ${v.h} - ${v.a}, ${giorno(v.t)}` : ''); return li;
    }));
  };
  // Ogni 3 ore, o se manca qualche partita nuova, legge tutto il listino del bookmaker (di solito 1 o 2
  // richieste). Nel mezzo chiede solo le partite gia' riconosciute: una richiesta e pochi dati.
  const aggiorna = (tutto = false) => corsa ||= (async () => {
    const quale = libro; mostra();
    try {
      await elenco();
      const prima = dati(), trovate = prima ? mie().map(quota) : [], senza = trovate.filter(e => !e).length;
      const ids = tutto || !prima || prima.parziale || Date.now() - prima.tutte > 3 * 36e5 || senza > prima.senza ? [] : [...new Set(trovate.map(e => e?.id).filter(Boolean))];
      const r = await scarica(nativa() ? '' : M.get('chiaveQuote'), quale, fine(), ids), nuovo = { quando: Date.now(), tutte: Date.now(), eventi: r.eventi, parziale: r.parziale };
      if (ids.length) { nuovo.tutte = r.eventi.length ? prima.tutte : 0; nuovo.eventi = [...prima.eventi.filter(e => !ids.includes(e.id)), ...r.eventi]; }
      stato.limite = r.limite ?? stato.limite; stato.resto = r.resto ?? undefined; stato.libri[quale] = nuovo;
      nuovo.senza = mie().filter(p => !trova(p.h, p.a, p.t, p.k, nuovo.eventi)).length;
      messaggio = ''; M.set('quote', JSON.stringify(stato));
    } catch (e) { messaggio = e.message; stato.provato = Date.now(); }
    finally { corsa = null; applica(); mostra(); if (quale !== libro) controlla(); }
  })();
  const controlla = () => {
    if (document.hidden || !haChiave() || corsa) return;
    if (dati() && Number.isFinite(stato.resto) && stato.resto <= 20) return;           // ultime 20: solo a mano
    if (Date.now() - Math.max(dati()?.quando || 0, stato.provato || 0) >= minuti() * 6e4) aggiorna();
  };
  const avvia = () => {
    const d = document.getElementById('pannello'), i = document.getElementById('chiave'), su = (id, f) => document.getElementById(id).addEventListener('click', f);
    if (nativa()) {                                                          // la chiave la chiede l'app, non la pagina
      const vecchia = M.get('chiaveQuote'); if (vecchia) { globalThis.Ponte.importa(vecchia); M.set('chiaveQuote', null); }
      document.getElementById('campochiave').hidden = true; document.querySelector('#senzachiave .si').textContent = 'Inserisci la chiave';
      document.getElementById('incolla').textContent = 'Tocca il pulsante e incollala: il telefono la conserva cifrata.';
      globalThis.__chiave = salvata => { if (salvata) { messaggio = ''; aggiorna(); } else mostra(); };
    }
    document.getElementById('libro').addEventListener('change', e => { libro = e.target.value; M.set('libro', libro); messaggio = ''; stato.provato = 0; applica(); mostra(); controlla(); });
    su('quote', () => { mostra(); d.showModal(); }); su('chiudi', () => d.close());
    document.getElementById('senzachiave').addEventListener('submit', e => {
      e.preventDefault(); if (nativa()) { globalThis.Ponte.inserisci(); return; }
      const v = i.value.trim(); if (!v) return;
      if (!/^[\w.-]{10,200}$/.test(v)) { messaggio = 'Questa non sembra una chiave: copiala per intero, senza spazi.'; mostra(); return; }
      M.set('chiaveQuote', v); i.value = ''; messaggio = ''; aggiorna();
    });
    su('adesso', () => aggiorna(!!dati()?.senza));
    su('togli', () => { if (nativa()) globalThis.Ponte.togli(); M.set('chiaveQuote', null); M.set('quote', null); stato = { libri: {} }; messaggio = ''; applica(); mostra(); });
    if (globalThis.Ponte || haChiave()) {                                    // per chi usa le quote il pulsante sta in alto
      const b = document.getElementById('quote'); b.textContent = 'Quote'; document.querySelector('nav div').append(b);
    }
    if (nativa() && !haChiave() && !M.get('chiesta')) {                       // primo avvio dell'app: chiede la chiave una volta sola
      M.set('chiesta', '1'); setTimeout(() => globalThis.Ponte.inserisci(), 700);
    }
    document.addEventListener('visibilitychange', controlla); setInterval(controlla, 3e4); mostra(); controlla(); elenco().then(mostra);
  };
  return { applica, avvia, trova, vicina, leggi, simili, scarica };
})();
globalThis.Quote = Quote;      // la pagina la chiama ogni volta che cambia campionato
if (typeof document !== 'undefined' && document.getElementById('pannello')) Quote.avvia();
if (typeof module !== 'undefined') module.exports = Quote;
