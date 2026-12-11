"""Comprueba que las instrucciones de inicio sigan apuntando a archivos reales."""

import csv
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ProjectAssetsTest(unittest.TestCase):
    def test_readme_relative_links_exist(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        targets = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
        local = [t.split("#", 1)[0] for t in targets
                 if "://" not in t and not t.startswith("#")]
        self.assertTrue(local, "el README debe enlazar guías o plantillas")
        for target in local:
            with self.subTest(target=target):
                self.assertTrue((ROOT / target).exists())

    def test_skill_discovery_frontmatter(self):
        for skill in ("secop-investigacion", "secop-postulacion"):
            with self.subTest(skill=skill):
                path = ROOT / ".opencode" / "skills" / skill / "SKILL.md"
                text = path.read_text(encoding="utf-8")
                self.assertTrue(text.startswith("---\n"))
                _, frontmatter, _ = text.split("---", 2)
                self.assertRegex(frontmatter, r"(?m)^name:\s*\S")
                self.assertRegex(frontmatter, r"(?m)^description:\s*\S")

    def test_csv_templates_have_stable_columns(self):
        files = sorted((ROOT / "templates").glob("*.csv"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(template=path.name):
                with path.open(encoding="utf-8", newline="") as handle:
                    rows = list(csv.reader(handle, strict=True))
                self.assertEqual(len(set(rows[0])), len(rows[0]))
                self.assertTrue(all(len(row) == len(rows[0]) for row in rows))
