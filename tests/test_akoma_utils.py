import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, "src")

from normattiva2md.akoma_utils import (
    akoma_uri_to_normattiva_url,
    extract_akoma_uris_from_xml,
    extract_cited_laws,
    parse_article_reference,
)
from normattiva2md.constants import AKN_NAMESPACE
from normattiva2md.xml_parser import filter_xml_to_article

CAD_PATH = (
    Path(__file__).resolve().parents[1]
    / "test_data"
    / "20050516_005G0104_VIGENZA_20250130.xml"
)


class TestAkomaUtils(unittest.TestCase):
    def test_article_with_extension_found_in_xml(self):
        """Il riferimento letto dall'URL deve corrispondere all'eId dell'XML"""
        root = ET.parse(CAD_PATH).getroot()
        article_ref = parse_article_reference("urn:nir:x:y:2005;82~art62quinquies")
        filtered = filter_xml_to_article(root, article_ref, AKN_NAMESPACE)
        self.assertIsNotNone(filtered)

    def test_parse_article_reference(self):
        url = "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2020-01-01;1~art16bis"
        self.assertEqual(parse_article_reference(url), "art_16-bis")
        for suffix, expected in (
            ("~art3", "art_3"),
            ("~art16-bis", "art_16-bis"),
            ("~art14undecies", "art_14-undecies"),
            ("~art2-com1", "art_2"),
            ("~art2bis-com1", "art_2-bis"),
            ("~art52!vig=2020-01-01", "art_52"),
        ):
            with self.subTest(suffix):
                self.assertEqual(
                    parse_article_reference("urn:nir:stato:legge:2020;1" + suffix),
                    expected,
                )
        self.assertIsNone(parse_article_reference(123))
        self.assertIsNone(parse_article_reference("https://www.normattiva.it/"))

    def test_akoma_uri_to_normattiva_url_with_article(self):
        uri = "/akn/it/act/legge/stato/2003-07-29/229/!main#art_1"
        url = akoma_uri_to_normattiva_url(uri)
        self.assertTrue(url.endswith("~art1"))
        self.assertTrue(url.startswith("https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2003-07-29;229"))

    def test_akoma_uri_to_normattiva_url_ignores_article_for_costituzione(self):
        uri = "/akn/it/act/costituzione/stato/1948-01-01/1/!main#art_1"
        url = akoma_uri_to_normattiva_url(uri)
        self.assertTrue(url.startswith("https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:costituzione:1948-01-01"))
        self.assertNotIn("~art", url)

    def test_akoma_uri_to_normattiva_url_unknown_type(self):
        uri = "/akn/it/act/unknown/stato/2003-07-29/229/!main"
        self.assertIsNone(akoma_uri_to_normattiva_url(uri))

    def test_extract_akoma_uris_from_xml(self):
        xml = (
            f"<akn:akomaNtoso xmlns:akn=\"{AKN_NAMESPACE['akn']}\">"
            "<akn:doc>"
            "<akn:ref href=\"/akn/it/act/legge/stato/2003-07-29/229/!main#art_1\"/>"
            "<akn:ref href=\"/akn/it/act/legge/stato/2004-01-01/10/!main\"/>"
            "<akn:ref href=\"https://example.com\"/>"
            "</akn:doc>"
            "</akn:akomaNtoso>"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as tmp:
            tmp.write(xml)
            tmp_path = tmp.name

        uris = extract_akoma_uris_from_xml(tmp_path)
        self.assertEqual(len(uris), 2)
        self.assertTrue(any(uri.startswith("/akn/") for uri in uris))

    def test_extract_cited_laws(self):
        xml = (
            f"<akn:akomaNtoso xmlns:akn=\"{AKN_NAMESPACE['akn']}\">"
            "<akn:doc>"
            "<akn:ref href=\"/akn/it/act/legge/stato/2003-07-29/229/!main#art_1\"/>"
            "<akn:ref href=\"/akn/it/act/legge/stato/2003-07-29/229/!main#art_2\"/>"
            "</akn:doc>"
            "</akn:akomaNtoso>"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as tmp:
            tmp.write(xml)
            tmp_path = tmp.name

        cited = extract_cited_laws(tmp_path)
        self.assertEqual(len(cited), 1)
        only = next(iter(cited))
        self.assertTrue(only.startswith("https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2003-07-29;229"))


if __name__ == "__main__":
    unittest.main()
