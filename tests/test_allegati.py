"""Articoli pubblicati negli allegati, come nei codici (risposte reali ridotte).

L'allegato indicato dall'URN (:N) e gli articoli attesi sono quelli mostrati da
Normattiva il 2026-12-27.
"""

import os
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

import test_identita_atto as base
from normattiva2md import convert_url, convert_xml, multi_document
from normattiva2md.akoma_utils import parse_annex_reference, parse_article_reference
from normattiva2md.constants import AKN_NAMESPACE
from normattiva2md.markdown_converter import (
    generate_markdown_text,
    process_attachment,
    process_table,
)
from normattiva2md.validation import StructureComparer
from normattiva2md.xml_parser import construct_article_eid

CIVILE = "urn:nir:stato:regio.decreto:1942-03-16;262"
AMMINISTRATIVO = "urn:nir:stato:decreto.legislativo:2010-07-02;104"
PROCEDURA = "urn:nir:stato:regio.decreto:1940-10-28;1443"
CONTRATTI = "urn:nir:stato:decreto.legislativo:2023-03-31;36"


class TestCliAllegati(base.CliTestCase):
    def test_allegato_indicato_nell_urn(self):
        for urn, atto, atteso in (
            (CIVILE + ":1~art1", "codice_civile", "Indicazione delle fonti"),
            (CIVILE + ":2~art1", "codice_civile", "Capacita' giuridica"),
            (CIVILE + ":2~art2043", "codice_civile", "fatto illecito"),
            (CIVILE + ":2~art155bis", "codice_civile", "ARTICOLO ABROGATO"),
            (AMMINISTRATIVO + ":2~art3", "processo_amministrativo", "motivazione"),
            (AMMINISTRATIVO + ":3~art3", "processo_amministrativo", "automatizzata"),
            (PROCEDURA + ":1~art275bis", "procedura_civile", "discussione orale"),
            (PROCEDURA + ":1~art473bis", "procedura_civile", "Ambito di applicazione"),
            (PROCEDURA + ":1~art473bis.1", "procedura_civile", "organo giudicante"),
            (CIVILE + ":2~art155", "codice_civile", "### Art. 155."),
            (CIVILE + ":2~art314/2", "codice_civile", "### Art. 314/2."),
            (PROCEDURA + ":1~art473bis.1", "procedura_civile", "### Art. 473-bis.1"),
        ):
            with self.subTest(urn):
                code, stdout, stderr = self.run_cli(urn, atto, "-q")
                self.assertEqual(code, 0, stderr)
                self.assertIn(atteso, stdout)
                self.assertEqual(stdout.count("Art. "), 1, stdout)
                self.assertEqual(stderr, "")

    def test_opzione_art_con_allegato_nell_urn(self):
        code, stdout, _ = self.run_cli(
            CIVILE + ":2~art2043", "codice_civile", "--art", "1"
        )
        self.assertEqual(code, 0)
        self.assertIn("Capacita' giuridica", stdout)

    def test_senza_allegato_vince_il_corpo_dell_atto_con_avviso(self):
        code, stdout, stderr = self.run_cli(CIVILE + "~art1", "codice_civile", "-q")
        self.assertEqual(code, 0)
        self.assertIn("E' approvato il testo del Codice civile", stdout)
        self.assertIn(":1~art1 (Disposizioni sulla legge in generale)", stderr)
        self.assertIn(":2~art1 (CODICE CIVILE)", stderr)

    def test_senza_allegato_articolo_in_un_solo_allegato(self):
        code, stdout, stderr = self.run_cli(CIVILE + "~art2043", "codice_civile", "-q")
        self.assertEqual(code, 0)
        self.assertIn("fatto illecito", stdout)
        self.assertIn(":2~art2043 (CODICE CIVILE)", stderr)

    def test_senza_allegato_articolo_in_piu_allegati(self):
        code, stdout, stderr = self.run_cli(CIVILE + "~art15", "codice_civile", "-q")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn(":1~art15", stderr)
        self.assertIn(":2~art15", stderr)

    def test_articolo_assente_nell_allegato_indicato(self):
        for suffix, alternativa in (
            (":1~art2043", ":2~art2043"),
            (":3~art1", ":2~art1"),
            (":2~art9999", None),
        ):
            with self.subTest(suffix):
                code, stdout, stderr = self.run_cli(
                    CIVILE + suffix, "codice_civile", "-q"
                )
                self.assertEqual(code, 1)
                self.assertEqual(stdout, "")
                self.assertIn("non trovato nell'allegato", stderr)
                if alternativa:
                    self.assertIn(alternativa, stderr)

    def test_with_references(self):
        """Solo il documento principale si limita all'articolo richiesto"""
        cited = {base.BASE + base.DM_55}
        for suffix, options, atteso in (
            (":2~art2043", [], "fatto illecito"),
            (":2", ["--art", "1"], "Capacita' giuridica"),
            (":2~art2043", ["--completo"], None),
            (":2~art9999", [], ""),
        ):
            folder = os.path.join(self.dir, f"raccolta{len(os.listdir(self.dir))}")
            with self.subTest(suffix, options=options), mock.patch.object(
                multi_document, "extract_cited_laws", return_value=cited
            ), mock.patch.object(multi_document.time, "sleep"), mock.patch.object(
                multi_document, "verify_downloaded_act", return_value=[]
            ):
                code, _, stderr = self.run_cli(
                    CIVILE + suffix,
                    "codice_civile",
                    "--with-references",
                    *options,
                    "-o",
                    folder,
                )
                if atteso == "":
                    self.assertEqual(code, 1)
                    self.assertIn("Articolo 9999 non trovato", stderr)
                    self.assertFalse(os.path.exists(folder))
                    continue
                self.assertEqual(code, 0, stderr)
                self.assertEqual(
                    sorted(os.listdir(folder)), ["index.md", "main.md", "refs"]
                )
                with open(os.path.join(folder, "main.md"), encoding="utf-8") as f:
                    main = f.read()
                if atteso:
                    self.assertIn(atteso, main)
                    self.assertNotIn("ARTICOLO ABROGATO", main)  # art. 155-bis
                else:
                    self.assertGreater(main.count("### Art. "), 1)
                (cited_md,) = os.listdir(os.path.join(folder, "refs"))
                with open(
                    os.path.join(folder, "refs", cited_md), encoding="utf-8"
                ) as f:
                    self.assertGreater(f.read().count("### Art. "), 1)

    def test_file_locale(self):
        xml = os.path.join(base.FIXTURES, "codice_civile.xml")
        code, stdout, _ = self.run_argv(xml, "--art", "314/2")
        self.assertEqual(code, 0)
        self.assertIn("### Art. 314/2.", stdout)


class TestTitoli(unittest.TestCase):
    """Titoli degli articoli negli allegati (testi reali, accorciati)"""

    def convert(self, name, *paragraphs):
        ns = AKN_NAMESPACE["akn"]
        attachment = ET.fromstring(
            f'<attachment xmlns="{ns}"><doc><mainBody/></doc></attachment>'
        )
        attachment.find("akn:doc", AKN_NAMESPACE).set("name", name)
        body = attachment.find(".//akn:mainBody", AKN_NAMESPACE)
        for text in paragraphs:
            paragraph = ET.SubElement(body, f"{{{ns}}}paragraph")
            content = ET.SubElement(paragraph, f"{{{ns}}}content")
            ET.SubElement(content, f"{{{ns}}}p").text = text
        return "".join(process_attachment(attachment, AKN_NAMESPACE))

    def test_titoli(self):
        for name, text, atteso in (
            (
                "Codice Penale-art. 519",
                "Codice Penale-art. 519 ((ARTICOLO ABROGATO DALLA L. 66/1996))",
                "### Art. 519. ((ARTICOLO ABROGATO DALLA L. 66/1996))\n\n",
            ),
            (
                "CODICE DI PROCEDURA CIVILE-art. 149 bis",
                "149-bis. (Notificazione a mezzo PEC). L'ufficiale giudiziario",
                "### Art. 149-bis. (Notificazione a mezzo PEC)\n\n"
                "L'ufficiale giudiziario\n\n",
            ),
            (
                "Codice Penale-art. 35 bis",
                "Art. 35 bis. (Sospensione dagli uffici). La sospensione",
                "### Art. 35 bis. (Sospensione dagli uffici)\n\nLa sospensione\n\n",
            ),
            (
                "Disposizioni transitorie-art. 223 viciesbis",
                "Art. 223-vicies bis. ((Qualora la fattispecie",
                "### Art. 223-vicies bis.\n\n((Qualora la fattispecie\n\n",
            ),
            (
                "Testo unico-art. 61",
                "Art. 61. Art. 60 T. U. 1926). L'autorita' locale",
                "### Art. 61.\n\nArt. 60 T. U. 1926). L'autorita' locale\n\n",
            ),
            # Rubrica modificata, fra doppie parentesi: le forme trovate nei codici
            (
                "Codice della navigazione-art. 116 bis",
                "Art. 116-bis. (( (Consulente chimico di porto).)). ((L'attivita'))",
                "### Art. 116-bis. (( (Consulente chimico di porto).))\n\n"
                "((L'attivita'))\n\n",
            ),
            (
                "CODICE CIVILE-art. 2635 quater",
                "Art. 2635-quater. (( (Disposizioni patrimoniali). )). ((In deroga))",
                "### Art. 2635-quater. (( (Disposizioni patrimoniali). ))\n\n"
                "((In deroga))\n\n",
            ),
            (
                "CODICE CIVILE-art. 392",
                "Art. 392. (( (Curatore dell'emancipato).)) ((Curatore del minore))",
                "### Art. 392. (( (Curatore dell'emancipato).))\n\n"
                "((Curatore del minore))\n\n",
            ),
            (
                "CODICE DI PROCEDURA CIVILE-art. 149 bis",
                "149-bis. (( (Notificazione). )) ((Se non e' vietato))",
                "### Art. 149-bis. (( (Notificazione). ))\n\n"
                "((Se non e' vietato))\n\n",
            ),
            # Modifica dentro la rubrica
            (
                "Codice della navigazione-art. 1191",
                "Art. 1191. (Ampliamento di ((aeroporti))). Chiunque amplia",
                "### Art. 1191. (Ampliamento di ((aeroporti)))\n\n"
                "Chiunque amplia\n\n",
            ),
            (
                "Codice del processo amministrativo-art. 120",
                "Art. 120 (( (Giudizi di cui alla lettera a)) )) ((1. Gli atti))",
                "### Art. 120 (( (Giudizi di cui alla lettera a)) ))\n\n"
                "((1. Gli atti))\n\n",
            ),
            (
                "CODICE DI PROCEDURA CIVILE-art. 807",
                "Art. 807. ((Compromesso).)) ((Il compromesso deve))",
                "### Art. 807. ((Compromesso).))\n\n((Il compromesso deve))\n\n",
            ),
            # La modifica prosegue nel testo
            (
                "Codice Penale-art. 639 ter",
                "Art. 639-ter. (( (Circostanze attenuanti). Le pene sono diminuite))",
                "### Art. 639-ter. (( (Circostanze attenuanti)\n\n"
                "Le pene sono diminuite))\n\n",
            ),
            # Senza rubrica: la parentesi è nel testo
            (
                "CODICE CIVILE-art. 1469 ter",
                "Art. 1469-ter. ((Il D.Lgs. 206 ha disposto (con l'art. 142) che))",
                "### Art. 1469-ter.\n\n"
                "((Il D.Lgs. 206 ha disposto (con l'art. 142) che))\n\n",
            ),
            # Il testo di Normattiva prevale sul nome dell'allegato
            (
                "Codice Penale-art. 609 novies",
                "Art. 609-nonies. (Pene accessorie). La condanna",
                "### Art. 609-nonies. (Pene accessorie)\n\nLa condanna\n\n",
            ),
        ):
            with self.subTest(name):
                markdown = self.convert(name, text).replace(" \n", "\n")
                self.assertEqual(markdown, atteso)

    def test_rinvio_e_articoli_successivi_in_paragrafi_distinti(self):
        markdown = self.convert(
            "CODICE CIVILE-art. 1",
            "Art. 1. (Oggetto). Testo.",
            "Art. 2 della legge si applica.",
            "Art. 60 T. U. 1926.",
            "Art. 2 (Durata). Testo.",
            "Art. 3. Testo.",
            "Art. 4",
            "Art. 5 1. Testo.",
        )
        self.assertEqual(
            markdown,
            "### Art. 1. (Oggetto)\n\nTesto.\n\n"
            "Art. 2 della legge si applica.\n\nArt. 60 T. U. 1926.\n\n"
            "### Art. 2. (Durata)\n\nTesto.\n\n"
            "### Art. 3.\n\nTesto.\n\n### Art. 4.\n\n### Art. 5.\n\n1. Testo.\n\n",
        )

    def test_articoli_successivi_con_suffisso_o_spazio_prima_del_punto(self):
        for text, heading in (
            (
                "Art. 35 bis. (Sospensione dagli uffici). Testo.",
                "Art. 35 bis. (Sospensione dagli uffici)",
            ),
            ("Art. 2 . Testo.", "Art. 2."),
            ("Art. 223-vicies bis. Testo.", "Art. 223-vicies bis."),
            ("Art. 473-bis.1. Testo.", "Art. 473-bis.1."),
        ):
            with self.subTest(text=text):
                markdown = self.convert(
                    "CODICE-art. 1",
                    "Art. 1. (Oggetto).",
                    text,
                    "Art. 35 bis della legge.",
                )
                self.assertEqual(
                    markdown,
                    f"### Art. 1. (Oggetto)\n\n### {heading}\n\nTesto.\n\n"
                    "Art. 35 bis della legge.\n\n",
                )

    def test_numero_del_primo_articolo_ripetuto_in_un_rinvio(self):
        markdown = self.convert(
            "CODICE CIVILE-art. 1", "Art. 1", "Art. 1 della legge.", "Art. 10. Testo."
        )
        self.assertEqual(
            markdown,
            "### Art. 1\n\nArt. 1 della legge.\n\n### Art. 10.\n\nTesto.\n\n",
        )

    def test_rubrica_modificata_nel_primo_articolo(self):
        """Il primo articolo del gruppo ha davanti il titolo dell'allegato"""
        markdown = self.convert(
            "CODICE-art. 1", "CODICE DI PROVA Art. 1. (( (Oggetto). )) ((Il codice))"
        )
        self.assertEqual(
            markdown,
            "## CODICE DI PROVA\n\n### Art. 1. (( (Oggetto). ))\n\n((Il codice))\n\n",
        )

    def test_indice_senza_titoli_di_articolo(self):
        text = "INDICE GENERALE " + "Allegato - Codice del processo " * 4
        markdown = self.convert("Indice generale", text + "Art. 1. Giurisdizione")
        self.assertNotIn("# Art.", markdown)
        self.assertIn("Art. 1. Giurisdizione", markdown)


class TestTabelle(base.CliTestCase):
    """Tabelle e titoli del codice dei contratti pubblici (D.Lgs. 36/2023)"""

    def convert(self, *options):
        code, stdout, stderr = self.run_cli(
            CONTRATTI, "contratti_pubblici", "-q", *options
        )
        self.assertEqual(code, 0, stderr)
        return stdout

    def test_tabella_in_un_allegato(self):
        self.assertIn(
            "### Allegato I.4-Tabella A\n\n"
            "Tabella A Valori dell'imposta di bollo\n\n"
            "| Fascia di importo contratto (valori in euro) "
            "| Imposta (valori in euro) |\n"
            "| --- | --- |\n"
            "| < 40.000 | esente |\n",
            self.convert(),
        )

    def test_tabella_disegnata_con_caratteri(self):
        """Una sola cella con più righe: le righe restano allineate"""
        markdown = self.convert()
        self.assertIn("\n\n```\n+=====", markdown)
        self.assertRegex(
            markdown,
            r"\n\|           \| Descrizione singole prestazione +\| Aliquote \|\n",
        )
        self.assertIn("\n```\n\nNota di lettura", markdown)
        self.assertEqual(markdown.count("```"), 2)

    def test_titoli_dal_nome_dell_allegato(self):
        markdown = self.convert()
        self.assertIn("### Allegato I.7 - Art. 15\n\nArticolo 15.", markdown)
        self.assertIn("### Allegato I.13-Tabella A\n", markdown)
        self.assertNotIn("### Allegato\n", markdown)

    def test_validate_conta_gli_articoli_con_il_nome_dell_allegato(self):
        code, _, stderr = self.run_cli(
            CONTRATTI, "contratti_pubblici", "--validate", "-o", self.output
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("PASS (Article count matches: 2)", stderr)

    def test_senza_nome(self):
        root = ET.fromstring(
            f'<attachment xmlns="{AKN_NAMESPACE["akn"]}"><doc><mainBody><paragraph>'
            "<content><p>Testo</p></content></paragraph></mainBody></doc></attachment>"
        )
        markdown = "".join(process_attachment(root, AKN_NAMESPACE))
        self.assertEqual(markdown, "### Allegato\n\nTesto\n\n")


class TestTabelleNeiCommi(unittest.TestCase):
    TABLE = (
        "<table><tr><th><p>Livello</p></th><th><p>Riduzione</p></th></tr>"
        "<tr><td><p>fino al 10|15</p></td><td><p>30 per cento</p></td></tr></table>"
    )
    MARKDOWN = (
        "| Livello | Riduzione |\n| --- | --- |\n| fino al 10\\|15 | 30 per cento |"
    )

    def convert(self, content, **options):
        root = ET.fromstring(
            f'<akomaNtoso xmlns="{AKN_NAMESPACE["akn"]}"><act><body><article>'
            "<num>Art. 1.</num><paragraph><num>1.</num>"
            f"<content>{content}</content></paragraph></article></body></act>"
            "</akomaNtoso>"
        )
        return generate_markdown_text(root, **options)

    def test_tabella_fra_due_paragrafi(self):
        """Come nell'art. 205 del D.Lgs. 152/2006"""
        self.assertIn(
            f"1. La misura:\n\n{self.MARKDOWN}\n\nIl resto.\n\n",
            self.convert(f"<p>La misura:</p>{self.TABLE}<p>Il resto.</p>"),
        )

    def test_solo_tabella(self):
        self.assertIn(f"1.\n\n{self.MARKDOWN}\n\n", self.convert(self.TABLE))

    def test_tabella_nelle_note(self):
        content = f"<p>Testo</p><p>AGGIORNAMENTO (1)</p>{self.TABLE}"
        self.assertIn(self.MARKDOWN, self.convert(content))
        self.assertNotIn("Livello", self.convert(content, no_notes=True))

    def test_disegno_e_testo_in_una_sola_cella(self):
        for text, atteso in (
            (
                " +-----+-------+\n|     | Anni  |\n+-----+-------+\n",
                "```\n+-----+-------+\n|     | Anni  |\n+-----+-------+\n```",
            ),
            ("Testo su\ndue righe", "| Testo su due righe |\n| --- |"),
        ):
            root = ET.fromstring(
                f'<table xmlns="{AKN_NAMESPACE["akn"]}">\n  <tr>\n    <td>\n'
                f"      <p>{text}</p>\n    </td>\n  </tr>\n</table>"
            )
            with self.subTest(text):
                self.assertEqual(process_table(root, AKN_NAMESPACE), atteso)

    def test_righe_corte_e_barra_nell_intestazione(self):
        root = ET.fromstring(
            f'<table xmlns="{AKN_NAMESPACE["akn"]}"><tr><th>A|B</th><td>C</td></tr>'
            "<tr><td>1</td></tr></table>"
        )
        self.assertEqual(
            process_table(root, AKN_NAMESPACE),
            "| A\\|B | C |\n| --- | --- |\n| 1 |  |",
        )


class TestValidate(base.CliTestCase):
    """--validate conta tutti gli articoli, a qualsiasi livello di titolo"""

    CAD_COMPLETO = os.path.join(
        os.path.dirname(__file__),
        os.pardir,
        "test_data",
        "20050516_005G0104_VIGENZA_20250130.xml",
    )

    def validate(self, source, *options, atto="codice_civile"):
        code, _, stderr = self.run_argv(
            source, *options, "--validate", "-o", self.output, atto=atto
        )
        self.assertEqual(code, 0, stderr)
        return stderr

    def test_atti_interi(self):
        for source, atto, count in (
            (self.CAD_COMPLETO, None, 121),
            (base.BASE + CIVILE, "codice_civile", 11),
            (base.BASE + PROCEDURA, "procedura_civile", 7),
            (base.BASE + base.DM_55, "dm_55_2013", 1),
        ):
            with self.subTest(source):
                stderr = self.validate(source, atto=atto)
                self.assertIn(f"PASS (Article count matches: {count})", stderr)
                self.assertIn("Struttura Markdown: PASS", stderr)

    def test_un_solo_articolo(self):
        for source, options in (
            (self.CAD_COMPLETO, ["--art", "4"]),
            (base.BASE + CIVILE + ":2~art2043", []),
            (base.BASE + CIVILE + "~art2043", []),
            (base.BASE + CIVILE + ":2", ["--art", "1"]),
        ):
            with self.subTest(source, options=options):
                stderr = self.validate(source, *options)
                self.assertIn("PASS (Article count matches: 1)", stderr)
                self.assertIn("Struttura Markdown: PASS", stderr)

    def test_articoli_mancanti(self):
        self.validate(self.CAD_COMPLETO)
        with open(self.output, encoding="utf-8") as f:
            markdown = f.read().replace("### Art. 1.", "Art. 1.", 1)
        result = StructureComparer().compare(
            ET.parse(self.CAD_COMPLETO).getroot(), markdown
        )
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["details"], {"xml_count": 121, "md_count": 120})


class TestApiAllegati(unittest.TestCase):
    def test_convert_url(self):
        for annex, atteso in ((":1", "Indicazione delle fonti"), (":2", "Capacita'")):
            with self.subTest(annex), base.serve("codice_civile"):
                result = convert_url(base.BASE + CIVILE + annex, article="1")
                self.assertIn(atteso, result.markdown)

    def test_convert_xml(self):
        xml = os.path.join(base.FIXTURES, "codice_civile.xml")
        self.assertIn("fatto illecito", convert_xml(xml, article="2043").markdown)
        with self.assertLogs("normattiva2md.api", "WARNING") as logs:
            self.assertIsNone(convert_xml(xml, article="15"))
        self.assertIn(":2~art15", logs.output[0])


class TestRiferimenti(unittest.TestCase):
    def test_parse_annex_reference(self):
        for url, atteso in (
            (base.BASE + CIVILE + ":2~art1", 2),
            (base.BASE + CIVILE + ":2", 2),
            (base.BASE + CIVILE + ":2!vig=2020-01-01", 2),
            (base.BASE + "urn%3Anir%3Astato%3Aregio.decreto%3A1942-03-16%3B262%3A2", 2),
            (base.BASE + CIVILE + "~art1", None),
            ("codice.xml", None),
        ):
            with self.subTest(url):
                self.assertEqual(parse_annex_reference(url), atteso)

    def test_articoli_con_punto_o_barra(self):
        for articolo, eid in (
            ("473bis.1", "art_473-bis.1"),
            ("518.1", "art_518.1"),
            ("314/2", "art_314/2"),
        ):
            with self.subTest(articolo):
                self.assertEqual(construct_article_eid(articolo), eid)
                self.assertEqual(parse_article_reference("x~art" + articolo), eid)



class TestTitoloAllegatoConLink(unittest.TestCase):
    """Con --with-urls il titolo dell'art. 1 del codice civile e' un <ref>."""

    URL = (
        "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:codice.civile:1942-03-16"
    )

    def attachment(self, inner):
        ns = AKN_NAMESPACE["akn"]
        return ET.fromstring(
            f'<attachment xmlns="{ns}"><doc name="CODICE CIVILE-art. 1"><mainBody>'
            f"<paragraph><content><p>{inner}</p></content></paragraph>"
            "</mainBody></doc></attachment>"
        )

    def render(self, inner, cross_references=None):
        return "".join(
            process_attachment(
                self.attachment(inner), AKN_NAMESPACE, cross_references
            )
        )

    def test_titolo_uguale_con_e_senza_with_urls(self):
        plain = (
            "CODICE CIVILE Art. 1. (Capacita' giuridica). "
            "La capacita' giuridica si acquista dal momento della nascita."
        )
        linked = (
            '<ref href="/akn/it/act/codice.civile/stato/1942-03-16/262/!main#art_1">'
            "CODICE CIVILE Art. 1</ref>. (Capacita' giuridica). "
            "La capacita' giuridica si acquista dal momento della nascita."
        )
        atteso = (
            "## CODICE CIVILE\n\n### Art. 1. (Capacita' giuridica)\n\n"
            "La capacita' giuridica si acquista dal momento della nascita.\n\n"
        )
        self.assertEqual(self.render(plain), atteso)
        self.assertEqual(self.render(linked), atteso)
        self.assertEqual(self.render(linked, {self.URL: self.URL}), atteso)

    def test_link_nel_testo_resta(self):
        linked = (
            "Art. 2. Vedi il "
            '<ref href="/akn/it/act/codice.civile/stato/1942-03-16/262/!main#art_1">'
            "CODICE CIVILE Art. 1</ref>. Fine."
        )
        markdown = self.render(linked, {self.URL: self.URL})
        self.assertIn("](https://www.normattiva.it/", markdown)


if __name__ == "__main__":
    unittest.main()
