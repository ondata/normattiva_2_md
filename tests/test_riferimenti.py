"""I file di riferimento devono restare allineati al progetto."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = (
    "README.md",
    "DEVELOPMENT.md",
    "AGENTS.md",
    ".claude/CLAUDE.md",
    ".claude/skills/release/SKILL.md",
    "docs/API_REFERENCE.md",
    "docs/QUICKSTART.md",
    "docs/URL_NORMATTIVA.md",
)
FOLDERS = (
    "",
    "src/normattiva2md",
    "tests",
    "scripts",
    "docs",
    ".claude/skills/release/scripts",
)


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
        for doc in DOCS:
            for name in set(pattern.findall((ROOT / doc).read_text("utf-8"))):
                with self.subTest(doc=doc, file=name):
                    self.assertTrue(
                        any(
                            (ROOT / folder / name.lstrip("/")).exists()
                            for folder in FOLDERS
                        ),
                        f"{doc} cita {name}, che non esiste",
                    )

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
