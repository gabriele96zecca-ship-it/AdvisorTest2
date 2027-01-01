# Calibroadvicebet - Prossima giornata

Prende le prossime partite di **38 campionati** e calcola la percentuale di 1, X, 2, 1X, X2, 12, GG, NG, Over/Under 0.5-4.5 e dei risultati esatti. Il campionato si sceglie da un menù a tendina; la voce "Tutte le partite" le elenca insieme in ordine di orario.

| Codici | Campionati |
|---|---|
| I1 I2 | Italia: Serie A, Serie B |
| E0 E1 E2 E3 EC | Inghilterra: Premier League, Championship, League One, League Two, National League |
| SP1 SP2, D1 D2, F1 F2 | Spagna, Germania, Francia: prima e seconda divisione |
| N1 P1 B1 T1 G1 AUT SWZ | Paesi Bassi, Portogallo, Belgio, Turchia, Grecia, Austria, Svizzera |
| SC0 SC1 SC2 SC3 IRL | Scozia (4 serie), Irlanda |
| DNK SWE NOR FIN POL ROU RUS | Danimarca, Svezia, Norvegia, Finlandia, Polonia, Romania, Russia |
| ARG BRA MEX USA CHN JPN | Argentina, Brasile, Messico, Stati Uniti, Cina, Giappone |

Coppe e nazionali non ci sono: il modello confronta squadre dello stesso campionato e non saprebbe pesare un campionato contro un altro.

## Avvio (Windows)

1. Estrai lo zip in una cartella nuova. Non serve metterlo dentro la 9.3.
2. Doppio clic su `avvia.bat`. La prima volta installa i componenti e scarica i dati.
3. Il browser si apre da solo. I dati si aggiornano da soli all'apertura se hanno più di 6 ore.

A mano: `pip install -r requirements.txt` e poi `streamlit run app_giornata.py`.

La chiave API non serve. Con `FOOTBALL_API_KEY` nel file `.env` (parti da `.env.example`) gli orari diventano quelli ufficiali di football-data.org.

## Versione sempre online: app Android e Telegram

GitHub esegue il calcolo ogni 6 ore e pubblica una pagina che resta online anche a PC spento. È gratis con un repository **pubblico**: chiunque può vedere codice e pronostici, non le chiavi.

Si fa tutto dal browser, anche da telefono (dal sito, non dall'app GitHub):

1. Crea un repository **pubblico** e caricaci `Calibroadvicebet_Giornata.zip` così com'è, senza estrarlo.
2. **Settings > Pages > Source: GitHub Actions**.
3. **Add file > Create new file**, nome `.github/workflows/pronostici.yml`, incolla il contenuto del file omonimo che trovi qui dentro e salva con **Commit changes**.
4. GitHub estrae lo zip, calcola e pubblica. Dopo qualche minuto l'indirizzo è `https://NOMEUTENTE.github.io/REPOSITORY/`.
5. Aprilo con Chrome, menu con i tre puntini, **Aggiungi a schermata Home** (o **Installa app**).

Per aggiornare il programma in futuro basta caricare il nuovo zip: lo storico dei pronostici non viene toccato.

### Telegram (facoltativo)

1. Su Telegram apri **@BotFather**, manda `/newbot` e copia il token.
2. Su GitHub: **Settings > Secrets and variables > Actions > New repository secret**, nome `TELEGRAM_TOKEN`.
3. Scrivi `/start` al tuo bot, poi premi di nuovo **Run workflow**: il bot ti risponde con un codice.
4. Salva il codice come secondo segreto, `TELEGRAM_CHAT_ID`.

Ricevi un messaggio per campionato, una volta per giornata, fra le 8 e le 22 e nelle 30 ore prima della prima partita. Il pulsante "Pronostici" del bot apre la pagina dentro Telegram.

### Quote Bet365 (automatiche, senza chiavi)

Compaiono da sole sotto 1, X, 2 e Over/Under 2.5 appena football-data.co.uk le pubblica, di solito il venerdì e il martedì pomeriggio. Non sono in tempo reale. Doppia chance, GG/NG e altre linee non ci sono nella fonte, quindi restano senza quota.

### Schedina, combo e risultati esatti

**Crea una schedina** sta nel menù in alto e in cima a ogni campionato. Scegli campionato, quota totale, puntata e quante partite: l'app cerca la combinazione più probabile che arriva a quella quota, con le quote scaricate dal telefono (serve la chiave). Non gioca nulla.

- La probabilità viene dalle quote del bookmaker tolto il margine; non propone mai giocate contro una favorita netta (oltre 10 punti di probabilità sull'altra squadra, per le quote o per il modello) scarta gli esiti che il modello vede molto peggio delle quote (sotto l'85%) e tiene le giocate equilibrate: niente quote sotto 1,15 e nessuna molto più alta della media che serve. Con le percentuali del solo modello la schedina a quota 8 dichiarava il 15% e vinceva il 10%: per questo non si usano da sole.
- Prova su 11.406 partite reali dal 2008 al 2019 con quote 1X2 e Over/Under 2.5: 3.390 schedine a quota 8, dichiarato 10,4%, vinto 10,9%, tornati 89 € ogni 100 €. Con almeno 5 partite ne tornavano 73.
- **Quante partite: Tutte** mette nella schedina ogni partita del campionato scelto, in qualunque giorno e orario, purché abbia una quota e non sia iniziata; quelle rimaste fuori sono elencate. Prova su 948 giornate intere: dichiarato 6,0%, vinto 5,5%, tornati 54 € ogni 100 €.
- **Tipo di giocate, segni fissi**: solo 1, X e 2, mai la doppia chance. *Fissi normali e combo* mette almeno una combo (1 + Over, 2 + GG); le altre due voci tengono solo i normali o solo le combo. Prova coi fissi normali, quota 8 e almeno 3 partite, 2.221 schedine: dichiarato 10,2%, vinto 11,1%.
- **Tipo di giocate, solo risultati esatti**: la probabilità viene dalle quote dei risultati esatti (Eurobet e Sportium). Ognuno paga in genere 6 o più, quindi con tre partite si parte da una quota intorno a 200: se hai chiesto meno, l'app lo scrive. Per quote basse scegli *Almeno 1* o *Almeno 2*. Il pareggio non viene proposto se la favorita vince almeno una volta su due. Prova su 11.406 partite con le quote 1X2 e Under/Over (quelle dei risultati esatti del passato non ci sono): dichiarato 12,6%, uscito 12,2%.
- L'app non propone schedine con vincita oltre 50.000 €, perché i siti italiani non le accettano (D.M. 1 agosto 2022 n. 145). Se con quella puntata non ce n'è una che ci sta, dice quante partite scegliere o a quanto abbassare la puntata.
- **Salva schedina (PDF)**, sotto la schedina, crea un foglio A4 con partite, date, giocate, quote, bookmaker, probabilità, puntata e vincita. Il file si compone nel telefono e non passa dalla rete. Dal browser finisce nei Download; dall'app Android serve Giornata 1.4, che lo mette nei Download e permette di aprirlo o condividerlo (su Android 7, 8 e 9 chiede in quale cartella).
- In ogni scheda **Combo e risultati esatti** mostra probabilità e quota giusta (il punto di pareggio). Con le quote del bookmaker i numeri si ricalcolano e diventano più precisi.
- Con **Eurobet** (il bookmaker di partenza) arrivano anche le quote di combo e risultati esatti, e la schedina può usare le combo: si sceglie in **Tipo di giocate**. Eurobet però nel servizio non ha la doppia chance semplice (1X, X2, 12).
- **Sportium** ha la doppia chance e i risultati esatti, ma non le combo.
- Quello che manca al bookmaker scelto arriva da un altro, con il suo nome accanto: combo e risultati esatti da Eurobet, la doppia chance di Eurobet da Sportium. Le due serie di quote viaggiano nella stessa richiesta.
- Anche la schedina può mescolare: sulle giocate prese dall'altro bookmaker c'è scritto il nome, perché le quote sono indicative e il totale reale può cambiare. In **Tipo di giocate** si può chiedere almeno una combo, solo combo o solo semplici; con "le migliori" una combo entra solo se aiuta ad arrivare alla quota con più probabilità.
- **GoldBet** ha la doppia chance e le combo (1X2 + Under/Over, 1X2 + GG/NG, GG/NG + Under/Over), ma il 31/12/2026 solo per 8 partite.
- SNAI e Sisal hanno la doppia chance ma non combo e risultati esatti: in quel caso la quota si scrive a mano nella schedina. L'app chiede comunque le combo a tutti: se il servizio inizia a pubblicarle, compaiono da sole.
- Il servizio non documenta come sono scritti gli esiti delle combo. L'app riconosce le forme più comuni e tiene una quota solo se torna con le altre dello stesso bookmaker. Se qualcosa non viene riconosciuto, nel pannello **Quote** compare **Combo non riconosciute** con un esempio.

### Quote Eurobet, SNAI, Sisal, GoldBet e Sportium (facoltative, solo sul tuo telefono)

I bookmaker italiani non offrono un servizio pubblico per le quote. L'app usa odss-api.com, che raccoglie i bookmaker italiani, con una **chiave personale**:

1. Crea la chiave gratuita su https://odss-api.com/en/signup.
2. Copia la chiave e apri l'app Android Giornata: la finestra **Quote dei bookmaker** (**Quote SNAI** nella 1.3) compare da sola finché la chiave manca. Tocca **Incolla** e **Salva**; dopo non la chiede più. Nel browser invece tocca **Facoltativo: quote Eurobet e SNAI** in fondo alla pagina.

- Il piano gratuito ha 500 richieste al mese. La prima lettura, e poi una ogni 3 ore, scarica tutto il listino del bookmaker fino all'ultima partita in pagina (di solito 1 o 2 richieste); gli aggiornamenti nel mezzo chiedono solo le tue partite e ne usano una. Con la pagina aperta l'app aggiorna ogni 15 minuti (3 minuti da 10.000 richieste al mese, 1 minuto da 100.000); le ultime 20 restano per il pulsante **Aggiorna ora**.
- Il bookmaker si sceglie nel pannello **Quote**; quando ne scegli uno nuovo l'app scarica le sue quote, quindi consuma 1 o 2 richieste.
- Nell'app Android la chiave si incolla una volta in una finestra dell'app e viene cifrata con Android Keystore: nemmeno la pagina può leggerla.
- Non scrivere mai la chiave nel codice o nell'APK: chi ha il file la può estrarre.
- Chiave e quote restano nel telefono. **Non metterle nel repository**: la licenza gratuita permette l'uso personale, non di mostrare le quote ad altri.
- Se il browser non riesce a leggere il servizio, serve l'app Android Giornata, che lo contatta direttamente (sorgente in `android/`).
- Accanto a ogni partita ci sono giorno e ora. Finché il calendario pubblico non li conferma si legge "ora da confermare"; con le quote attive arrivano dal bookmaker e le partite si rimettono in ordine.
- Una quota compare solo se squadre e orario coincidono con certezza. Altrimenti la scheda scrive "partita non trovata" e il pannello **Quote** elenca tutte le partite rimaste senza quota.

### Da sapere

- `storico/pronostici.csv` conserva i pronostici scritti prima delle partite. Da lì esce il "Bilancio reale". Non cancellarlo.
- Se i risultati smettono di arrivare compare un avviso rosso e gli avvisi Telegram di quel campionato si fermano.
- Se tutte le fonti sono giù resta online la pagina precedente.
- GitHub sospende le esecuzioni programmate dopo 60 giorni senza modifiche al repository. Può succedere d'estate: ad agosto riattivale da **Actions > Pronostici > Enable workflow**.
- La riga `LEGHE` in `.github/workflows/pronostici.yml` decide per quali campionati arriva il messaggio Telegram. La pagina li mostra sempre tutti; per calcolarne solo alcuni aggiungi `CAMPIONATI: "I1,I2,E0"` accanto a `LEGHE`.

In alternativa `app_giornata.py` funziona anche su Streamlit Community Cloud, che però mette in pausa l'app dopo 12 ore senza visite.

## Da dove arrivano i dati

| Dato | Fonte | Chiave |
|---|---|---|
| Risultati, tiri in porta e quote Bet365 | football-data.co.uk | no |
| Risultati e tiri, se il primo non risponde | football-datasets su GitHub | no |
| Quote Bet365 del prossimo turno | football-data.co.uk, `fixtures.csv` | no |
| Calendario di Serie A, Premier, Championship, Liga, Bundesliga, Ligue 1, Eredivisie, Primeira Liga | openfootball (date provvisorie, segnate con *) | no |
| Prossime partite di tutti gli altri | football-data.co.uk, solo a ridosso del turno | no |
| Orari ufficiali | football-data.org | facoltativa |

Le quote del turno vengono pubblicate di solito il venerdì per il fine settimana e il martedì per gli infrasettimanali. Prima di allora l'app scrive "non ancora pubblicate".

## Come leggere un pronostico

- **Pronostico principale**: fra gli esiti sopra il 60%, quello più insolito rispetto alla media del campionato. Scegliere solo il più probabile darebbe quasi sempre Over 1.5.
- **Solidità stima** (`confidence`): 100 x accordo x (0,7 x stabilità + 0,3 x dati). Dice quanto regge la stima, non quanto è probabile vincere.
  - accordo = 1 meno la differenza massima fra Poisson e Monte Carlo su 1/X/2
  - stabilità = quota di 10.000 scenari in cui il segno favorito resta lo stesso
  - dati = partite recenti della squadra con meno storico, su 30
- **Edge** = probabilità del modello meno probabilità Bet365 senza margine.
- **EV** = probabilità del modello x quota - 1.
- **Value_Score** = punti di Edge x solidità, solo con Edge ed EV positivi. Senza quote vere questi campi restano vuoti.

## Quanto è preciso

Coefficienti scelti sulle stagioni dal 2021/22 al 2023/24, poi verificati su 4.258 partite dal 2024/25 a dicembre 2026:

| Misura | Solo gol | Con i tiri in porta |
|---|---|---|
| Errore complessivo (più basso è meglio) | 2,3490 | 2,3462 |
| Pronostico principale centrato | 73,1% | 73,9% |
| Segno secco 1X2 | 52,4% | 52,5% |
| Over/Under 2.5 | 57,4% | 57,2% |
| GG/NG | 55,5% | 55,8% |

Il guadagno dei tiri in porta è piccolo ma presente in tutte e tre le stagioni (99,7% di probabilità che non sia un caso). I tiri fuori non aiutano e non vengono usati.

Su 160 partite di Serie A 2026/27 le quote Bet365 sono state più precise del modello (errore 0,930 contro 0,946). Puntare 1 euro su ogni EV positivo avrebbe reso -11%. Un EV alto indica più spesso un errore del modello che un'occasione.

Gli altri campionati usano solo i gol, con coefficienti propri (`GOALS_ONLY`), a meno che nei file ci siano anche i tiri in porta. Verifica su 5.150 partite di 15 di loro: pronostico principale 71,7% (previsto 72,5%), segno secco 48,8%. Le seconde divisioni sono più equilibrate e più difficili. Su 18 campionati (National League, serie scozzesi minori e quasi tutti gli extraeuropei e nordici) non c'erano dati per la verifica: la pagina lo dice.

Chi scende dalla serie superiore parte da un po' sopra la media (`relegated`), chi sale da un po' sotto.

L'effetto stagione (`ridge_season`) è stato aggiunto dopo aver visto che nella Serie A 2026/27 si segna molto di più: sulle stagioni di taratura è neutro.

La forma delle ultime 10 partite viene calcolata e mostrata, ma pesa 0 sui numeri: nelle prove a 0,10, 0,15 e 0,30 non migliorava il risultato. Si riattiva con `form_weight` in `calibro/engine.py`.

Per rifare la verifica sui tuoi dati: `python strumenti/backtest.py`.

## Sicurezza dei dati

- Archivio proprio in `data/giornata.db`. `football.db` non viene mai aperto.
- Copia automatica prima di ogni aggiornamento in `data/backup` (ultime 10).
- Si aggiunge o si aggiorna, non si cancella. Una risposta vuota o un errore lasciano tutto com'era.
- Nella scheda **Stato dati** trovi conteggi per stagione e registro degli aggiornamenti.

## Test

`python -m unittest discover test`: 61 prove, senza Internet.

## File

- `app_giornata.py` interfaccia
- `calibro/engine.py` motore
- `calibro/sources.py` lettura dei provider
- `calibro/updater.py` aggiornamento sicuro
- `calibro/database.py` archivio
- `calibro/service.py` scelta della giornata e pronostici
- `calibro/names.py` nomi delle squadre
- `calibro/report.py` pagina dei pronostici
- `pubblica.py` calcolo eseguito da GitHub, con i passi descritti in `azione/action.yml`
- `calibro/sito.py` pagina installabile
- `web/quote.js` quote personali dei bookmaker
- `calibro/telegram.py` avvisi
- `calibro/archivio.py` registro dei pronostici e bilancio
- `strumenti/backtest.py` verifica sullo storico
