"""Nomi delle squadre.

Ogni provider scrive i nomi a modo suo. Il nome "ufficiale" dell'app e' quello di
football-data.co.uk (lo stesso stile delle colonne B365H/B365D/B365A). Gli altri
passano da una tabella esplicita: niente somiglianze "a occhio" e nessun numero
tolto dal nome. Un nome non riconosciuto resta None e finisce nel registro.
"""
from __future__ import annotations

import re
import unicodedata

LEAGUES = {
    "I1": {"name": "Serie A", "fdorg": "SA", "of": "it.1", "ds": "serie-a", "tz": "Europe/Rome"},
    "E0": {"name": "Premier League", "fdorg": "PL", "of": "en.1", "ds": "premier-league", "tz": "Europe/London"},
    "SP1": {"name": "La Liga", "fdorg": "PD", "of": "es.1", "ds": "la-liga", "tz": "Europe/Madrid"},
    "D1": {"name": "Bundesliga", "fdorg": "BL1", "of": "de.1", "ds": "bundesliga", "tz": "Europe/Berlin"},
    "F1": {"name": "Ligue 1", "fdorg": "FL1", "of": "fr.1", "ds": "ligue-1", "tz": "Europe/Paris"},
}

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


def resolve(league: str, name: str, known: set[str] | None = None) -> str | None:
    """Nome ufficiale, oppure None se non c'e' una corrispondenza certa.

    ``known``: squadre gia' presenti nei risultati di football-data.co.uk (serve per
    le neopromosse non ancora in tabella, se il nome coincide esattamente).
    """
    k = key(name)
    hit = _INDEX.get(league, {}).get(k)
    if hit:
        return hit
    same = [t for t in known or () if key(t) == k]
    return same[0] if len(same) == 1 else None
