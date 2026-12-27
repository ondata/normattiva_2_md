"""
Verifica che l'atto scaricato sia quello richiesto.

Se un'URN non esiste, Normattiva può rispondere con un altro atto che ha lo
stesso numero e lo stesso anno, senza segnalarlo.
"""

import re
import xml.etree.ElementTree as ET
from collections import namedtuple

from .constants import AKN_NAMESPACE
from .exceptions import ActMismatchError
from .normattiva_api import normalize_normattiva_url

ActUrn = namedtuple("ActUrn", "text authority type date number")

# Particelle che Normattiva mette o toglie nei nomi (economia.e.finanze)
_PARTICLES = {"e", "di", "del", "dell", "della", "delle", "dei", "degli"}


def _normalize_name(name):
    words = re.split(r"[.\-]", name.lower())
    return ".".join(w for w in words if w and w not in _PARTICLES)


def parse_act_urn(text):
    """
    Estrae da un URL o da un'URN le parti che identificano l'atto.

    Articolo (~), versione (@), vigenza (!) e allegati (:N) vengono ignorati.

    Args:
        text: URL normattiva.it o URN che contiene "urn:nir:"

    Returns:
        ActUrn, con stringa vuota per le parti assenti, o None se non c'è un'URN
    """
    match = re.search(
        r"urn:nir:([^~@!*&#?\s]+)", normalize_normattiva_url(text), re.IGNORECASE
    )
    if not match:
        return None

    # L'autorità può contenere ";" (più ministeri): prima si divide sui ":"
    parts = match.group(1).split(":")
    if len(parts) < 2:
        return None

    authority, act_type = _normalize_name(parts[0]), _normalize_name(parts[1])
    # presidente.repubblica:decreto = stato:decreto.del.presidente.della.repubblica
    if authority.startswith("presidente.") and act_type == "decreto":
        authority, act_type = "stato", f"decreto.{authority}"
    elif act_type == "decreto.ministeriale":
        act_type = "decreto"

    date, _, number = (parts[2] if len(parts) > 2 else "").partition(";")
    date_match = re.match(r"\d{4}(-\d{2}-\d{2})?", date)
    return ActUrn(
        text="urn:nir:" + ":".join(parts[:3]),
        authority=authority,
        type=act_type,
        date=date_match.group(0) if date_match else "",
        number=number.lower(),
    )


def _is_same_act(requested, received):
    """Confronta le parti dell'URN presenti in entrambe."""
    if requested.number and received.number and requested.number != received.number:
        return False
    # Con il solo anno nella richiesta basta che coincida l'anno
    if received.date and not received.date.startswith(requested.date):
        return False
    # Senza il giorno, numero e anno non bastano: ogni ministero numera i propri
    # decreti. "stato" è generico, e un decreto può avere più ministeri
    if (
        len(requested.date) < 10
        and requested.authority != "stato"
        and not set(requested.authority.split(";")) & set(received.authority.split(";"))
    ):
        return False
    if requested.type == received.type:
        return True
    # "codice.civile" o "testo.unico" sono nomi d'uso: Normattiva restituisce il
    # tipo formale (regio.decreto, d.P.R.)
    if requested.type.startswith("codice.") or requested.type == "testo.unico":
        return True
    # Stessa autorità, data completa e numero: è lo stesso atto con un altro tipo
    return (
        requested.authority == received.authority
        and len(requested.date) == 10
        and requested.date == received.date
        and bool(requested.number)
        and requested.number == received.number
    )


def verify_downloaded_act(url, xml_path):
    """
    Confronta l'URN richiesta con quella dichiarata nell'XML scaricato.

    Args:
        url: URL normattiva.it richiesto
        xml_path: file XML Akoma Ntoso scaricato

    Returns:
        list: avvisi da mostrare, vuota se non c'è nulla da segnalare

    Raises:
        ActMismatchError: se l'atto scaricato non è quello richiesto
    """
    requested = parse_act_urn(url)
    if requested is None:
        return []

    received = None
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError:
        root = None  # l'errore di parsing lo segnala la conversione
    if root is not None:
        # Solo il primo FRBRWork: quelli successivi sono degli allegati
        alias = root.find(
            ".//akn:FRBRWork/akn:FRBRalias[@name='urn:nir']", AKN_NAMESPACE
        )
        if alias is not None:
            received = parse_act_urn(alias.get("value", ""))
    if received is None:
        return [
            "L'XML non dichiara la propria URN: impossibile verificare che sia "
            f"l'atto richiesto ({requested.text})"
        ]

    if not _is_same_act(requested, received):
        title_element = root.find(".//akn:docTitle", AKN_NAMESPACE)
        title = (
            " ".join("".join(title_element.itertext()).split())
            if title_element is not None
            else ""
        )
        raise ActMismatchError(requested.text, received.text, title)

    if (requested.authority, requested.type) != (received.authority, received.type):
        return [
            f"Richiesto {requested.text}, Normattiva lo identifica come "
            f"{received.text}: verifica che sia l'atto che cerchi"
        ]
    return []
