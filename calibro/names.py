"""Nomi delle squadre.

Ogni provider scrive i nomi a modo suo. Il nome "ufficiale" dell'app e' quello di
football-data.co.uk (lo stesso stile delle colonne B365H/B365D/B365A). Gli altri
passano da una tabella esplicita: niente somiglianze "a occhio" e nessun numero
tolto dal nome. Un nome non riconosciuto resta None e finisce nel registro.
"""
from __future__ import annotations

import re
import unicodedata

def _l(country: str, name: str, **extra) -> dict:
    return {"country": country, "name": name, **extra}


# Chiavi: up = serie superiore, of/ds/fdorg = codici delle altre fonti, en = nome del
# paese nei file "extra" di football-data.co.uk (un solo file con tutte le stagioni).
LEAGUES = {
    "I1": _l("Italia", "Serie A", fdorg="SA", of="it.1", ds="serie-a", tz="Europe/Rome"),
    "I2": _l("Italia", "Serie B", up="I1"),
    "E0": _l("Inghilterra", "Premier League", fdorg="PL", of="en.1", ds="premier-league", tz="Europe/London"),
    "E1": _l("Inghilterra", "Championship", up="E0", fdorg="ELC", of="en.2", tz="Europe/London"),
    "E2": _l("Inghilterra", "League One", up="E1"),
    "E3": _l("Inghilterra", "League Two", up="E2"),
    "EC": _l("Inghilterra", "National League", up="E3"),
    "SP1": _l("Spagna", "La Liga", fdorg="PD", of="es.1", ds="la-liga", tz="Europe/Madrid"),
    "SP2": _l("Spagna", "Segunda División", up="SP1"),
    "D1": _l("Germania", "Bundesliga", fdorg="BL1", of="de.1", ds="bundesliga", tz="Europe/Berlin"),
    "D2": _l("Germania", "2. Bundesliga", up="D1"),
    "F1": _l("Francia", "Ligue 1", fdorg="FL1", of="fr.1", ds="ligue-1", tz="Europe/Paris"),
    "F2": _l("Francia", "Ligue 2", up="F1"),
    "ARG": _l("Argentina", "Primera División", en="Argentina"),
    "AUT": _l("Austria", "Bundesliga", en="Austria"),
    "B1": _l("Belgio", "Pro League"),
    "BRA": _l("Brasile", "Série A", en="Brazil", fdorg="BSA"),
    "CHN": _l("Cina", "Super League", en="China"),
    "DNK": _l("Danimarca", "Superliga", en="Denmark"),
    "FIN": _l("Finlandia", "Veikkausliiga", en="Finland"),
    "JPN": _l("Giappone", "J1 League", en="Japan"),
    "G1": _l("Grecia", "Super League"),
    "IRL": _l("Irlanda", "Premier Division", en="Ireland"),
    "MEX": _l("Messico", "Liga MX", en="Mexico"),
    "NOR": _l("Norvegia", "Eliteserien", en="Norway"),
    "N1": _l("Paesi Bassi", "Eredivisie", fdorg="DED", of="nl.1", tz="Europe/Amsterdam"),
    "POL": _l("Polonia", "Ekstraklasa", en="Poland"),
    "P1": _l("Portogallo", "Primeira Liga", fdorg="PPL", of="pt.1", tz="Europe/Lisbon"),
    "ROU": _l("Romania", "Superliga", en="Romania"),
    "RUS": _l("Russia", "Premier League", en="Russia"),
    "SC0": _l("Scozia", "Premiership"),
    "SC1": _l("Scozia", "Championship", up="SC0"),
    "SC2": _l("Scozia", "League One", up="SC1"),
    "SC3": _l("Scozia", "League Two", up="SC2"),
    "USA": _l("Stati Uniti", "MLS", en="USA"),
    "SWE": _l("Svezia", "Allsvenskan", en="Sweden"),
    "SWZ": _l("Svizzera", "Super League", en="Switzerland"),
    "T1": _l("Turchia", "Süper Lig"),
}
BIG5 = ("I1", "E0", "SP1", "D1", "F1")


def label(code: str) -> str:
    """Nome da mostrare, con il paese fuori dai campionati piu' noti."""
    lg = LEAGUES[code]
    return lg["name"] if code in BIG5 or lg["country"] == "Italia" else f"{lg['name']} ({lg['country']})"


# nome ufficiale -> altri modi in cui viene scritto
ALIASES: dict[str, dict[str, list[str]]] = {
    "I1": {
        "Atalanta": ["Atalanta BC"], "Benevento": ["Benevento Calcio"],
        "Bologna": ["Bologna FC 1909"], "Cagliari": ["Cagliari Calcio"],
        "Como": ["Como 1907"], "Cremonese": ["US Cremonese"],
        "Crotone": ["FC Crotone"], "Empoli": ["Empoli FC"],
        "Fiorentina": ["ACF Fiorentina"], "Frosinone": ["Frosinone Calcio"],
        "Genoa": ["Genoa CFC"], "Inter": ["FC Internazionale Milano", "Inter Milan", "Internazionale"],
        "Juventus": ["Juventus FC"], "Lazio": ["SS Lazio"], "Lecce": ["US Lecce"],
        "Milan": ["AC Milan"], "Monza": ["AC Monza"], "Napoli": ["SSC Napoli"],
        "Parma": ["Parma Calcio 1913"], "Pisa": ["AC Pisa 1909"], "Roma": ["AS Roma"],
        "Salernitana": ["US Salernitana 1919"], "Sampdoria": ["UC Sampdoria"],
        "Sassuolo": ["US Sassuolo Calcio"], "Spezia": ["Spezia Calcio"],
        "Torino": ["Torino FC"], "Udinese": ["Udinese Calcio"],
        "Venezia": ["Venezia FC"], "Verona": ["Hellas Verona FC", "Hellas Verona"],
    },
    "E0": {
        "Arsenal": ["Arsenal FC"], "Aston Villa": ["Aston Villa FC"],
        "Bournemouth": ["AFC Bournemouth"], "Brentford": ["Brentford FC"],
        "Brighton": ["Brighton & Hove Albion FC"], "Burnley": ["Burnley FC"],
        "Chelsea": ["Chelsea FC"], "Coventry": ["Coventry City FC"],
        "Crystal Palace": ["Crystal Palace FC"], "Everton": ["Everton FC"],
        "Fulham": ["Fulham FC"], "Hull": ["Hull City AFC"], "Ipswich": ["Ipswich Town FC"],
        "Leeds": ["Leeds United FC"], "Leicester": ["Leicester City FC"],
        "Liverpool": ["Liverpool FC"], "Luton": ["Luton Town FC"],
        "Man City": ["Manchester City FC"], "Man United": ["Manchester United FC"],
        "Newcastle": ["Newcastle United FC"], "Norwich": ["Norwich City FC"],
        "Nott'm Forest": ["Nottingham Forest FC"], "Sheffield United": ["Sheffield United FC"],
        "Southampton": ["Southampton FC"], "Sunderland": ["Sunderland AFC"],
        "Tottenham": ["Tottenham Hotspur FC"], "Watford": ["Watford FC"],
        "West Brom": ["West Bromwich Albion FC"], "West Ham": ["West Ham United FC"],
        "Wolves": ["Wolverhampton Wanderers FC"],
    },
    "SP1": {
        "Alaves": ["Deportivo Alavés"], "Almeria": ["UD Almería"],
        "Ath Bilbao": ["Athletic Club"], "Ath Madrid": ["Club Atlético de Madrid", "Atlético Madrid"],
        "Barcelona": ["FC Barcelona"], "Betis": ["Real Betis Balompié", "Real Betis"],
        "Cadiz": ["Cádiz CF"], "Celta": ["RC Celta de Vigo", "Celta de Vigo"],
        "Eibar": ["SD Eibar"], "Elche": ["Elche CF"],
        "Espanol": ["RCD Espanyol de Barcelona", "Espanyol"], "Getafe": ["Getafe CF"],
        "Girona": ["Girona FC"], "Granada": ["Granada CF"], "Huesca": ["SD Huesca"],
        "La Coruna": ["RC Deportivo La Coruña", "RC Deportivo de La Coruña", "Deportivo La Coruña"],
        "Las Palmas": ["UD Las Palmas"], "Leganes": ["CD Leganés"],
        "Levante": ["Levante UD"], "Malaga": ["Málaga CF"], "Mallorca": ["RCD Mallorca"],
        "Osasuna": ["CA Osasuna"], "Oviedo": ["Real Oviedo"],
        "Real Madrid": ["Real Madrid CF"],
        "Santander": ["Real Racing Club de Santander", "Real Racing Club", "Racing Santander"],
        "Sevilla": ["Sevilla FC"], "Sociedad": ["Real Sociedad de Fútbol", "Real Sociedad"],
        "Valencia": ["Valencia CF"], "Valladolid": ["Real Valladolid CF"],
        "Vallecano": ["Rayo Vallecano de Madrid", "Rayo Vallecano"],
        "Villarreal": ["Villarreal CF"],
    },
    "D1": {
        "Augsburg": ["FC Augsburg"], "Bayern Munich": ["FC Bayern München"],
        "Bielefeld": ["Arminia Bielefeld", "DSC Arminia Bielefeld"],
        "Bochum": ["VfL Bochum 1848"], "Darmstadt": ["SV Darmstadt 98"],
        "Dortmund": ["Borussia Dortmund"], "Ein Frankfurt": ["Eintracht Frankfurt"],
        "Elversberg": ["SV 07 Elversberg", "SV Elversberg"], "FC Koln": ["1. FC Köln"],
        "Freiburg": ["SC Freiburg"], "Greuther Furth": ["SpVgg Greuther Fürth 1903", "SpVgg Greuther Fürth"],
        "Hamburg": ["Hamburger SV"], "Heidenheim": ["1. FC Heidenheim 1846"],
        "Hertha": ["Hertha BSC"], "Hoffenheim": ["TSG 1899 Hoffenheim"],
        "Holstein Kiel": [], "Leverkusen": ["Bayer 04 Leverkusen"],
        "M'gladbach": ["Borussia Mönchengladbach"], "Mainz": ["1. FSV Mainz 05"],
        "Paderborn": ["SC Paderborn 07"], "RB Leipzig": [], "Schalke 04": ["FC Schalke 04"],
        "St Pauli": ["FC St. Pauli 1910", "FC St. Pauli"], "Stuttgart": ["VfB Stuttgart"],
        "Union Berlin": ["1. FC Union Berlin"], "Werder Bremen": ["SV Werder Bremen"],
        "Wolfsburg": ["VfL Wolfsburg"],
    },
    "F1": {
        "Ajaccio": ["AC Ajaccio"], "Angers": ["Angers SCO"], "Auxerre": ["AJ Auxerre"],
        "Bordeaux": ["Girondins Bordeaux", "FC Girondins de Bordeaux"],
        "Brest": ["Stade Brestois 29"], "Clermont": ["Clermont Foot 63"],
        "Dijon": ["Dijon FCO"], "Le Havre": ["Le Havre AC"], "Le Mans": ["Le Mans FC"],
        "Lens": ["RC Lens", "Racing Club de Lens"], "Lille": ["Lille OSC"],
        "Lorient": ["FC Lorient"], "Lyon": ["Olympique Lyonnais"],
        "Marseille": ["Olympique Marseille", "Olympique de Marseille"], "Metz": ["FC Metz"],
        "Monaco": ["AS Monaco", "AS Monaco FC"], "Montpellier": ["Montpellier HSC"],
        "Nantes": ["FC Nantes"], "Nice": ["OGC Nice"], "Nimes": ["Nîmes Olympique"],
        "Paris FC": [], "Paris SG": ["Paris Saint-Germain", "Paris Saint-Germain FC"],
        "Reims": ["Stade de Reims"], "Rennes": ["Stade Rennais", "Stade Rennais FC 1901"],
        "St Etienne": ["AS Saint-Étienne"], "Strasbourg": ["RC Strasbourg", "RC Strasbourg Alsace"],
        "Toulouse": ["Toulouse FC"], "Troyes": ["ES Troyes AC", "ESTAC Troyes"],
    },
}


# Nomi italiani: servono solo ad abbinare le quote dei bookmaker italiani.
ITALIAN = {
    "Bayern Munich": ["Bayern Monaco", "Bayern"], "FC Koln": ["Colonia", "Koeln"], "Stuttgart": ["Stoccarda"],
    "Freiburg": ["Friburgo"], "Mainz": ["Magonza"], "Hamburg": ["Amburgo", "HSV"],
    "Werder Bremen": ["Werder Brema", "Werder", "Brema"], "RB Leipzig": ["Lipsia", "RB Lipsia", "RasenBallsport Lipsia"],
    "Ein Frankfurt": ["Eintracht Francoforte", "Francoforte"], "Augsburg": ["Augusta"], "Union Berlin": ["Union Berlino"],
    "M'gladbach": ["Borussia M'gladbach", "Borussia Mgladbach", "Borussia Monchengladbach", "Monchengladbach", "Borussia MG"],
    "Hertha": ["Hertha Berlino"], "Nurnberg": ["Norimberga"], "Hannover": ["Hannover 96"], "Dusseldorf": ["Fortuna Dusseldorf"],
    "Barcelona": ["Barcellona"], "Sevilla": ["Siviglia"], "Ath Bilbao": ["Athletic Bilbao", "Bilbao"],
    "Ath Madrid": ["Atletico Madrid", "Atletico M."], "Mallorca": ["Maiorca"], "Celta": ["Celta Vigo"],
    "Lyon": ["Lione", "Olympique Lione"], "Marseille": ["Marsiglia", "Olympique Marsiglia"], "Nice": ["Nizza"],
    "Strasbourg": ["Strasburgo"], "Paris SG": ["PSG"], "Lille": ["Lilla", "LOSC", "LOSC Lille"], "Toulouse": ["Tolosa"],
    "Wolves": ["Wolverhampton"], "Sp Lisbon": ["Sporting Lisbona", "Sporting CP", "Sporting", "S. Lisbona"],
    "Sp Braga": ["Sporting Braga", "Braga"], "Guimaraes": ["Vitoria Guimaraes", "Vitoria SC"],
    "Club Brugge": ["Bruges", "Club Bruges"], "St. Gilloise": ["Union Saint-Gilloise", "Union St. Gilloise"],
    "Olympiakos": ["Olympiacos", "Olympiakos Pireo"], "AEK": ["AEK Atene"], "PAOK": ["PAOK Salonicco"],
    "PSV Eindhoven": ["PSV"], "Verona": ["Hellas Verona"], "Sheffield Weds": ["Sheffield Wednesday", "Sheffield Wed"],
    "QPR": ["Queens Park Rangers"], "West Brom": ["West Bromwich", "WBA"], "Peterboro": ["Peterborough"],
    "Bristol Rvs": ["Bristol Rovers"], "Preston": ["Preston North End"], "Milton Keynes Dons": ["MK Dons"],
    "Buyuksehyr": ["Istanbul Basaksehir", "Basaksehir"], "Tottenham": ["Spurs"], "Leverkusen": ["Bayer Leverkusen"],
    "Vallecano": ["Rayo"], "La Coruna": ["Deportivo La Coruna", "Dep. La Coruna", "Deportivo"], "Santander": ["Racing"],
    "Betis": ["Betis Siviglia"], "Dortmund": ["Borussia D."], "Estrela": ["Estrela Amadora"], "AVS": ["AVS Futebol SAD"],
    "Nijmegen": ["NEC", "NEC Nijmegen"], "AZ Alkmaar": ["AZ"], "For Sittard": ["Fortuna Sittard"], "Zwolle": ["PEC Zwolle"],
    "Den Haag": ["ADO Den Haag"], "Waalwijk": ["RKC Waalwijk", "RKC"], "Go Ahead Eagles": ["Go Ahead", "G.A. Eagles"],
    "Groningen": ["Groninga"], "Sparta Rotterdam": ["Sparta"], "Nacional": ["Nacional Madeira"],
    "Nott'm Forest": ["Nottingham"], "Greuther Furth": ["Greuther Fuerth"],
    "Copenhagen": ["Copenaghen"], "FC Copenhagen": ["Copenaghen", "FC Copenaghen"],
}


def every_name(league: str, official: str, learned: dict[str, str] | None = None) -> list[str]:
    """Tutti i modi conosciuti di scrivere una squadra, senza doppioni."""
    found = [official, *ALIASES.get(league, {}).get(official, ()), *ITALIAN.get(official, ()),
             *(raw for raw, team in (learned or {}).items() if team == official)]
    return list({key(n): n for n in reversed(found)}.values())[::-1]


def key(name: str) -> str:
    """Forma di confronto: minuscole, senza accenti e punteggiatura. I numeri restano."""
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    s = s.lower().replace("&", " and ").replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


_INDEX: dict[str, dict[str, str]] = {}
for _lg, _teams in ALIASES.items():
    _INDEX[_lg] = {}
    for _official, _others in _teams.items():
        for _n in (_official, *_others):
            _k = key(_n)
            if _INDEX[_lg].get(_k, _official) != _official:
                raise ValueError(f"Alias ambiguo in {_lg}: {_n}")
            _INDEX[_lg][_k] = _official


def resolve(league: str, name: str, known: set[str] | None = None,
            learned: dict[str, str] | None = None) -> str | None:
    """Nome ufficiale, oppure None se non c'e' una corrispondenza certa.

    ``known``: squadre gia' presenti nei risultati di football-data.co.uk (serve per
    le neopromosse non ancora in tabella, se il nome coincide esattamente).
    ``learned``: corrispondenze ricavate dai risultati (vedi ``learn``).
    """
    k = key(name)
    hit = _INDEX.get(league, {}).get(k) or (learned or {}).get(k)
    if hit:
        return hit
    same = [t for t in known or () if key(t) == k]
    return same[0] if len(same) == 1 else None


def learn(official: list[tuple], other: list[tuple]) -> dict[str, str]:
    """Abbina i nomi di due fonti confrontando le PARTITE, non le parole.

    Ogni elemento e' (giorno, casa, ospite, gol casa, gol ospite), con il giorno come
    numero intero. Due squadre sono la stessa se le loro partite coincidono per data
    (tolleranza un giorno), campo e risultato. Serve un vantaggio netto sul secondo
    candidato e almeno 4 partite uguali, altrimenti il nome resta non riconosciuto.
    """
    index: dict[tuple, list[tuple]] = {}
    for d, h, a, x, y in official:
        for shift in (-1, 0, 1):
            index.setdefault((d + shift, x, y), []).append((h, a))
    votes: dict[str, dict[str, float]] = {}
    for d, h, a, x, y in other:
        pairs = index.get((d, x, y), ())
        for side, name in ((0, h), (1, a)):
            box = votes.setdefault(name, {})
            for t in {p[side] for p in pairs}:
                box[t] = box.get(t, 0) + 1
    out: dict[str, str] = {}
    for name, box in votes.items():
        top = sorted(box.items(), key=lambda kv: -kv[1])[:2]
        if top and top[0][1] >= 4 and (len(top) == 1 or top[0][1] >= 1.6 * top[1][1]):
            out[key(name)] = top[0][0]
    twice = {t for t in out.values() if list(out.values()).count(t) > 1}
    return {k: t for k, t in out.items() if t not in twice}
