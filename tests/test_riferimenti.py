"""I file di riferimento devono restare allineati al progetto."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = (
    "README.md",
    "DEVELOPMENT.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".claude/CLAUDE.md",
    ".claude/skills/release/SKILL.md",
    "scripts/README.md",
    "site/README.md",
)
# Analisi, valutazioni e piani raccontano il progetto a una certa data: non si
# aggiornano. Tutto il resto di docs/ sì, compresi i documenti nuovi
HISTORICAL = (
    "docs/archive/",
    "docs/EUROLEX/",
    "docs/EURLEX_CONVERSION_ANALYSIS.md",
    "docs/COMPATIBILITY_ROADMAP.md",
    "docs/LAUNCH_ANNOUNCEMENT.md",
    "docs/api-opendata/JSON_VS_XML_EVALUATION.md",
    "docs/api-opendata/M2M_API_EVALUATION.md",
    "docs/atti-correlati-analisi.md",
    "docs/evaluation",
    "docs/valutazione",
)
FOLDERS = (
    "",
    "src/normattiva2md",
    "tests",
    "scripts",
    "docs",
    ".claude/skills/release/scripts",
)


def reference_files():
    """
    Elenca i documenti da tenere allineati al codice.

    Returns:
        list: percorsi relativi alla radice del repo
    """
    guides = (p.relative_to(ROOT).as_posix() for p in ROOT.glob("docs/**/*.md"))
    return [*DOCS, *(p for p in guides if not p.startswith(HISTORICAL))]


class TestRiferimenti(unittest.TestCase):
    @unittest.skipUnless(
        (ROOT / "AGENTS.md").exists(), "pacchetto dei sorgenti, senza documenti"
    )
    def test_i_file_citati_esistono(self):
        """Script e documenti citati nelle istruzioni devono esserci"""
        # Script e moduli, o documenti in maiuscolo: gli altri .md sono esempi di output
        pattern = re.compile(
            r"(?<![\w/.-])([\w./-]*?(?:\w+\.(?:py|sh)|[A-Z_]{4,}\.md))\b"
        )
        for doc in reference_files():
            path = ROOT / doc
            folders = [ROOT / folder for folder in FOLDERS]
            folders += [path.parent, path.parent / "scripts"]
            for name in set(pattern.findall(path.read_text("utf-8"))):
                # Gli URL di GitHub indicano file del repo
                name = name.split("/blob/main/")[-1].lstrip("/")
                with self.subTest(doc=doc, file=name):
                    self.assertTrue(
                        any((folder / name).exists() for folder in folders),
                        f"{doc} cita {name}, che non esiste",
                    )

    @unittest.skipUnless((ROOT / "docs").exists(), "pacchetto dei sorgenti")
    def test_i_documenti_storici_esistono(self):
        """Un'esclusione che non serve più va tolta"""
        found = [p.relative_to(ROOT).as_posix() for p in ROOT.glob("docs/**/*.md")]
        for prefix in HISTORICAL:
            if prefix != "docs/valutazione":  # file locali, non versionati
                with self.subTest(prefix):
                    self.assertTrue(any(p.startswith(prefix) for p in found))

    def test_versione_in_un_solo_file(self):
        self.assertNotIn("version=", (ROOT / "setup.py").read_text("utf-8"))

    def test_file_di_dati_nel_pacchetto(self):
        """MANIFEST.in deve coprire i dati, anche installando da uno ZIP senza git"""
        manifest = (ROOT / "MANIFEST.in").read_text("utf-8")
        for path in (ROOT / "src/normattiva2md").rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                with self.subTest(path.name):
                    self.assertTrue(
                        f"*{path.suffix}" in manifest or path.name in manifest
                    )


if __name__ == "__main__":
    unittest.main()
