// Salva la schedina in PDF. Il file si compone qui nel telefono, senza librerie e senza mandare nulla in rete.
// E' un PDF 1.4 minimo con i caratteri Helvetica che ogni lettore ha gia': tutto ASCII, quindi le posizioni sono quelle della stringa.
'use strict';
const SchedinaPdf = (() => {
  // Larghezza dei caratteri 32-255 (WinAnsi) in millesimi: serve per allineare a destra e andare a capo. Normale e grassetto.
  const PASSI = [191, 222, 238, 260, 278, 280, 333, 334, 350, 355, 365, 370, 389, 400, 469, 474, 500, 537, 556, 584, 611, 667, 722, 737, 778, 833, 834, 889, 944, 975, 1000, 1015];
  const LARGHI = ['449iirl066cj4644iiiiiiiiii44jjjivllmmlkom4glipmolomlkmlsllk444ei6iigii4ii11g1piiii6g4igmggg737j8i81i6uii6ul6u8k8811668iu6ug6s8gl46iiii3i6nbij6n6dj666ih466aiqqqkllllllumllll4444mmooooojommmmllkiiiiiirgiiii4444iiiiiiijkiiiigig',
    '46fiirm266cj4644iiiiiiiiii66jjjktmmmmlkom4imkpmolomlkmlsllk646ji6ikiki6kk44i4rkkkkci6kioiigc5cj8i84iguii6ul6u8k8844gg8iu6ui6s8gl46iiii5i6nbij6n6dj666ki466aiqqqkmmmmmmumllll4444mmooooojommmmllkiiiiiiriiiii4444kkkkkkkjkkkkkiki'].map(s => [...s].map(c => PASSI[parseInt(c, 36)]));
  const WIN = '€\u0081‚ƒ„…†‡ˆ‰Š‹Œ\u008dŽ\u008f\u0090‘’“”•–—˜™š›œ\u009džŸ', SIMILI = { ł: 'l', Ł: 'L', ı: 'i', đ: 'd', Đ: 'D', '\u2212': '-', '\u202f': ' ', '\u2009': ' ' };
  // Testo -> codici WinAnsi. Le lettere che non ci sono (ş, ğ, ć...) perdono il segno: meglio di un punto interrogativo.
  const codici = t => [...String(t).normalize('NFC')].map(c => {
    const n = c.codePointAt(0), w = WIN.indexOf(c); if (w >= 0) return 128 + w;
    if ((n >= 32 && n < 127) || (n >= 160 && n < 256)) return n;
    const s = SIMILI[c] || c.normalize('NFD')[0], m = s.codePointAt(0); return m >= 32 && m < 127 ? m : 63;
  });
  const largo = (t, corpo, grasso) => codici(t).reduce((s, n) => s + LARGHI[+!!grasso][n - 32], 0) * corpo / 1000;
  const acapo = (t, corpo, max) => {
    const righe = []; let r = '';
    for (const p of String(t).split(' ')) { if (r && largo(r + ' ' + p, corpo) > max) { righe.push(r); r = p; } else r = r ? r + ' ' + p : p; }
    return r ? [...righe, r] : righe;
  };

  const L = 595, H = 842, M = 40, VERDE = '.039 .361 .212', GIALLO = '1 .824 .122', NERO = '.05 .12 .09', GRIGIO = '.33 .42 .38', BIANCO = '1 1 1';
  const componi = f => {
    const pagine = ['']; let y = 0; const n = v => +v.toFixed(2);
    const disegna = s => { pagine[pagine.length - 1] += s + '\n'; };
    const rett = (x, su, w, h, c) => disegna(`${c} rg ${n(x)} ${n(H - su - h)} ${n(w)} ${n(h)} re f`);
    // x e' il bordo sinistro, oppure quello destro con destra = true; su e' la linea di base contata dall'alto
    const testo = (t, x, su, corpo, { grasso = false, colore = NERO, destra = false, max = 0 } = {}) => {
      if (max) while (corpo > 7 && largo(t, corpo, grasso) > max) corpo -= 0.5;      // nomi lunghi: si stringe il carattere, non si taglia
      const s = codici(t).map(c => c > 126 || c === 40 || c === 41 || c === 92 ? '\\' + c.toString(8).padStart(3, '0') : String.fromCharCode(c)).join('');
      disegna(`BT ${colore} rg /F${grasso ? 2 : 1} ${corpo} Tf ${n(destra ? x - largo(t, corpo, grasso) : x)} ${n(H - su)} Td (${s}) Tj ET`);
    };
    const spazio = h => { if (y + h > H - 72) { pagine.push(''); y = 44; } };

    rett(0, 0, L, 64, VERDE); testo('Schedina', M, 42, 28, { grasso: true, colore: BIANCO });
    testo('Calibroadvicebet Giornata', L - M, 29, 12, { colore: BIANCO, destra: true }); testo('Creata il ' + f.creata, L - M, 46, 12, { colore: BIANCO, destra: true });
    rett(M, 78, L - 2 * M, 64, GIALLO);
    const terzo = (L - 2 * M - 32) / 3;
    [['Quota totale', f.quota], ['Puntata', f.puntata], ['Vincita', f.vincita]].forEach(([k, v], i) => { testo(k, M + 16 + terzo * i, 97, 12); testo(v, M + 16 + terzo * i, 127, 25, { grasso: true, max: terzo - 8 }); });
    y = 148; const s = f.righe.length > 8 ? 0 : 1;      // tante partite: righe piu' fitte, cosi' un campionato intero sta in una pagina col riepilogo
    f.righe.forEach((r, i) => {
      spazio(50 + 8 * s); const destra = Math.max(largo(r.giocata, 15, true), largo(r.quota, 19, true), largo(r.libro, 11)), max = L - 2 * M - destra - 16;
      testo(`${i + 1}. ${r.quando}`, M, y + 13 + s, 11.5, { colore: GRIGIO, max }); testo(r.nome, M, y + 29 + 3 * s, 16, { grasso: true, max }); testo(r.sotto, M, y + 42.5 + 4.5 * s, 11.5, { colore: GRIGIO, max });
      testo(r.giocata, L - M, y + 14 + s, 15, { grasso: true, destra: true }); testo(r.quota, L - M, y + 31 + 3 * s, 19, { grasso: true, destra: true }); testo(r.libro, L - M, y + 42.5 + 4.5 * s, 11, { colore: GRIGIO, destra: true });
      y += 47 + 7 * s; rett(M, y, L - 2 * M, 0.8, '.82 .87 .84'); y += 3 + s;
    });
    y += 4 + 6 * s; spazio(f.voci.length * 20 + 6);
    const colonna = Math.max(...f.voci.map(([k]) => largo(k, 12.5))) + 18;
    for (const [k, v] of f.voci) { testo(k, M, y + 12, 12.5, { colore: GRIGIO }); for (const r of acapo(v, 12.5, L - 2 * M - colonna)) { testo(r, M + colonna, y + 12, 12.5); y += 18; } y += 2; }
    y += 6;
    for (const t of f.note) { const righe = acapo(t, 12, L - 2 * M); spazio(righe.length * 16 + 6); for (const r of righe) { testo(r, M, y + 12, 12, { colore: GRIGIO }); y += 16; } y += 6; }
    const quante = pagine.length;
    for (let i = 0; i < quante; i++) {
      const s = pagine[i]; pagine.push('');
      testo('Le quote cambiano: controllale prima di giocare. Promemoria, non è una ricevuta di gioco.', M, H - 40, 10.5, { colore: GRIGIO });
      testo('Il gioco è vietato ai minori di 18 anni e può causare dipendenza.', M, H - 26, 10.5, { colore: GRIGIO }); if (quante > 1) testo(`${i + 1} di ${quante}`, L - M, H - 26, 10.5, { colore: GRIGIO, destra: true });
      pagine[i] = s + pagine.pop();
    }

    // oggetti: 1 catalogo, 2 elenco pagine, 3-4 caratteri, 5 informazioni, poi pagina e contenuto a coppie
    const stringa = t => '(' + codici(t).map(c => c > 126 || c === 40 || c === 41 || c === 92 ? '\\' + c.toString(8).padStart(3, '0') : String.fromCharCode(c)).join('') + ')';
    const carattere = x => `<< /Type /Font /Subtype /Type1 /BaseFont /${x} /Encoding /WinAnsiEncoding >>`;
    const oggetti = ['<< /Type /Catalog /Pages 2 0 R /Lang (it) >>', `<< /Type /Pages /Count ${quante} /Kids [${pagine.map((_, i) => `${6 + 2 * i} 0 R`).join(' ')}] >>`, carattere('Helvetica'), carattere('Helvetica-Bold'),
      `<< /Title ${stringa(`Schedina a quota ${f.quota}`)} /Creator (Calibroadvicebet Giornata) >>`];
    pagine.forEach((s, i) => oggetti.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${L} ${H}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ${7 + 2 * i} 0 R >>`, `<< /Length ${s.length} >>\nstream\n${s}endstream`));
    let out = '%PDF-1.4\n'; const dove = oggetti.map((o, i) => { const p = out.length; out += `${i + 1} 0 obj\n${o}\nendobj\n`; return p; }), xref = out.length;
    return out + `xref\n0 ${oggetti.length + 1}\n0000000000 65535 f \n${dove.map(p => String(p).padStart(10, '0') + ' 00000 n \n').join('')}trailer\n<< /Size ${oggetti.length + 1} /Root 1 0 R /Info 5 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  };

  // Nell'app Android lo scrive l'app (dalla 1.4); nel browser e' un normale download. Risponde con quello che e' successo.
  const salva = (f, adesso = new Date()) => {
    const d = n => String(n).padStart(2, '0'), nome = `Schedina_${adesso.getFullYear()}-${d(adesso.getMonth() + 1)}-${d(adesso.getDate())}_${d(adesso.getHours())}-${d(adesso.getMinutes())}.pdf`, pdf = componi(f), P = globalThis.Ponte;
    if (P) { if (typeof P.salvaPdf !== 'function') return 'vecchia'; P.salvaPdf(nome, btoa(pdf)); return 'app'; }
    const u = URL.createObjectURL(new Blob([pdf], { type: 'application/pdf' })), a = document.createElement('a'); a.href = u; a.download = nome; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 60000); return 'browser';
  };
  return { componi, salva, largo, acapo };
})();
globalThis.SchedinaPdf = SchedinaPdf;
if (typeof module !== 'undefined') module.exports = SchedinaPdf;
