from pathlib import Path
import unittest

from scripts.validate_dashboard_static import validate_asset_version

WEB = Path(__file__).resolve().parents[1] / "web"


class DashboardAssetVersionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.html = (WEB / "index.html").read_text(encoding="utf-8")
        self.styles = (WEB / "assets/css/styles.css").read_text(encoding="utf-8")

    def test_every_asset_carries_the_same_version(self) -> None:
        self.assertTrue(validate_asset_version(self.html, self.styles))

    def test_a_file_without_the_version_is_refused(self) -> None:
        version = validate_asset_version(self.html, self.styles)
        for html, styles in (
            (self.html, self.styles.replace(f"variables.css?v={version}", "variables.css")),
            (self.html.replace(f"app.js?v={version}", "app.js"), self.styles),
            (self.html.replace(f"app.js?v={version}", "app.js?v=older"), self.styles),
        ):
            with self.subTest(html=html == self.html), self.assertRaises(RuntimeError):
                validate_asset_version(html, styles)


if __name__ == "__main__":
    unittest.main()
