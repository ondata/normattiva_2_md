"""
Ricerca ufficiale di Normattiva (API OpenData, senza chiave).

L'ordine dei risultati è per pertinenza solo se la richiesta non contiene
orderType: è un comportamento osservato, non documentato. La risposta non ha un
punteggio, quindi il primo risultato va confermato prima di sceglierlo da solo.
"""

import re
import sys
from urllib.parse import unquote

import requests

from .constants import DEFAULT_TIMEOUT, VERSION

SEARCH_URL = (
    "https://api.normattiva.it/t/normattiva.api/bff-opendata/v1"
    "/api/v1/ricerca/semplice"
)

# Atti dello Stato con numerazione unica nell'anno: tipo, data e numero bastano per
# l'URN. Per gli altri (es. DECRETO ministeriale) serve l'autorità, che manca.
UNIQUE_NUMBERING_TYPES = (
    "LEGGE",
    "DECRETO-LEGGE",
    "DECRETO LEGISLATIVO",
    "DECRETO DEL PRESIDENTE DELLA REPUBBLICA",
)


def search_official(query, limit=5):
    """
    Cerca atti con la ricerca semplice di Normattiva.

    Args:
        query: testo da cercare
        limit: numero massimo di atti

    Returns:
        list: atti (dict dell'API) in ordine di pertinenza, vuota in caso di errore
    """
    try:
        response = requests.post(
            SEARCH_URL,
            headers={
                "User-Agent": f"Akoma2MD/{VERSION} (https://github.com/ondata/akoma2md)"
            },
            json={
                "testoRicerca": query,
                "paginazione": {"paginaCorrente": 1, "numeroElementiPerPagina": limit},
            },
            timeout=DEFAULT_TIMEOUT,
        )
        response.raise_for_status()
        return response.json().get("listaAtti") or []
    except (requests.exceptions.RequestException, ValueError) as e:
        print(f"⚠️  Ricerca Normattiva non riuscita: {e}", file=sys.stderr)
        return []


def act_url(act, article=None):
    """
    Costruisce l'URL normattiva.it di un atto trovato.

    Args:
        act: atto restituito da search_official
        article: numero di articolo da aggiungere come ~artN (es. "16bis")

    Returns:
        str: URL con URN, o con codice redazionale se l'URN non è ricostruibile
    """
    suffix = f"~art{article}" if article else ""
    if act["denominazioneAtto"] in UNIQUE_NUMBERING_TYPES:
        # "DECRETO-LEGGE" -> "decreto.legge"
        act_type = re.sub(r"[ -]", ".", act["denominazioneAtto"].lower())
        date = "{}-{:0>2}-{:0>2}".format(
            act["annoProvvedimento"],
            act["meseProvvedimento"],
            act["giornoProvvedimento"],
        )
        return (
            "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:"
            f"{act_type}:{date};{act['numeroProvvedimento']}{suffix}"
        )
    # ~artN non fa parte di questo URL: nel frammento lo legge solo la CLI
    return (
        "https://www.normattiva.it/atto/caricaDettaglioAtto?"
        f"atto.dataPubblicazioneGazzetta={act['dataGU']}"
        f"&atto.codiceRedazionale={act['codiceRedazionale']}"
        + (f"#{suffix}" if suffix else "")
    )


def cites_act(text, act):
    """
    Verifica se un testo o un URL cita gli estremi di un atto.

    Args:
        text: titolo o URL di una pagina
        act: atto restituito da search_official

    Returns:
        bool: True se contiene codice redazionale, numero/anno o data e numero
    """
    number = re.escape(act["numeroProvvedimento"])
    year = act["annoProvvedimento"]
    month = act["meseProvvedimento"]
    month_name = act["meseProvvedimentoIta"]
    day = act["giornoProvvedimento"]
    patterns = (
        # 004G0015
        re.escape(act["codiceRedazionale"]),
        # 4/2004, ma non 14/2004 né la data 1/4/2004
        rf"(?<![\d/.-]){number}/{year}(?!\d)",
        # 9 gennaio 2004, n. 4 (anche negli slug: 9-gennaio-2004-n-4)
        rf"(?<!\d)0?{day}\W+{month_name}\W+{year}\W+n\W+{number}(?!\d)",
        # URN 2004-01-09;4 ed ELI 2004/01/09/4
        rf"{year}[-/]{month:0>2}[-/]{day:0>2}[;/]{number}(?!\d)",
    )
    return re.search("|".join(patterns), unquote(text), re.IGNORECASE) is not None


def is_citation_of(query, act):
    """
    Verifica se la query è, per intero, la citazione di un atto.

    Args:
        query: testo cercato (es. "legge 241/1990", "legge 7 agosto 1990, n. 241")
        act: atto restituito da search_official

    Returns:
        bool: True se tipo, numero e anno (o data) identificano l'atto
    """
    if act["denominazioneAtto"] not in UNIQUE_NUMBERING_TYPES:
        return False
    # Tipo e query senza punteggiatura: "decreto-legge" -> "decreto legge"
    act_type = re.sub(r"\W+", " ", act["denominazioneAtto"].lower())
    number = re.escape(act["numeroProvvedimento"].lower())
    # Anno, con giorno e mese facoltativi: "1990" o "7 agosto 1990"
    date = (
        f"(?:0?{act['giornoProvvedimento']} {act['meseProvvedimentoIta']} )?"
        f"{act['annoProvvedimento']}"
    )
    # "Legge 7 agosto 1990, n. 241" -> "legge 7 agosto 1990 n 241"
    words = " ".join(re.findall(r"\w+", query.lower()))
    return bool(
        # "legge 241 1990", "legge n 241 del 7 agosto 1990"
        re.fullmatch(f"{act_type} (?:n )?{number} (?:del )?{date}", words)
        # "legge 7 agosto 1990 n 241", "legge del 1990 n 241"
        or re.fullmatch(f"{act_type} (?:del )?{date} (?:n )?{number}", words)
    )
