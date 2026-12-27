import os
import re
import sys
import json
import requests
from .normattiva_api import is_normattiva_url, is_normattiva_export_url # Per la validazione URL
from .official_search import act_url, cites_act, is_citation_of, search_official

ACT_URL_MARKERS = ("/uri-res/N2Ls?", "/eli/", "/atto/caricaDettaglioAtto?")


def _is_act_url(url):
    """True se l'URL è la pagina di un atto su normattiva.it (non home, guide, ricerca)."""
    return bool(
        url
        and is_normattiva_url(url)
        and not is_normattiva_export_url(url)
        and any(marker in url for marker in ACT_URL_MARKERS)
    )


def _exa_search(
    search_query, exa_api_key, include_domains, debug_json, num_results=5
):
    """
    Esegue una chiamata a Exa /search.

    Returns:
        list or None: i risultati, oppure None in caso di errore
    """
    headers = {"x-api-key": exa_api_key, "Content-Type": "application/json"}
    payload = {"query": search_query, "numResults": num_results, "type": "auto"}
    if include_domains:
        payload["includeDomains"] = include_domains

    try:
        response = requests.post(
            "https://api.exa.ai/search", headers=headers, json=payload, timeout=30
        )
    except requests.exceptions.Timeout:
        print("❌ Timeout nella chiamata a Exa API", file=sys.stderr)
        return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Errore di connessione a Exa API: {e}", file=sys.stderr)
        return None

    if response.status_code != 200:
        print(
            f"❌ Errore Exa API (HTTP {response.status_code}): {response.text}",
            file=sys.stderr,
        )
        return None

    try:
        data = response.json()
    except json.JSONDecodeError as e:
        print(f"❌ Errore nel parsing JSON da Exa API: {e}", file=sys.stderr)
        return None

    # Debug: mostra JSON completo se richiesto
    if debug_json:
        print(f"🔍 JSON completo da Exa API:", file=sys.stderr)
        print(json.dumps(data, indent=2, ensure_ascii=False), file=sys.stderr)
        print(file=sys.stderr)

    return data.get("results", [])


def _print_missing_key():
    print("❌ Exa API key non configurata", file=sys.stderr)
    print(
        "   Configura con: --exa-api-key 'your-api-key' "
        "oppure export EXA_API_KEY='your-api-key'",
        file=sys.stderr,
    )
    print("   Registrati su: https://exa.ai", file=sys.stderr)


def _auto_select_url(act_query, acts, article, exa_api_key, debug_json):
    """
    Sceglie un atto solo se c'è una conferma, altrimenti elenca i candidati.

    Nessuno dei due motori dice quanto è sicuro del primo risultato, e tutti e due
    possono mettere in testa un atto estraneo. L'atto è confermato se la query ne
    cita gli estremi, o se è il primo per Normattiva e lo cita anche una pagina
    trovata da Exa sul web aperto.

    Args:
        act_query (str): Query senza il riferimento all'articolo
        acts (list): Atti trovati da search_official
        article (str or None): Articolo richiesto nella query
        exa_api_key (str or None): Exa API key
        debug_json (bool): Se True, mostra il JSON della risposta di Exa

    Returns:
        str or None: URL dell'atto confermato, None se la scelta non è sicura
    """
    for act in acts:
        if is_citation_of(act_query, act):
            return act_url(act, article)

    pages = []
    if exa_api_key:
        pages = _exa_search(act_query, exa_api_key, None, debug_json, 10) or []
        for page in pages:
            text = f"{page.get('url')} {page.get('title')}"
            if acts and cites_act(text, acts[0]):
                return act_url(acts[0], article)

    candidates = [(act["descrizioneAtto"], act_url(act)) for act in acts]
    candidates += [
        (page.get("title") or "", page["url"])
        for page in pages
        if _is_act_url(page.get("url"))
    ]
    if not candidates:
        print(f"❌ Nessun atto trovato per: {act_query}", file=sys.stderr)
        return None

    if not exa_api_key:
        _print_missing_key()
    print(
        f"❌ La scelta automatica per '{act_query}' non è sicura: "
        "nessun atto confermato.",
        file=sys.stderr,
    )
    print(
        "   Candidati (usa l'URL, oppure ripeti senza --auto-select):", file=sys.stderr
    )
    for title, url in candidates:
        print(f"   - {title[:80]}\n     {url}", file=sys.stderr)
    return None


def lookup_normattiva_url(
    search_query, debug_json=False, auto_select=True, exa_api_key=None
):
    """
    Cerca l'URL normattiva.it corrispondente alla query di ricerca.

    Usa la ricerca ufficiale di Normattiva, con Exa per confermare la scelta
    automatica e per aggiungere risultati alla selezione interattiva.

    Args:
        search_query (str): La stringa di ricerca naturale (es. "legge stanca")
        debug_json (bool): Se True, mostra il JSON completo della risposta
        auto_select (bool): Se True, sceglie da solo, ma solo un atto confermato
        exa_api_key (str): Exa API key (se None, usa EXA_API_KEY environment variable)

    Returns:
        str, dict or None: L'URL trovato (dict con url e title se la selezione è
            interattiva), None se non trovato, non sicuro o errore
    """
    try:
        if not exa_api_key:
            exa_api_key = os.getenv("EXA_API_KEY")

        query_lower = search_query.lower()

        # Riconosce: "articolo 7", "art 7", "art. 7", "articolo 16-bis", etc.
        article_match = re.search(
            r"\b(?:articolo|art\.?|art)\s+(\d+(?:[\s-]*(?:bis|ter|quater|quinquies"
            r"|sexies|septies|octies|novies|[a-z]*decies|vices|tricies"
            r"|quadragies))?(?:[./]\d{1,2})?)\b",
            query_lower,
            re.IGNORECASE,
        )
        # "16-bis" e "16 bis" -> "16bis"
        requested_article = (
            re.sub(r"[\s-]", "", article_match.group(1)) if article_match else None
        )

        # L'articolo confonde la ricerca dell'atto: "art 7 legge 241/1990"
        act_query = search_query
        if article_match:
            before = search_query[: article_match.start()].strip(" ,")
            # Toglie il raccordo dopo l'articolo: ", della legge", "dell'atto"
            after = re.sub(
                r"^[\s,]*(?:(?:della|dello|del|di)\s+|dell['’]\s*)?",
                "",
                search_query[article_match.end() :],
                flags=re.IGNORECASE,
            )
            act_query = f"{before} {after}".strip() or search_query

        acts = search_official(act_query)

        if auto_select:
            return _auto_select_url(
                act_query, acts, requested_article, exa_api_key, debug_json
            )

        results = []
        if exa_api_key:
            # Prima ricerca limitata a normattiva.it
            results = _exa_search(
                search_query, exa_api_key, ["normattiva.it"], debug_json
            )

            # Col filtro di dominio Exa può restituire solo pagine generiche del sito
            # (home, guide, ricerca) anche quando l'atto è nell'indice.
            # In quel caso si ripete la ricerca sul web aperto, tenendo solo gli atti.
            if results is not None and not any(
                _is_act_url(r.get("url")) for r in results
            ):
                results = _exa_search(search_query, exa_api_key, None, debug_json)
            results = [r for r in results or [] if _is_act_url(r.get("url"))]
        elif not acts:
            _print_missing_key()
            return None

        if not results and not acts:
            print(f"❌ Nessun risultato trovato per: {search_query}", file=sys.stderr)
            return None

        # Debug: mostra tutti i risultati ricevuti solo in debug mode
        if debug_json:
            print(f"🔍 Risultati ricevuti da Exa ({len(results)}):", file=sys.stderr)
            for i, result in enumerate(results, 1):
                url = result.get("url", "N/A")
                title = result.get("title", "N/A")[:100]  # Tronca titolo lungo
                score = result.get("score", "N/A")
                print(f"  [{i}] URL: {url}", file=sys.stderr)
                print(f"      Titolo: {title}...", file=sys.stderr)
                print(f"      Score: {score}", file=sys.stderr)
                print(file=sys.stderr)

        # Logica di selezione migliorata: preferisci URL senza riferimenti ad articoli specifici
        valid_results = []

        for i, result in enumerate(results):
            url = result.get("url")
            if _is_act_url(url):
                # Calcola un punteggio di preferenza
                preference_score = 0
                title = result.get("title", "").lower()

                # Skippa risultati con "errore" nel titolo (pagine di errore di normattiva.it)
                if "errore" in title:
                    continue

                # Bonus forte per URL uri-res/N2Ls (funzionano sempre)
                if "/uri-res/N2Ls?" in url:
                    preference_score += 15

                # Bonus per il primo risultato (probabilmente il più rilevante)
                if i == 0:
                    preference_score += 3
                    # Bonus extra se non è richiesto un articolo specifico
                    if not requested_article:
                        preference_score += 10

                # Logica specifica per articoli richiesti
                if requested_article:
                    # Se l'utente vuole un articolo specifico, dai bonus agli URL che lo contengono
                    if f"~art{requested_article}" in url.lower():
                        preference_score += 20  # Bonus enorme per l'articolo esatto
                    elif "~art" in url:
                        preference_score -= 5  # Penalizza altri articoli
                else:
                    # Se l'utente NON vuole un articolo specifico, penalizza URL con articoli
                    if "~art" in url:
                        preference_score -= 10
                    else:
                        # Bonus extra per URL di leggi complete
                        preference_score += 2

                # Bonus per titoli che sembrano leggi complete
                if any(
                    word in title
                    for word in ["legge", "decreto-legge", "decreto legislativo"]
                ):
                    preference_score += 5

                # Bonus se il titolo contiene parole chiave della query
                query_words = set(query_lower.split())
                title_words = set(title.split())
                common_words = query_words.intersection(title_words)
                if common_words:
                    preference_score += len(common_words) * 2

                # Bonus extra se il titolo contiene la query quasi completa
                if query_lower in title or title in query_lower:
                    preference_score += 10

                # Penalizza titoli che sembrano articoli specifici (solo se non richiesti)
                if not requested_article and any(
                    word in title for word in ["articolo", "art.", "comma"]
                ):
                    preference_score -= 5

                valid_results.append(
                    {
                        "url": url,
                        "title": result.get("title", ""),
                        "score": result.get("score", 0),
                        "preference_score": preference_score,
                        "rank": i + 1,
                    }
                )

        # Ordina per punteggio di preferenza decrescente prima di mostrare
        valid_results.sort(
            key=lambda x: (x["preference_score"], x["score"]), reverse=True
        )

        # Prima gli atti della ricerca ufficiale, poi quelli di Exa
        valid_results = [
            {
                "url": act_url(act, requested_article),
                "name": act["descrizioneAtto"],  # per il nome del file
                "title": "{} {}".format(
                    act["descrizioneAtto"],
                    " ".join(act["titoloAtto"].strip("[] \r\n").split()),
                ),
                "preference_score": "ricerca ufficiale Normattiva",
            }
            for act in acts
        ] + valid_results

        if not valid_results:
            print(
                f"❌ Nessun URL normattiva.it valido trovato nei risultati",
                file=sys.stderr,
            )
            return None

        # Mostra i risultati e chiedi all'utente di scegliere
        print(f"🔍 Risultati trovati per: {search_query}", file=sys.stderr)
        print(
            "Seleziona il numero del risultato desiderato "
            f"(1-{len(valid_results)}), o 0 per annullare:",
            file=sys.stderr,
        )
        for i, result in enumerate(valid_results, 1):
            print(f"  [{i}] {result['title'][:80]}...", file=sys.stderr)
            print(f"      URL: {result['url']}", file=sys.stderr)
            print(
                f"      Preferenza: {result['preference_score']}", file=sys.stderr
            )
            print(file=sys.stderr)

        try:
            choice = int(input("Scelta: ").strip())
            if choice == 0:
                print("❌ Ricerca annullata dall'utente", file=sys.stderr)
                return None
            elif 1 <= choice <= len(valid_results):
                selected = valid_results[choice - 1]
                print(
                    f"✅ URL selezionato manualmente: {selected['url']}",
                    file=sys.stderr,
                )
                return {
                    "url": selected["url"],
                    "title": selected.get("name", selected["title"]),
                }
            else:
                print(f"❌ Scelta non valida: {choice}", file=sys.stderr)
                return None
        except (ValueError, EOFError, KeyboardInterrupt):
            print("\r❌ Ricerca annullata dall'utente", file=sys.stderr)
            return None

    except Exception as e:
        print(f"❌ Errore nella ricerca URL: {e}", file=sys.stderr)
        return None
