import contextlib
import io
import json
import os
import unittest
from unittest import mock

import requests

from normattiva2md.api import Converter
from normattiva2md.exa_api import lookup_normattiva_url
from normattiva2md.exceptions import APIKeyError
from normattiva2md.official_search import act_url, cites_act, is_citation_of

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "ricerca")
URN = "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:"


def load(name):
    with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def fake_post(case, calls, exa_error=None, official_error=None, exa_status=200):
    """Risponde con le risposte salvate di Normattiva e di Exa (con e senza filtro)."""

    def post(url, json=None, headers=None, **kwargs):
        engine = "exa" if "exa.ai" in url else "normattiva"
        calls.append((engine, json, headers))
        error = exa_error if engine == "exa" else official_error
        if error:
            raise error
        if engine == "exa":
            engine += "_filtro" if "includeDomains" in json else "_aperto"
        status = exa_status if engine.startswith("exa") else 200
        response = mock.MagicMock(status_code=status, text="errore")
        response.json.return_value = load(f"{case}_{engine}")
        return response

    return post


def act(**changes):
    data = dict(load("legge_stanca_normattiva")["listaAtti"][0])
    data.update(changes)
    return data


class RicercaTest(unittest.TestCase):
    def search(
        self,
        query,
        case,
        key="k",
        auto_select=True,
        cli_key=None,
        debug_json=False,
        **errors,
    ):
        self.calls = []
        self.stderr = io.StringIO()
        env = {"EXA_API_KEY": key} if key else {}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch(
            "requests.post", side_effect=fake_post(case, self.calls, **errors)
        ), contextlib.redirect_stderr(self.stderr):
            return lookup_normattiva_url(
                query,
                debug_json=debug_json,
                auto_select=auto_select,
                exa_api_key=cli_key,
            )

    def engines(self):
        return [call[0] for call in self.calls]

    def test_legge_stanca(self):
        """Exa col filtro dà solo atti estranei: non devono vincere"""
        self.assertEqual(
            self.search("legge stanca", "legge_stanca"), URN + "legge:2004-01-09;4"
        )
        self.assertEqual(self.engines(), ["normattiva", "exa"])

    def test_ricerca_ufficiale_senza_order_type(self):
        """Con orderType i risultati sono per data, non per pertinenza"""
        self.search("legge stanca", "legge_stanca")
        self.assertNotIn("orderType", self.calls[0][1])

    def test_legge_spazzacorrotti(self):
        self.assertEqual(
            self.search("legge spazzacorrotti", "spazzacorrotti"),
            URN + "legge:2019-01-09;3",
        )

    def test_fonti_in_disaccordo(self):
        """Se Exa non cita il primo atto di Normattiva la scelta non è sicura"""
        for query, case, shown in (
            ("legge gelmini", "legge_gelmini", "240"),
            ("codice della privacy", "codice_privacy", "2003/06/30/196"),
        ):
            with self.subTest(query):
                self.assertIsNone(self.search(query, case))
                self.assertIn("non è sicura", self.stderr.getvalue())
                self.assertIn(shown, self.stderr.getvalue())

    def test_senza_chiave_exa(self):
        self.assertIsNone(self.search("legge stanca", "legge_stanca", key=None))
        self.assertEqual(self.engines(), ["normattiva"])
        self.assertIn("LEGGE 9 gennaio 2004, n. 4", self.stderr.getvalue())
        self.assertIn("EXA_API_KEY", self.stderr.getvalue())

    def test_exa_non_raggiungibile(self):
        error = requests.exceptions.Timeout()
        self.assertIsNone(self.search("legge stanca", "legge_stanca", exa_error=error))
        self.assertIn("non è sicura", self.stderr.getvalue())

    def test_exa_risponde_errore(self):
        self.assertIsNone(self.search("legge stanca", "legge_stanca", exa_status=401))
        self.assertIn("HTTP 401", self.stderr.getvalue())
        self.assertIn("non è sicura", self.stderr.getvalue())

    def test_chiave_da_riga_di_comando(self):
        """--exa-api-key vince sulla variabile d'ambiente"""
        self.search("legge stanca", "legge_stanca", key="env", cli_key="cli")
        self.assertEqual(self.calls[1][2]["x-api-key"], "cli")

    def test_normattiva_non_raggiungibile(self):
        """Exa da sola non basta per scegliere in automatico"""
        error = requests.exceptions.ConnectionError()
        self.assertIsNone(
            self.search("legge gelmini", "legge_gelmini", official_error=error)
        )
        # Gli atti trovati da Exa restano fra i candidati
        self.assertIn("LEGGE/2010/12/30/240", self.stderr.getvalue())

    def test_estremi_nella_query_senza_exa(self):
        for query in ("legge 241/1990", "Legge 7 agosto 1990, n. 241"):
            with self.subTest(query):
                self.assertEqual(
                    self.search(query, "legge_241_1990", key=None),
                    URN + "legge:1990-08-07;241",
                )
                self.assertEqual(self.engines(), ["normattiva"])

    def test_articolo_nella_query(self):
        """L'articolo non entra nella ricerca dell'atto e finisce nell'URL"""
        for query in ("art. 7 legge 241/1990", "articolo 7 della legge 241/1990"):
            with self.subTest(query):
                self.assertEqual(
                    self.search(query, "legge_241_1990", key=None),
                    URN + "legge:1990-08-07;241~art7",
                )
                self.assertEqual(self.calls[0][1]["testoRicerca"], "legge 241/1990")

    def test_interattiva_mostra_prima_normattiva(self):
        with mock.patch("builtins.input", return_value="1"):
            result = self.search("legge stanca", "legge_stanca", auto_select=False)
        self.assertEqual(result["url"], URN + "legge:2004-01-09;4")
        self.assertEqual(result["title"], "LEGGE 9 gennaio 2004, n. 4")
        # I risultati di Exa restano selezionabili
        self.assertIn("006G0256", self.stderr.getvalue())

    def test_interattiva_ripiego_web_aperto(self):
        """Col filtro nessun atto: Exa si ripete sul web aperto"""
        home = {"url": "https://www.normattiva.it/", "title": "Normattiva"}
        load_saved = load
        for filtered in ([home], []):

            def load_filtered(name):
                if name.endswith("exa_filtro"):
                    return {"results": filtered}
                return load_saved(name)

            with self.subTest(filtered), mock.patch(
                "builtins.input", return_value="6"
            ), mock.patch(f"{__name__}.load", side_effect=load_filtered):
                result = self.search(
                    "legge spazzacorrotti", "spazzacorrotti", auto_select=False
                )
                self.assertEqual(self.engines(), ["normattiva", "exa", "exa"])
                self.assertIn("18G00170", result["url"])

    def test_interattiva_debug_search(self):
        with mock.patch("builtins.input", return_value="1"):
            result = self.search(
                "legge stanca", "legge_stanca", auto_select=False, debug_json=True
            )
        self.assertEqual(result["url"], URN + "legge:2004-01-09;4")
        self.assertIn("JSON completo da Exa API", self.stderr.getvalue())

    def test_interattiva_senza_chiave_exa(self):
        with mock.patch("builtins.input", return_value="1"):
            result = self.search(
                "legge stanca", "legge_stanca", key=None, auto_select=False
            )
        self.assertEqual(result["url"], URN + "legge:2004-01-09;4")

    def test_search_and_convert(self):
        for query, case, urn in (
            ("legge stanca", "legge_stanca", "legge:2004-01-09;4"),
            ("legge gelmini", "legge_gelmini", None),
        ):
            with self.subTest(query), mock.patch.object(
                Converter, "convert_url", return_value="ok"
            ) as convert, mock.patch(
                "requests.post", side_effect=fake_post(case, [])
            ), contextlib.redirect_stderr(io.StringIO()):
                result = Converter(exa_api_key="k").search_and_convert(query)
                if urn:
                    self.assertEqual(result, "ok")
                    self.assertEqual(convert.call_args.args[0], URN + urn)
                else:
                    self.assertIsNone(result)
                    convert.assert_not_called()

    def test_articolo_con_estensione(self):
        for article, expected in (
            ("7-bis", "7bis"),
            ("7 bis", "7bis"),
            ("7-undecies", "7undecies"),
            ("7-bis.1", "7bis.1"),
        ):
            with self.subTest(article):
                self.assertEqual(
                    self.search(
                        f"art. {article} legge 241/1990", "legge_241_1990", key=None
                    ),
                    URN + "legge:1990-08-07;241~art" + expected,
                )

    def test_search_and_convert_estremi_senza_chiave(self):
        """Gli estremi bastano; l'articolo della query vale se non è un argomento"""
        for query, article, expected in (
            ("legge 241/1990", None, None),
            ("art. 7 legge 241/1990", None, "7"),
            ("art. 7 legge 241/1990", "3", "3"),
        ):
            with self.subTest(query, article=article), mock.patch(
                "normattiva2md.api.load_env_file"
            ), mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(
                Converter, "convert_url", return_value="ok"
            ) as convert, mock.patch(
                "requests.post", side_effect=fake_post("legge_241_1990", [])
            ):
                result = Converter().search_and_convert(query, article=article)
                self.assertEqual(result, "ok")
                self.assertEqual(convert.call_args.kwargs["article"], expected)

    def test_search_and_convert_senza_chiave(self):
        with mock.patch("normattiva2md.api.load_env_file"), mock.patch.dict(
            os.environ, {}, clear=True
        ), mock.patch(
            "requests.post", side_effect=fake_post("legge_stanca", [])
        ), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(APIKeyError):
            Converter().search_and_convert("legge stanca")


class AttoTest(unittest.TestCase):
    def test_url_decreto_ministeriale(self):
        """Senza l'autorità l'URN non è ricostruibile: si usa il codice redazionale"""
        self.assertEqual(
            act_url(act(denominazioneAtto="DECRETO")),
            "https://www.normattiva.it/atto/caricaDettaglioAtto?"
            "atto.dataPubblicazioneGazzetta=2004-01-17"
            "&atto.codiceRedazionale=004G0015",
        )

    def test_url_decreto_legge(self):
        self.assertEqual(
            act_url(act(denominazioneAtto="DECRETO-LEGGE")),
            URN + "decreto.legge:2004-01-09;4",
        )

    def test_cites_act(self):
        for text in (
            "Legge Stanca (L. 4/2004)",
            "Legge 9 gennaio 2004, n. 4",
            "https://x.it/legge-9-gennaio-2004-n-4",
            "https://www.normattiva.it/uri-res/N2Ls?"
            "urn%3Anir%3Astato%3Alegge%3A2004-01-09%3B4",
            "https://www.normattiva.it/eli/stato/LEGGE/2004/01/09/4/CONSOLIDATED",
            "https://www.gazzettaufficiale.it/eli/id/2004/01/17/004G0015/sg",
        ):
            with self.subTest(text):
                self.assertTrue(cites_act(text, act()))

    def test_non_cites_act(self):
        for text in (
            "L. 14/2004",
            "L. 4/20045",
            "Comunicato del 1/4/2004",
            "Legge 9 gennaio 2004, n. 41",
            "Legge 19 gennaio 2004, n. 4",
            "https://www.normattiva.it/eli/stato/LEGGE/2004/01/09/41",
        ):
            with self.subTest(text):
                self.assertFalse(cites_act(text, act()))

    def test_is_citation_of(self):
        self.assertTrue(is_citation_of("legge n. 4 del 9 gennaio 2004", act()))
        self.assertTrue(is_citation_of("legge 4 del 2004", act()))
        # Tipo diverso, estremi incompleti, o altro testo attorno
        self.assertFalse(is_citation_of("decreto-legge 4/2004", act()))
        self.assertFalse(is_citation_of("legge 4", act()))
        self.assertFalse(is_citation_of("regolamento della legge 4/2004", act()))
        # Ogni ministero numera i propri decreti: numero e anno non bastano
        ministerial = act(denominazioneAtto="DECRETO")
        self.assertFalse(is_citation_of("decreto 4/2004", ministerial))


if __name__ == "__main__":
    unittest.main()
