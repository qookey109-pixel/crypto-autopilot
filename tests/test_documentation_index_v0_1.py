"""The document index must point at real files and give each one a known state."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("README.md", "docs/README.md", "docs/UNWIRED_CODE_V0_1.md")
ROW = re.compile(r"^\| \[[^\]]+\]\(([^)]+\.md)\) \| ([^|]+) \| [^|]+ \|$", re.M)


def test_links_open_a_file() -> None:
    for page in PAGES:
        path = ROOT / page
        for link in re.findall(r"\]\((?!https?:|#)([^)#]+)", path.read_text(encoding="utf-8")):
            assert (path.parent / link).is_file(), f"{page}: {link}"


def test_each_document_is_listed_once_with_a_known_state() -> None:
    rows = ROW.findall((ROOT / "docs/README.md").read_text(encoding="utf-8"))
    names = [name for name, _ in rows]
    assert len(names) > 300
    assert len(names) == len(set(names))
    assert {state for _, state in rows} == {"使用中", "已結束", "舊方案"}
