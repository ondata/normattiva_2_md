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
from normattiva2md.markdown_converter import process_attachment
from normattiva2md.validation import StructureComparer
from normattiva2md.xml_parser import construct_article_eid

CIVILE = "urn:nir:stato:regio.decreto:1942-03-16;262"
AMMINISTRATIVO = "urn:nir:stato:decreto.legislativo:2010-07-02;104"
PROCEDURA = "urn:nir:stato:regio.decreto:1940-10-28;1443"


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

    def convert(self, name, text):
        ns = AKN_NAMESPACE["akn"]
        attachment = ET.fromstring(
            f'<attachment xmlns="{ns}"><doc><mainBody><paragraph><content><p/>'
            "</content></paragraph></mainBody></doc></attachment>"
        )
        attachment.find("akn:doc", AKN_NAMESPACE).set("name", name)
        attachment.find(".//akn:p", AKN_NAMESPACE).text = text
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

    def test_indice_senza_titoli_di_articolo(self):
        text = "INDICE GENERALE " + "Allegato - Codice del processo " * 4
        markdown = self.convert("Indice generale", text + "Art. 1. Giurisdizione")
        self.assertNotIn("# Art.", markdown)
        self.assertIn("Art. 1. Giurisdizione", markdown)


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


if __name__ == "__main__":
    unittest.main()
