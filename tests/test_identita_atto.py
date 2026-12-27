"""Controlla che l'atto scaricato sia quello richiesto (risposte reali salvate)."""

import io
import json
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from normattiva2md import ActMismatchError, cli, convert_url, multi_document
from normattiva2md.act_identity import verify_downloaded_act

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "identita_atto")
BASE = "https://www.normattiva.it/uri-res/N2Ls?"

DM_108 = "urn:nir:ministero.cultura:decreto:2024-03-21;108"
DM_161 = "urn:nir:ministero.cultura:decreto:2023-04-11;161"
DM_55 = "urn:nir:ministero.economia.e.finanze:decreto:2013-04-03;55"
DLGS_108 = "urn:nir:stato:decreto.legislativo:2024-08-05;108"
CAD = "urn:nir:stato:decreto.legislativo:2005-03-07;82"


def read_fixture(name):
    with open(os.path.join(FIXTURES, name), "rb") as f:
        return f.read()


class FakeResponse:
    status_code = 200

    def __init__(self, content):
        self.content = content
        self.text = content.decode("utf-8")
        self.headers = {}

    def raise_for_status(self):
        pass

    def json(self):
        return json.loads(self.text)


class FakeSession:
    """Normattiva finta: serve la stessa coppia pagina/XML per ogni URN."""

    def __init__(self, atto):
        self.atto = atto

    def get(self, url, **kwargs):
        if "check-status" in url:
            return FakeResponse(b'{"stato": 3, "totAtti": 1}')
        if "collection-asincrona" in url:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zf:
                zf.writestr("a/ORIGINALE_V0.xml", read_fixture(self.atto + ".xml"))
            response = FakeResponse(b"")
            response.content = buffer.getvalue()
            return response
        ext = ".xml" if "caricaAKN" in url else ".html"
        return FakeResponse(read_fixture(self.atto + ext))

    def post(self, url, **kwargs):
        return FakeResponse(b"token")

    def put(self, url, **kwargs):
        return FakeResponse(b"{}")


def serve(atto):
    return mock.patch(
        "normattiva2md.normattiva_api.requests.Session",
        side_effect=lambda: FakeSession(atto),
    )


class TestCli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.output = os.path.join(self.dir, "out.md")

    def run_cli(self, urn, atto, *options):
        return self.run_argv(BASE + urn, *options, atto=atto)

    def run_argv(self, *args, atto="cad"):
        stdout, stderr, code = io.StringIO(), io.StringIO(), 0
        argv = ["normattiva2md", *args]
        with serve(atto), mock.patch("sys.argv", argv), redirect_stdout(
            stdout
        ), redirect_stderr(stderr):
            try:
                cli.main()
            except SystemExit as e:
                code = e.code or 0
        return code, stdout.getvalue(), stderr.getvalue()

    def test_atto_diverso_non_viene_scritto(self):
        casi = [
            (DM_108, "dlgs_108_2024", DLGS_108, "adempimento collaborativo"),
            (
                DM_161,
                "dl_161_2023",
                "urn:nir:stato:decreto.legge:2023-11-15;161",
                "Piano Mattei",
            ),
        ]
        for richiesta, atto, ricevuta, titolo in casi:
            with self.subTest(richiesta):
                code, _, stderr = self.run_cli(richiesta, atto, "-o", self.output)
                self.assertNotEqual(code, 0)
                self.assertFalse(os.path.exists(self.output))
                self.assertIn(richiesta, stderr)
                self.assertIn(ricevuta, stderr)
                self.assertIn(titolo, stderr)
                self.assertNotIn("Conversione completata", stderr)

    def test_atto_diverso_su_stdout_e_quiet(self):
        code, stdout, stderr = self.run_cli(DM_108, "dlgs_108_2024", "-q")
        self.assertNotEqual(code, 0)
        self.assertEqual(stdout, "")
        self.assertIn("decreto.legislativo:2024-08-05;108", stderr)

    def test_autorita_diversa_avvisa_anche_con_quiet(self):
        code, stdout, stderr = self.run_cli(
            "urn:nir:ministero.dell.interno:decreto:2013-04-03;55", "dm_55_2013", "-q"
        )
        self.assertEqual(code, 0)
        self.assertIn("# Art. ", stdout)
        self.assertIn("ministero.economia.e.finanze:decreto:2013-04-03;55", stderr)

    def test_atto_diverso_via_opendata(self):
        code, _, stderr = self.run_cli(
            "urn:nir:stato:legge:2024;108",
            "dlgs_108_2024",
            "--opendata",
            "-o",
            self.output,
        )
        self.assertNotEqual(code, 0)
        self.assertFalse(os.path.exists(self.output))
        self.assertIn("decreto.legislativo:2024-08-05;108", stderr)

    def test_atto_diverso_with_references_non_lascia_file(self):
        folder = os.path.join(self.dir, "raccolta")
        code, _, stderr = self.run_cli(
            DM_108, "dlgs_108_2024", "--with-references", "-o", folder
        )
        self.assertNotEqual(code, 0)
        self.assertFalse(os.path.exists(folder))
        self.assertIn("decreto.legislativo:2024-08-05;108", stderr)

    def test_atti_corretti_continuano_a_funzionare(self):
        casi = [
            (DM_55, "dm_55_2013"),
            (DLGS_108, "dlgs_108_2024"),
            (CAD, "cad"),
            (CAD + "@originale", "cad"),
            (CAD + "!vig=2020-01-01", "cad"),
            (CAD + "~art52", "cad"),
            (CAD + "@originale~art52!vig=", "cad"),
        ]
        for urn, atto in casi:
            with self.subTest(urn):
                code, stdout, stderr = self.run_cli(urn, atto)
                self.assertEqual(code, 0, stderr)
                self.assertIn("# Art. ", stdout)
                self.assertNotIn("Richiesto", stderr)

    def test_articolo_inesistente_non_viene_scritto(self):
        xml = os.path.join(FIXTURES, "cad.xml")
        with tempfile.TemporaryDirectory(dir=self.dir) as tmp, mock.patch.object(
            tempfile, "tempdir", tmp
        ):
            for urn, options in (
                (CAD + "~art999", []),
                (CAD, ["--art", "999"]),
                (None, ["--art", "999"]),
            ):
                with self.subTest(urn=urn, options=options):
                    argv = [xml, *options] if urn is None else [BASE + urn, *options]
                    code, stdout, stderr = self.run_argv(*argv, "-o", self.output)
                    self.assertEqual(code, 1)
                    self.assertFalse(os.path.exists(self.output))
                    self.assertIn("Articolo 999 non trovato", stderr)
                    # Né file temporanei lasciati, né sorgente locale cancellato
                    self.assertEqual(os.listdir(tmp), [])
                    self.assertTrue(os.path.exists(xml))

    def test_xml_temporaneo_non_rimovibile(self):
        """L'errore vero resta visibile anche se la pulizia fallisce"""
        for urn, atto, errore in (
            (CAD + "~art999", "cad", "Articolo 999 non trovato"),
            (DM_108, "dlgs_108_2024", "decreto.legislativo:2024-08-05;108"),
        ):
            with self.subTest(urn), mock.patch(
                "normattiva2md.cli.os.remove", side_effect=PermissionError("negato")
            ):
                code, _, stderr = self.run_cli(urn, atto, "-o", self.output)
                self.assertEqual(code, 1)
                self.assertIn(errore, stderr)
                self.assertIn("impossibile rimuovere file temporaneo", stderr)

    def test_articolo_in_un_allegato(self):
        """Nei codici gli articoli sono allegati, che il filtro non legge"""
        path = os.path.join(self.dir, "codice.xml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(
                '<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">'
                '<act><body><article eId="art_1"/></body><attachments>'
                '<attachment><doc name="CODICE CIVILE-art. 2043"/></attachment>'
                '<attachment><doc name="CODICE CIVILE-art. 155 bis"/></attachment>'
                "</attachments></act></akomaNtoso>"
            )
        for article, in_attachment in (
            ("2043", True),
            ("155bis", True),
            ("43", False),
            ("155", False),
        ):
            with self.subTest(article):
                code, _, stderr = self.run_argv(
                    path, "--art", article, "-o", self.output
                )
                self.assertEqual(code, 1)
                self.assertFalse(os.path.exists(self.output))
                self.assertEqual("è in un allegato" in stderr, in_attachment)
                self.assertEqual("non trovato" in stderr, not in_attachment)

    def test_articolo_inesistente_su_stdout_e_quiet(self):
        code, stdout, stderr = self.run_cli(CAD + "~art999bis", "cad", "-q")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("Articolo 999-bis non trovato", stderr)

    def test_articolo_inesistente_non_tocca_un_file_esistente(self):
        with open(self.output, "w", encoding="utf-8") as f:
            f.write("prima")
        code, _, _ = self.run_cli(CAD + "~art999", "cad", "-o", self.output)
        self.assertEqual(code, 1)
        with open(self.output, encoding="utf-8") as f:
            self.assertEqual(f.read(), "prima")


class TestApi(unittest.TestCase):
    def test_atto_diverso_solleva_errore(self):
        for url, opzioni in (
            (BASE + DM_108, {}),
            (BASE + "urn:nir:stato:legge:2024;108", {"force_opendata": True}),
        ):
            with self.subTest(url), serve("dlgs_108_2024"), redirect_stderr(
                io.StringIO()
            ):
                with self.assertRaises(ActMismatchError) as ctx:
                    convert_url(url, quiet=True, **opzioni)
                self.assertIn(
                    "decreto.legislativo:2024-08-05;108", str(ctx.exception)
                )

    def test_errore_espone_urn_complete(self):
        with serve("dlgs_108_2024"), self.assertRaises(ActMismatchError) as ctx:
            convert_url(BASE + DM_108 + "~art1", quiet=True)
        self.assertEqual(ctx.exception.requested, DM_108)
        self.assertEqual(ctx.exception.received, DLGS_108)

    def test_atto_corretto(self):
        with serve("dm_55_2013"):
            self.assertIsNotNone(convert_url(BASE + DM_55, quiet=True))


class TestAttiCitati(unittest.TestCase):
    def test_citato_diverso_conta_come_fallito_e_non_viene_collegato(self):
        sessioni = [FakeSession("cad"), FakeSession("dlgs_108_2024")]
        with tempfile.TemporaryDirectory() as tmp, mock.patch(
            "normattiva2md.normattiva_api.requests.Session", side_effect=sessioni
        ), mock.patch.object(
            multi_document, "extract_cited_laws", return_value={BASE + DM_108}
        ), mock.patch.object(multi_document.time, "sleep"), redirect_stderr(
            io.StringIO()
        ) as stderr:
            folder = os.path.join(tmp, "raccolta")
            self.assertTrue(
                multi_document.convert_with_references(BASE + CAD, folder)
            )
            self.assertEqual(os.listdir(os.path.join(folder, "refs")), [])
            self.assertEqual(
                sorted(os.listdir(folder)), ["index.md", "main.md", "refs"]
            )
            with open(os.path.join(folder, "index.md"), encoding="utf-8") as f:
                self.assertIn("non scaricate:** 1", f.read())
        self.assertIn("decreto.legislativo:2024-08-05;108", stderr.getvalue())


class TestConfronto(unittest.TestCase):
    """Coppie URN richiesta / alias ricevuto osservate su Normattiva il 2026-12-27."""

    DPR = "stato:decreto.del.presidente.della.repubblica:2000-12-28;445"
    MEF = "ministero.economia.e.finanze:decreto:2013-04-03;55"
    CIVILE = "stato:regio.decreto:1942-03-16;262"
    L241 = "stato:legge:1990-08-07;241"

    def verify(self, richiesta, alias):
        xml = (
            '<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">'
            f"<act><meta><identification><FRBRWork>{alias}</FRBRWork>"
            "</identification></meta></act></akomaNtoso>"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "atto.xml")
            with open(path, "w", encoding="utf-8") as f:
                f.write(xml)
            return verify_downloaded_act(richiesta, path)

    def verify_urn(self, richiesta, ricevuta):
        return self.verify(
            BASE + "urn:nir:" + richiesta,
            f'<FRBRalias name="urn:nir" value="urn:nir:{ricevuta}"/>',
        )

    def test_stesso_atto_senza_avvisi(self):
        for richiesta, ricevuta in [
            ("stato:legge:2022;53", "stato:legge:2022-05-05;53"),
            ("stato:decreto-legge:2018-07-12;87", "stato:decreto.legge:2018-07-12;87"),
            ("stato:regio.decreto:1942-03-16;262:2~art2043", self.CIVILE),
            ("stato:legge:1990-08-07;241~art2-com1", self.L241),
            ("stato:costituzione", "stato:costituzione"),
            ("stato:costituzione:1947-12-27", "stato:costituzione"),
            ("presidente.repubblica:decreto:2000-12-28;445", self.DPR),
            ("presidente.repubblica:decreto:2000;445", self.DPR),
            ("stato:decreto.presidente.repubblica:2000-12-28;445", self.DPR),
            (
                "presidente.consiglio.ministri:decreto:2013;105",
                "stato:decreto.del.presidente.del.consiglio.dei.ministri:"
                "2013-02-27;105",
            ),
            ("ministero.economia.finanze:decreto:2013-04-03;55", self.MEF),
            ("ministero.economia.e.finanze:decreto:2013-04-03", self.MEF),
        ]:
            with self.subTest(richiesta):
                self.assertEqual(self.verify_urn(richiesta, ricevuta), [])

    def test_stesso_atto_con_avviso(self):
        for richiesta, ricevuta in [
            ("stato:codice.civile:1942-03-16;262", self.CIVILE),
            ("stato:codice.civile:1942;262", self.CIVILE),
            ("stato:testo.unico:2000-12-28;445", self.DPR),
            ("ministero.dell.interno:decreto:2013-04-03;55", self.MEF),
            ("stato:decreto.ministeriale:2013-04-03;55", self.MEF),
            ("stato:decreto.ministeriale:2013;55", self.MEF),
            (
                "ministero.salute;ministero.economia.finanze:decreto:2015;70",
                "ministero.salute:decreto:2015-04-02;70",
            ),
            (
                "stato:decreto.luogotenenziale:1945-04-12;222",
                "stato:decreto.legislativo.luogotenenziale:1945-04-12;222",
            ),
            (
                "ministero.salute;ministero.economia.finanze:decreto:2015-04-02;70",
                "ministero.salute:decreto:2015-04-02;70",
            ),
        ]:
            with self.subTest(richiesta):
                self.assertEqual(len(self.verify_urn(richiesta, ricevuta)), 1)

    def test_atto_diverso(self):
        dlgs = "stato:decreto.legislativo:2024-08-05;108"
        for richiesta, ricevuta in [
            ("stato:legge:2024;108", dlgs),
            ("ministero.cultura:decreto:2024;108", dlgs),
            ("ministero.cultura:decreto:2024-08-05;108", dlgs),
            (
                "presidente.consiglio.ministri:decreto:2021-09-02;178",
                "stato:legge:2021-11-23;178",
            ),
            ("ministero.dell.interno:decreto:2013;55", self.MEF),
            ("stato:legge:1990-08-08;241", self.L241),
            ("stato:legge:1990-08-07;242", self.L241),
        ]:
            with self.subTest(richiesta), self.assertRaises(ActMismatchError):
                self.verify_urn(richiesta, ricevuta)

    def test_alias_assente_avvisa_e_prosegue(self):
        avvisi = self.verify(BASE + CAD, '<FRBRalias name="eli" value="eli/id/1"/>')
        self.assertEqual(len(avvisi), 1)
        self.assertIn("impossibile verificare", avvisi[0])

    def test_url_senza_urn_non_viene_controllato(self):
        url = "https://www.normattiva.it/eli/id/2024/08/05/24G00127/ORIGINAL"
        self.assertEqual(self.verify(url, ""), [])


if __name__ == "__main__":
    unittest.main()
