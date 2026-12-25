"""The Chinese font of the site holds every Chinese character that the site writes."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
CHINESE = re.compile(r"[\u3001-\u303f\u4e00-\u9fff\uff01-\uff5e]")


class DashboardFontTests(unittest.TestCase):
    def test_every_character_of_the_site_is_in_the_font(self) -> None:
        # characters.txt is the list that the font file was made from. web/README.md says how.
        font = set((WEB / "assets/fonts/characters.txt").read_text(encoding="utf-8"))
        texts = [path for pattern in ("*.html", "assets/js/*.js", "data/*.json") for path in WEB.glob(pattern)]
        texts += [*ROOT.glob("scripts/build_*.py"), *ROOT.glob("scripts/apply_dashboard_*.py")]
        self.assertGreater(len(texts), 20)
        for path in texts:
            with self.subTest(file=path.name):
                missing = set(CHINESE.findall(path.read_text(encoding="utf-8"))) - font
                self.assertEqual("".join(sorted(missing)), "", "add these to characters.txt and make the font again")


if __name__ == "__main__":
    unittest.main()
