import os
import sys
import argparse
import tempfile
import xml.etree.ElementTree as ET

from .constants import VERSION


def _command_name():
    """Nome del comando per help e versione, uguale su ogni sistema."""
    name = os.path.basename(sys.argv[0])
    if name.endswith(".exe"):
        name = name[: -len(".exe")]
    return name if name and not name.endswith(".py") else "normattiva2md"


def print_rich_help():
    """
    Display Rich-formatted help information.
    Lazy imports Rich only when needed to avoid startup overhead.
    """
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.box import ROUNDED
    from rich.syntax import Syntax
    from rich.rule import Rule
    from rich.text import Text
    from io import StringIO

    console = Console(file=StringIO(), record=True)

    cmd_display = _command_name()

    # Title panel
    title_text = Text()
    title_text.append(cmd_display, style="bold cyan")
    title_text.append(f" v{VERSION}", style="bold green")
    title = Panel(
        title_text,
        subtitle="Convertitore da XML Akoma Ntoso a Markdown",
        border_style="cyan",
        padding=(1, 2),
    )
    console.print(title)
    console.print()

    # Legal warning
    warning_text = Text()
    warning_text.append(
        '⚠️  I testi presenti nella banca dati "Normattiva" non hanno carattere di ufficialità.\n'
        "L'unico testo ufficiale e definitivo è quello pubblicato sulla Gazzetta Ufficiale Italiana.",
        style="bold yellow on dark_red",
    )
    warning_panel = Panel(
        warning_text,
        title="[bold red]AVVERTENZA LEGALE[/bold red]",
        border_style="red",
        padding=(1, 2),
    )
    console.print(warning_panel)
    console.print()

    # Description
    console.print(
        "Converte documenti Akoma Ntoso in formato Markdown da file XML o URL normattiva.it",
        style="italic",
    )
    console.print()

    # Usage section
    console.print(Rule("[bold blue]Usage[/bold blue]"))
    console.print()

    usage_table = Table(show_header=False, box=None, padding=(0, 1))
    usage_table.add_column("", style="bold")
    usage_table.add_column("")

    usage_table.add_row("Simple:", f"{cmd_display} input.xml output.md")
    usage_table.add_row("Named args:", f"{cmd_display} -i input.xml -o output.md")
    usage_table.add_row(
        "URL:", f'{cmd_display} "https://www.normattiva.it/..." output.md'
    )
    usage_table.add_row(
        "Search:", f'{cmd_display} --search "legge stanca" -o output.md'
    )
    console.print(usage_table)
    console.print()

    # Options section
    console.print(Rule("[bold blue]Options[/bold blue]"))
    console.print()

    # Input/Output options
    io_table = Table(
        title="[bold cyan]Input/Output[/bold cyan]", show_header=False, box=ROUNDED
    )
    io_table.add_column("Option", style="bold yellow")
    io_table.add_column("Description")

    io_table.add_row("-i, --input", "File XML locale o URL normattiva.it")
    io_table.add_row("-o, --output", "File Markdown di output (default: stdout)")
    io_table.add_row("-h, --help", "Mostra questo help")
    io_table.add_row("-v, --version", "Mostra versione")
    console.print(io_table)
    console.print()
    console.print()

    # Search options
    search_table = Table(
        title="[bold cyan]Search[/bold cyan]", show_header=False, box=ROUNDED
    )
    search_table.add_column("Option", style="bold yellow")
    search_table.add_column("Description")

    search_table.add_row("-s, --search", "Cerca documento in linguaggio naturale")
    search_table.add_row(
        "--exa-api-key", "Chiave Exa AI, serve solo ad --auto-select senza estremi"
    )
    search_table.add_row("--debug-search", "Mostra JSON ricerca e selezione manuale")
    search_table.add_row(
        "--auto-select", "Sceglie da solo l'atto, solo se confermato (altrimenti exit 1)"
    )
    console.print(search_table)
    console.print()
    console.print()

    # Filtering options
    filter_table = Table(
        title="[bold cyan]Filtering[/bold cyan]", show_header=False, box=ROUNDED
    )
    filter_table.add_column("Option", style="bold yellow")
    filter_table.add_column("Description")

    filter_table.add_row("--art", "Filtra a singolo articolo (es: 4, 16bis, 473bis.1)")
    filter_table.add_row(
        "URL con :N", "Nei codici, allegato in cui cercare (es: ;262:2~art2043)"
    )
    filter_table.add_row("-c, --completo", "Forza conversione completa con URL ~artN")
    console.print(filter_table)
    console.print()
    console.print()

    # Processing options
    proc_table = Table(
        title="[bold cyan]Processing[/bold cyan]", show_header=False, box=ROUNDED
    )
    proc_table.add_column("Option", style="bold yellow")
    proc_table.add_column("Description")

    proc_table.add_row("--with-urls", "Genera link agli URL normattiva.it")
    proc_table.add_row(
        "--opendata", "Forza download Akoma Ntoso via API OpenData (ZIP AKN)"
    )
    proc_table.add_row("--with-references", "Scarica anche leggi citate")
    proc_table.add_row("--no-notes", "Esclude blocchi AGGIORNAMENTO dall'output")
    proc_table.add_row("--provvedimenti", "Esporta provvedimenti attuativi CSV")
    proc_table.add_row("--validate", "Validazione strutturale del Markdown")
    console.print(proc_table)
    console.print()
    console.print()

    # Debug options
    debug_table = Table(
        title="[bold cyan]Debug[/bold cyan]", show_header=False, box=ROUNDED
    )
    debug_table.add_column("Option", style="bold yellow")
    debug_table.add_column("Description")

    debug_table.add_row("-q, --quiet", "Disabilita output non essenziali")
    debug_table.add_row("--keep-xml", "Mantiene file XML scaricati")
    console.print(debug_table)
    console.print()

    # Exit codes
    exit_table = Table(
        title="[bold cyan]Codici di uscita[/bold cyan]", show_header=False, box=ROUNDED
    )
    exit_table.add_column("Code", style="bold yellow")
    exit_table.add_column("Description")

    exit_table.add_row("0", "Conversione riuscita (avvisi su stderr, anche con -q)")
    exit_table.add_row(
        "1",
        "Errore, nessun file scritto. Per esempio: atto ricevuto diverso da quello "
        "richiesto, articolo inesistente, --auto-select senza conferma",
    )
    console.print(exit_table)
    console.print()

    # Examples section
    console.print(Rule("[bold blue]Examples[/bold blue]"))
    console.print()

    examples = [
        f"{cmd_display} input.xml output.md",
        f'{cmd_display} "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2022;53" output.md',
        f'{cmd_display} --search "legge stanca" -o output.md',
        f'{cmd_display} --search "legge 241/1990" --auto-select -o output.md',
        f"{cmd_display} --art 16bis input.xml > output.md",
        f'{cmd_display} "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:regio.decreto:1942-03-16;262:2~art2043" output.md',
        f"{cmd_display} --with-references <url> laws_dir/",
    ]

    for example in examples:
        code = Syntax(example, lexer="bash", theme="monokai", line_numbers=False)
        console.print(code)
    console.print()

    # Footer with navigation hints
    footer_text = Text()
    footer_text.append("Project: ", style="dim")
    footer_text.append("https://github.com/ondata/normattiva_2_md", style="dim blue")
    footer_text.append("\n\n", style="dim")
    footer_text.append("Navigazione: ", style="dim italic")
    footer_text.append("↑↓ PgUp/PgDn Spazio ", style="dim yellow")
    footer_text.append("| Esci: ", style="dim italic")
    footer_text.append("q", style="dim yellow")

    footer = Panel(
        footer_text,
        border_style="dim",
        padding=(0, 2),
    )
    console.print(footer)

    # Export content and display with pager
    help_text = console.export_text()
    pager_console = Console()
    with pager_console.pager(styles=True):
        pager_console.print(help_text)

    sys.exit(0)


from .act_identity import verify_downloaded_act
from .utils import sanitize_output_path, generate_snake_case_filename, load_env_file
from .normattiva_api import (
    is_normattiva_url,
    normalize_normattiva_url,
    validate_normattiva_url,
    extract_params_from_normattiva_url,
    download_akoma_ntoso,
    download_akoma_ntoso_via_export,
    download_akoma_ntoso_via_opendata,
)
from .exa_api import lookup_normattiva_url
from .exceptions import ActMismatchError
from .akoma_utils import parse_annex_reference, parse_article_reference
from .xml_parser import construct_article_eid
from .markdown_converter import convert_akomantoso_to_markdown_improved
from .multi_document import convert_with_references
from .provvedimenti_api import (
    extract_law_params_from_url,
    fetch_all_provvedimenti,
    write_provvedimenti_csv,
)
from .validation import MarkdownValidator, StructureComparer


def discard_temp_xml(xml_path, keep_xml):
    """
    Rimuove l'XML temporaneo dopo un errore, senza nascondere l'errore.

    Args:
        xml_path: file XML temporaneo
        keep_xml: se True il file resta e ne viene mostrato il percorso
    """
    if keep_xml:
        print(f"File XML mantenuto: {xml_path}", file=sys.stderr)
        return
    try:
        os.remove(xml_path)
    except OSError as e:
        print(
            f"Attenzione: impossibile rimuovere file temporaneo: {e}",
            file=sys.stderr,
        )


def perform_validation(xml_path, md_path, quiet=False, article_ref=None, annex=None):
    """
    Esegue la validazione strutturale e il confronto tra XML e Markdown.

    Args:
        xml_path: file XML di partenza
        md_path: file Markdown prodotto
        quiet: se True non mostra i risultati
        article_ref: eId dell'articolo, se ne è stato estratto uno solo
        annex: numero dell'allegato in cui è stato cercato l'articolo

    Returns:
        bool: True se tutti i controlli passano
    """
    if not os.path.exists(md_path):
        return False

    try:
        validator = MarkdownValidator()
        comparer = StructureComparer()

        with open(md_path, "r", encoding="utf-8") as f:
            md_text = f.read()

        tree = ET.parse(xml_path)
        root = tree.getroot()

        v_report = validator.validate(md_text, single_article=bool(article_ref))
        c_report = comparer.compare(root, md_text, article_ref, annex)

        if not quiet:
            print("\n🔍 Risultati Validazione:", file=sys.stderr)
            print(f"  - Struttura Markdown: {v_report['status']}", file=sys.stderr)
            print(
                f"  - Confronto XML/MD: {c_report['status']} ({c_report['message']})",
                file=sys.stderr,
            )

            if v_report["status"] != "PASS":
                for err in v_report["errors"]:
                    print(f"    ❌ {err['message']}", file=sys.stderr)

        return v_report["status"] == "PASS" and c_report["status"] == "PASS"
    except Exception as e:
        if not quiet:
            print(f"❌ Errore durante la validazione: {e}", file=sys.stderr)
        return False


def main():
    """
    Funzione principale che gestisce gli argomenti della riga di comando
    Supporta sia file XML locali che URL normattiva.it
    """
    cmd_display = _command_name()

    # Check if help is requested or no arguments
    if len(sys.argv) == 1 or "--help" in sys.argv or "-h" in sys.argv:
        print_rich_help()

    parser = argparse.ArgumentParser(
        description="Converte documenti Akoma Ntoso in formato Markdown da file XML o URL normattiva.it",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        prog=cmd_display,
        epilog=f"""
⚠️  AVVERTENZA LEGALE:
  I testi presenti nella banca dati "Normattiva" non hanno carattere di ufficialità.
  L'unico testo ufficiale e definitivo è quello pubblicato sulla Gazzetta Ufficiale Italiana.
  Per qualsiasi utilizzo legale o giuridico, consultare sempre la versione ufficiale.

  Esempi d'uso:

    # Output a file
    {cmd_display} input.xml output.md
    {cmd_display} -i input.xml -o output.md

    # Output a stdout (default se -o omesso)
    {cmd_display} input.xml
    {cmd_display} input.xml > output.md
    {cmd_display} -i input.xml

    # Da URL normattiva.it (auto-detect)
    {cmd_display} "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2022;53" output.md
    {cmd_display} "https://www.normattiva.it/esporta/attoCompleto?atto.dataPubblicazioneGazzetta=2018-07-13&atto.codiceRedazionale=18G00112" output.md
    {cmd_display} "URL" > output.md
    {cmd_display} -i "URL" -o output.md

    # Da URL normattiva.it con articolo specifico
    {cmd_display} "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto-legge:2018-07-12;87~art3" output.md
    {cmd_display} "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:1990-08-07;241~art14bis" output.md

    # Articolo di un codice: gli articoli sono negli allegati, :N indica quale
    # (codice civile: 262~art1 regio decreto, 262:1 preleggi, 262:2 codice)
    {cmd_display} "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:regio.decreto:1942-03-16;262:2~art2043" output.md
    {cmd_display} "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:regio.decreto:1930-10-19;1398:1~art575" output.md

    # Forza conversione completa anche con URL articolo-specifico
    {cmd_display} --completo "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto-legge:2018-07-12;87~art3" -o output.md
    {cmd_display} -c "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:1990-08-07;241~art14bis" -o output.md

    # Ricerca in linguaggio naturale, con scelta fra i risultati
    {cmd_display} -s "legge stanca accessibilità" -o output.md

    # Ricerca con scelta automatica: con gli estremi non serve la chiave Exa
    {cmd_display} -s "legge 241/1990" --auto-select -o output.md
    {cmd_display} -s "art. 14-bis legge 241/1990" --auto-select -o output.md
    {cmd_display} -s "decreto dignità" --auto-select --exa-api-key "your-key" > output.md

    # Mantenere XML scaricato da URL
    {cmd_display} "URL" --keep-xml -o output.md
    {cmd_display} "URL" --keep-xml > output.md

    # Scaricare anche tutte le leggi citate (output in directory)
    {cmd_display} --with-references "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legislativo:2005-03-07;82" cad/

    # Generare link markdown agli articoli citati su normattiva.it
    {cmd_display} --with-urls "input.xml" -o output.md
    {cmd_display} --with-urls "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2022;53" -o output.md

    # Esportare provvedimenti attuativi in CSV
    {cmd_display} --provvedimenti "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2024;207" -o output.md

    # Filtrare un singolo articolo
    {cmd_display} --art 4 input.xml output.md
    {cmd_display} --art 14bis "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:1990-08-07;241" output.md
    {cmd_display} --art 3 --with-urls "input.xml" > output.md

  Codici di uscita:

    0  conversione riuscita (eventuali avvisi su stderr, anche con -q)
    1  errore, nessun file scritto. Fra i casi: Normattiva ha restituito un atto
       diverso da quello richiesto, l'articolo non esiste, la scelta automatica
       non è confermata
            """,
    )

    # Version flag
    parser.add_argument(
        "-v", "--version", action="version", version=f"%(prog)s {VERSION}"
    )

    # Argomenti posizionali (compatibilità con uso semplice)
    parser.add_argument(
        "input",
        nargs="?",
        help="File XML locale o URL normattiva.it (inclusi URL atto intero)",
    )
    parser.add_argument(
        "output", nargs="?", help="File Markdown di output (default: stdout)"
    )

    # Argomenti opzionali (per maggiore flessibilità)
    parser.add_argument(
        "-i",
        "--input",
        dest="input_named",
        help="File XML locale o URL normattiva.it (inclusi URL atto intero)",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_named",
        help="File Markdown di output (default: stdout)",
    )
    parser.add_argument(
        "-s",
        "--search",
        dest="search_query",
        help='Cerca documento legale in linguaggio naturale (es. "legge stanca")',
    )
    parser.add_argument(
        "--exa-api-key", dest="exa_api_key", help="Chiave API per Exa AI (serve per --auto-select se la ricerca non contiene gli estremi)"
    )
    parser.add_argument(
        "--debug-search",
        action="store_true",
        help="Mostra JSON completo della ricerca Exa AI e abilita selezione manuale (se --auto-select disabilitato)",
    )
    parser.add_argument(
        "--auto-select",
        action="store_true",
        help=(
            "Sceglie da solo l'atto trovato dalla ricerca, solo se confermato; "
            "altrimenti elenca i candidati ed esce con 1 (default: selezione "
            "interattiva; ignorato con --debug-search)"
        ),
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Esegue la validazione strutturale del Markdown generato",
    )
    parser.add_argument(
        "-c",
        "--completo",
        action="store_true",
        help="Forza la conversione della legge completa anche se l'URL punta a un articolo specifico",
    )
    parser.add_argument(
        "--keep-xml",
        action="store_true",
        help="Mantiene i file XML scaricati temporaneamente",
    )
    parser.add_argument(
        "--with-references",
        action="store_true",
        help="Scarica anche tutte le leggi citate e le converte in una sottocartella 'refs'",
    )
    parser.add_argument(
        "--with-urls",
        action="store_true",
        help="Genera link Markdown agli URL originali di normattiva.it per gli articoli citati",
    )
    parser.add_argument(
        "--no-notes",
        action="store_true",
        help="Esclude i blocchi AGGIORNAMENTO (note storiche delle modifiche) dall'output Markdown",
    )
    parser.add_argument(
        "--opendata",
        action="store_true",
        help="Forza download Akoma Ntoso via API OpenData (ZIP AKN)",
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="Disabilita output non essenziali"
    )
    parser.add_argument(
        "--provvedimenti",
        action="store_true",
        help="Cerca e esporta provvedimenti attuativi da programmagoverno.gov.it in formato CSV",
    )
    parser.add_argument(
        "--art",
        dest="article_filter",
        help=(
            "Filtra output a singolo articolo (es: 4, 16bis, 473bis.1). Sovrascrive "
            "~artN nell'URL. Nei codici cerca nell'allegato :N dell'URL, se indicato"
        ),
    )
    args = parser.parse_args()

    # Combinazione argomenti posizionali e named
    input_source = args.input_named or args.input
    output_file = args.output_named or args.output

    # Logica di fallback per input/output se non specificati
    if input_source is None and args.search_query is None:
        print_rich_help()

    # Esegui load_env_file all'inizio
    # Sebbene load_env_file sia in utils.py, la sua chiamata deve essere qui per inizializzare le variabili d'ambiente prima dell'uso.
    load_env_file()

    # Validate --provvedimenti parameter
    if args.provvedimenti:
        if not input_source or not is_normattiva_url(input_source):
            print(
                "❌ Error: --provvedimenti requires a normattiva.it URL as input",
                file=sys.stderr,
            )
            sys.exit(1)

    # Validate --with-references parameter
    if args.with_references:
        if not is_normattiva_url(input_source):
            print(
                "❌ --with-references può essere usato solo con URL normattiva.it",
                file=sys.stderr,
            )
            sys.exit(1)
        if (
            output_file
            and not os.path.isdir(output_file)
            and os.path.exists(output_file)
        ):
            print(
                "❌ --with-references richiede un nome di directory (non un file esistente)",
                file=sys.stderr,
            )
            print(
                "💡 Esempio: akoma2md --with-references <url> [nome_cartella]",
                file=sys.stderr,
            )
            sys.exit(1)

    # Sanitize output path if provided
    if output_file:
        try:
            output_file = sanitize_output_path(output_file)
        except ValueError as e:
            print(f"❌ Errore nel path di output: {e}", file=sys.stderr)
            sys.exit(1)

    # Determine quiet mode (output to stdout or --quiet flag)
    quiet_mode = args.quiet or output_file is None

    # Convert --art parameter to article eId
    article_filter = args.article_filter
    article_filter_eid = None
    if article_filter:
        article_filter_eid = construct_article_eid(article_filter)
        if not article_filter_eid:
            print(
                f"❌ Formato articolo invalido: '{article_filter}'. Usa formato: numero[estensione] (es: 4, 16bis, 3ter)",
                file=sys.stderr,
            )
            sys.exit(1)
        if not quiet_mode:
            print(
                f"Filtro articolo attivato: {article_filter} (eId: {article_filter_eid})",
                file=sys.stderr,
            )

    # Gestisci ricerca naturale se specificata
    if args.search_query:
        if not args.quiet:
            print(f"🔍 Ricerca documento: {args.search_query}", file=sys.stderr)

        # Determina se usare selezione automatica o manuale
        # Di default la selezione è interattiva; --auto-select sceglie il miglior risultato,
        # --debug-search forza comunque la selezione manuale
        auto_select_search = args.auto_select
        if args.debug_search:
            auto_select_search = False

        lookup_result = lookup_normattiva_url(
            args.search_query,
            debug_json=args.debug_search,
            auto_select=auto_select_search,
            exa_api_key=args.exa_api_key,
        )
        if not lookup_result:
            print(
                "❌ Impossibile trovare URL per la ricerca specificata", file=sys.stderr
            )
            sys.exit(1)

        # Gestisci risultato (può essere str o dict, se auto_select=False in debug_search)
        if isinstance(lookup_result, dict):
            # Selezione manuale in debug mode - chiedi se scaricare
            selected_url = lookup_result["url"]
            selected_title = lookup_result["title"]

            # Chiedi se vuole scaricare
            try:
                download_choice = (
                    input("\n📥 Vuoi scaricare questo documento? (s/N): ")
                    .strip()
                    .lower()
                )
                if download_choice not in ["s", "si", "sì", "y", "yes"]:
                    print("❌ Download annullato dall'utente", file=sys.stderr)
                    sys.exit(0)
                else:
                    # Con -o il nome file è già deciso: niente prompt
                    if not output_file:
                        # Genera nome file snake_case
                        suggested_filename = generate_snake_case_filename(selected_title)
                        try:
                            filename_input = input(
                                f"📝 Nome file (INVIO per confermare, o scrivi nome desiderato) [{suggested_filename}]: "
                            ).strip()
                        except KeyboardInterrupt:
                            print("\r❌ Operazione annullata dall'utente", file=sys.stderr)
                            sys.exit(0)

                        # Valida input: ignora risposte di conferma troppo corte
                        if filename_input and filename_input.lower() not in [
                            "s",
                            "si",
                            "sì",
                            "y",
                            "yes",
                            "n",
                            "no",
                        ]:
                            output_file = filename_input
                            if not output_file.endswith(".md"):
                                output_file += ".md"
                        elif filename_input and len(filename_input) <= 2:
                            # Input troppo corto probabilmente è un errore, usa il suggerito
                            print(
                                f"⚠️  Nome troppo corto, uso il nome suggerito: {suggested_filename}",
                                file=sys.stderr,
                            )
                            output_file = suggested_filename
                        else:
                            output_file = suggested_filename

                    # Verifica se il file esiste già
                    if os.path.exists(output_file):
                        try:
                            overwrite = (
                                input(
                                    f"⚠️  Il file '{output_file}' esiste già. Sovrascrivere? (s/N): "
                                )
                                .strip()
                                .lower()
                            )
                        except KeyboardInterrupt:
                            print(
                                "\r❌ Operazione annullata dall'utente", file=sys.stderr
                            )
                            sys.exit(0)
                        if overwrite not in ["s", "si", "sì", "y", "yes"]:
                            print("❌ Download annullato dall'utente", file=sys.stderr)
                            sys.exit(0)

                input_source = selected_url
                if output_file:
                    print(f"✅ URL selezionato: {input_source}", file=sys.stderr)

            except (EOFError, KeyboardInterrupt):
                print("\r❌ Operazione annullata dall'utente", file=sys.stderr)
                sys.exit(0)
        else:
            # Selezione automatica - usa il comportamento precedente
            input_source = lookup_result
            if not args.quiet and not args.debug_search:
                print(f"✅ URL trovato: {input_source}", file=sys.stderr)

    # Auto-detect: URL o file locale?
    if is_normattiva_url(input_source):
        input_source = normalize_normattiva_url(input_source)
        # Gestione URL
        if not quiet_mode:
            print(f"Rilevato URL normattiva.it: {input_source}", file=sys.stderr)

        # Validate URL for security
        try:
            validate_normattiva_url(input_source)
        except ValueError as e:
            print(f"❌ Errore validazione URL: {e}", file=sys.stderr)
            sys.exit(1)

        # Handle --with-references mode
        if args.with_references:
            article_ref = article_filter_eid
            if not article_ref and not args.completo:
                article_ref = parse_article_reference(input_source)
            success = convert_with_references(
                input_source,
                output_file,
                args.quiet,
                args.keep_xml,
                args.completo,
                article_ref=article_ref,
                annex=parse_annex_reference(input_source),
            )
            if not success:
                sys.exit(1)
            # Don't exit on success - allow provvedimenti processing if specified
            # Skip normal conversion when using --with-references
        else:
            # Normal conversion (not --with-references mode)

            # Determine article filtering: priority is --art > --completo > URL ~artN
            article_ref = None

            if article_filter_eid:
                # --art flag has highest priority
                article_ref = article_filter_eid
                url_article_ref = parse_article_reference(input_source)
                if url_article_ref and not quiet_mode:
                    print(
                        f"Flag --art sovrascrive riferimento URL (~{url_article_ref})",
                        file=sys.stderr,
                    )
            elif args.completo:
                # --completo flag: ignore URL article reference
                url_article_ref = parse_article_reference(input_source)
                if url_article_ref and not quiet_mode:
                    print(
                        f"Forzando conversione completa della legge (--completo ignora ~{url_article_ref})",
                        file=sys.stderr,
                    )
                article_ref = None
            else:
                # Use URL article reference if present
                article_ref = parse_article_reference(input_source)
                if article_ref and not quiet_mode:
                    print(
                        f"Rilevato riferimento articolo: {article_ref}", file=sys.stderr
                    )

            # Estrai parametri dalla pagina (se non forziamo OpenData)
            params = None
            session = None
            if not args.opendata:
                # Show progress even when output goes to stdout (unless --quiet)
                params, session = extract_params_from_normattiva_url(
                    input_source, quiet=args.quiet
                )

            if not quiet_mode:
                if params:
                    print(f"\nParametri estratti:", file=sys.stderr)
                    print(f"  dataGU: {params['dataGU']}", file=sys.stderr)
                    print(f"  codiceRedaz: {params['codiceRedaz']}", file=sys.stderr)
                    print(f"  dataVigenza: {params['dataVigenza']}\n", file=sys.stderr)
                elif args.opendata:
                    print(
                        "⚠️ OpenData forzato: download via OpenData (ZIP AKN)",
                        file=sys.stderr,
                    )
                else:
                    print(
                        "⚠️ Link caricaAKN non disponibile: tentativo fallback OpenData",
                        file=sys.stderr,
                    )

            # Crea file XML temporaneo con tempfile module (più sicuro)
            temp_fd, xml_temp_path = tempfile.mkstemp(
                suffix=f"_{params['codiceRedaz'] if params else 'export'}.xml",
                prefix="akoma2md_",
            )
            os.close(temp_fd)  # Close file descriptor, we'll write with requests

            # Scarica XML
            if params and not args.opendata:
                if not download_akoma_ntoso(
                    params, xml_temp_path, session, quiet=quiet_mode
                ):
                    print(
                        "❌ Errore durante il download del file XML",
                        file=sys.stderr,
                    )
                    sys.exit(1)
                metadata = {
                    "dataGU": params["dataGU"],
                    "codiceRedaz": params["codiceRedaz"],
                    "dataVigenza": params["dataVigenza"],
                    "url": input_source,
                    "url_xml": (
                        "https://www.normattiva.it/do/atto/caricaAKN"
                        f"?dataGU={params['dataGU']}"
                        f"&codiceRedaz={params['codiceRedaz']}"
                        f"&dataVigenza={params['dataVigenza']}"
                    ),
                }
            else:
                # Show progress even when output goes to stdout (unless --quiet)
                success, metadata, session = download_akoma_ntoso_via_opendata(
                    input_source, xml_temp_path, session=session, quiet=args.quiet
                )
                if not success:
                    success, metadata, session = download_akoma_ntoso_via_export(
                        input_source, xml_temp_path, session=session, quiet=args.quiet
                    )
                if not success:
                    print(
                        "❌ Errore durante il download via fallback OpenData/HTML",
                        file=sys.stderr,
                    )
                    sys.exit(1)

            # L'atto scaricato è quello richiesto?
            try:
                for warning in verify_downloaded_act(input_source, xml_temp_path):
                    print(f"⚠️  {warning}", file=sys.stderr)
            except ActMismatchError as e:
                print(f"❌ {e}", file=sys.stderr)
                discard_temp_xml(xml_temp_path, args.keep_xml)
                sys.exit(1)

            # Converti a Markdown
            if not quiet_mode:
                print(f"\nConversione in Markdown...", file=sys.stderr)

            # Add article reference to metadata if present (or if overridden by --completo)
            if article_ref:
                metadata["article"] = article_ref
            elif args.completo and parse_article_reference(input_source):
                # Note that complete conversion was forced
                metadata["article"] = parse_article_reference(
                    input_source
                )  # Include original article ref for reference

            success = convert_akomantoso_to_markdown_improved(
                xml_temp_path,
                output_file,
                metadata=metadata,
                article_ref=article_ref,
                with_urls=args.with_urls,
                no_notes=args.no_notes,
                annex=parse_annex_reference(input_source),
            )

            if success:
                if not quiet_mode:
                    if output_file:
                        print(
                            f"✅ Conversione completata: {output_file}", file=sys.stderr
                        )
                    else:
                        print(
                            f"✅ Conversione completata (output a stdout)",
                            file=sys.stderr,
                        )

                # Validazione strutturale
                if args.validate:
                    if output_file:
                        perform_validation(
                            xml_temp_path,
                            output_file,
                            quiet_mode,
                            article_ref=article_ref,
                            annex=parse_annex_reference(input_source),
                        )
                    elif not quiet_mode:
                        print(
                            "⚠️ Validazione saltata: output a stdout non supportato con --validate",
                            file=sys.stderr,
                        )

                # Rimuovi XML temporaneo se non richiesto diversamente
                if not args.keep_xml:
                    try:
                        os.remove(xml_temp_path)
                        if not quiet_mode:
                            print(f"File XML temporaneo rimosso", file=sys.stderr)
                    except OSError as e:
                        print(
                            f"Attenzione: impossibile rimuovere file temporaneo: {e}",
                            file=sys.stderr,
                        )
                else:
                    if not quiet_mode:
                        print(f"File XML mantenuto: {xml_temp_path}", file=sys.stderr)

                # Don't exit here - allow provvedimenti processing to run if specified
                # sys.exit(0) removed to allow --provvedimenti to execute
            else:
                print("❌ Errore durante la conversione", file=sys.stderr)
                discard_temp_xml(xml_temp_path, args.keep_xml)
                sys.exit(1)

    else:
        # Gestione file XML locale
        if not quiet_mode:
            if output_file:
                print(
                    f"Conversione da file XML locale: '{input_source}' a '{output_file}'...",
                    file=sys.stderr,
                )
            else:
                print(
                    f"Conversione da file XML locale: '{input_source}' (output a stdout)...",
                    file=sys.stderr,
                )
        success = convert_akomantoso_to_markdown_improved(
            input_source,
            output_file,
            metadata=None,
            article_ref=article_filter_eid,
            with_urls=args.with_urls,
            no_notes=args.no_notes,
        )

        if success:
            if not quiet_mode:
                print("✅ Conversione completata con successo!", file=sys.stderr)

            # Validazione strutturale
            if args.validate:
                if output_file:
                    perform_validation(
                        input_source,
                        output_file,
                        quiet_mode,
                        article_ref=article_filter_eid,
                    )
                elif not quiet_mode:
                    print(
                        "⚠️ Validazione saltata: output a stdout non supportato con --validate",
                        file=sys.stderr,
                    )
        else:
            print("❌ Errore durante la conversione.", file=sys.stderr)
            sys.exit(1)

    # Handle --provvedimenti if specified
    if args.provvedimenti:
        quiet_mode = args.quiet
        anno, numero = extract_law_params_from_url(input_source)

        if not anno or not numero:
            print(
                f"❌ Error: Unable to extract law year and number from URL: {input_source}",
                file=sys.stderr,
            )
            sys.exit(1)

        if not quiet_mode:
            print(
                f"\n🔍 Ricerca provvedimenti attuativi per la legge {numero}/{anno}...",
                file=sys.stderr,
            )

        provvedimenti_data = fetch_all_provvedimenti(numero, anno, quiet=quiet_mode)

        if provvedimenti_data is None:
            # Network error on first page
            print(
                f"❌ Error: Failed to fetch implementation measures from programmagoverno.gov.it",
                file=sys.stderr,
            )
            sys.exit(1)
        elif not provvedimenti_data:
            # No results found
            print(
                f"Nessun provvedimento attuativo trovato per la legge {numero}/{anno}",
                file=sys.stderr,
            )
            # Continue - this is not an error
        else:
            # Write CSV
            csv_written = write_provvedimenti_csv(
                provvedimenti_data, anno, numero, output_file, quiet=quiet_mode
            )
            if not csv_written:
                sys.exit(1)


if __name__ == "__main__":
    main()
