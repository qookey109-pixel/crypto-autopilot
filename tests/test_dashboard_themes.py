"""Every text colour stays readable in the three themes, and only the token file holds colours."""
from pathlib import Path
import re
import unittest

CSS = Path(__file__).resolve().parents[1] / "web/assets/css"
Colour = tuple[float, float, float, float]


def read(value: str) -> Colour:
    if value.startswith("#"):
        return (*(int(value[i:i + 2], 16) for i in (1, 3, 5)), 1.0)
    red, green, blue, *alpha = (float(part) for part in re.findall(r"[\d.]+", value))
    return (red, green, blue, alpha[0] if alpha else 1.0)


def over(top: Colour, below: Colour) -> Colour:
    alpha = top[3]
    return (*(top[i] * alpha + below[i] * (1 - alpha) for i in range(3)), 1.0)


def luminance(colour: Colour) -> float:
    parts = [c / 255 / 12.92 if c / 255 <= .04045 else ((c / 255 + .055) / 1.055) ** 2.4 for c in colour[:3]]
    return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]


def contrast(text: Colour, below: Colour) -> float:
    light, dark = sorted((luminance(over(text, below)), luminance(below)), reverse=True)
    return (light + .05) / (dark + .05)


def styles() -> str:
    return "\n".join((CSS / name).read_text(encoding="utf-8") for name in ("styles.css", "motion.css"))


def themes() -> dict[str, dict[str, str]]:
    text = (CSS / "variables.css").read_text(encoding="utf-8")
    blocks = {name: dict(re.findall(r"--([\w-]+): ([^;]+);", body))
              for name, body in re.findall(r"^(:root|\.th-\w+) \{(.*?)^\}", text, re.S | re.M)}
    return {name: {**blocks[":root"], **values} for name, values in blocks.items()}


class DashboardThemeTests(unittest.TestCase):
    def test_there_are_three_themes(self) -> None:
        self.assertEqual(set(themes()), {":root", ".th-lime", ".th-dark"})

    def test_text_is_readable_on_every_surface(self) -> None:
        for theme, values in themes().items():
            colour = {name: read(value) for name, value in values.items() if value.startswith(("#", "rgb"))}
            pairs = [(text, below) for below in ("page", "card", "hover") for text in ("ink", "muted")]
            pairs += [(text, below) for below in ("page", "card")
                      for text in ("rise", "fall", "long-text", "short-text", "warn-text")]
            # A selected period card and the dark box on the page of trading plans.
            pairs += [("hero-long", "card"), ("hero-short", "card"), ("long", "inverse"), ("short", "inverse")]
            pairs += [("inverse-text", "inverse"), ("bar-text", "bar"), ("bar-muted", "bar"),
                      ("on-accent", "accent"), *(("on-colour", mark) for mark in ("long", "short", "run-ok", "run-bad", "lavender"))]
            # The latest price and the measured change on the chart, and the levels of Fibonacci.
            pairs += [("card", mark) for mark in ("rise", "fall")]
            pairs += [(name, "card") for name in colour if name.startswith("draw-")]
            for text, below in pairs:
                with self.subTest(theme=theme, text=text, below=below):
                    self.assertGreaterEqual(contrast(colour[text], colour[below]), 4.5)
            # The top of the page is a colour with glows, so its text has to work on each of them.
            for glow in ("glow-warm", "glow-cool", "glow-soft", "hero"):
                below = over(colour[glow], colour["hero"])
                for text in ("ink", "hero-muted", "hero-warn", "hero-long", "hero-short"):
                    with self.subTest(theme=theme, text=text, below=glow):
                        self.assertGreaterEqual(contrast(colour[text], below), 4.5)
                for text in ("rise-deep", "fall-deep"):
                    with self.subTest(theme=theme, text=text, below=f"hero-card on {glow}"):
                        self.assertGreaterEqual(contrast(colour[text], over(colour["hero-card"], below)), 4.5)

    def test_a_change_is_readable_at_every_depth(self) -> None:
        for theme, values in themes().items():
            for side in ("rise", "fall"):
                tint = tuple(float(part) for part in values[f"{side}-tint"].split(","))
                for below in ("card", "hover"):
                    for depth in (.1, .2, .3):
                        with self.subTest(theme=theme, side=side, below=below, depth=depth):
                            tag = over((*tint, depth), read(values[below]))
                            self.assertGreaterEqual(contrast(read(values[f"{side}-deep"]), tag), 4.5)

    def test_marks_and_edges_of_controls_stand_out(self) -> None:
        for theme, values in themes().items():
            for mark in ("line-strong", "run-ok", "run-bad", "ema"):
                with self.subTest(theme=theme, mark=mark):
                    self.assertGreaterEqual(contrast(read(values[mark]), read(values["card"])), 3)

    def test_the_styles_take_their_colours_from_the_tokens(self) -> None:
        # The three theme buttons show the colours of the other themes. A mask needs any solid colour.
        lines = [line for line in styles().splitlines()
                 if not line.startswith(".theme-choice") and "mask-image" not in line]
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^v)][^)]*\)", "\n".join(lines)), [])

    def test_the_styles_use_only_known_tokens(self) -> None:
        text = styles()
        known = set(themes()[":root"]) | set(re.findall(r"--([\w-]+):", text))
        self.assertEqual(set(re.findall(r"var\(--([\w-]+)", text)) - known, set())


if __name__ == "__main__":
    unittest.main()
