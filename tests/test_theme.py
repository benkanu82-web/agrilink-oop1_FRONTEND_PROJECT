"""Theme tests (no Qt needed): both modes are complete, readable and build a valid stylesheet."""
import re
import unittest

from agrilink.gui import theme


def _luminance(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class ThemeTests(unittest.TestCase):
    def test_both_modes_have_the_same_keys(self):
        self.assertEqual(set(theme.LIGHT), set(theme.DARK))

    def test_stylesheet_is_complete(self):
        for mode in ("light", "dark"):
            css = theme.build_stylesheet(mode)
            self.assertNotIn("$", css, "an unfilled colour placeholder is left")
            self.assertEqual(css.count("{"), css.count("}"))
            self.assertNotIn("0.16", css)                       # Qt wants rgba alpha as 0-255 or a percentage

    def test_every_colour_is_valid(self):
        for mode, palette in theme.PALETTES.items():
            for key, value in palette.items():
                self.assertRegex(value, r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$", f"{mode}.{key}")

    def test_text_is_readable(self):
        for mode, c in theme.PALETTES.items():
            self.assertGreaterEqual(_contrast(c["text"], c["bg"]), 7, mode)
            self.assertGreaterEqual(_contrast(c["text"], c["surface"]), 7, mode)
            self.assertGreaterEqual(_contrast(c["on_primary"], c["primary"]), 4.5, f"{mode} button text")
            self.assertGreaterEqual(_contrast(c["on_danger"], c["danger"]), 4.5, f"{mode} delete button")
            self.assertGreaterEqual(_contrast(c["primary_text"], c["surface"]), 4.5, f"{mode} green text")
            self.assertGreaterEqual(_contrast(c["muted"], c["bg"]), 4.5, f"{mode} muted text")
            self.assertGreaterEqual(_contrast(c["sel_text"], c["sel_bg"]), 7, f"{mode} selected row")

    def test_object_names_used_by_the_screens_are_styled(self):
        css = theme.build_stylesheet("light")
        for name in ("secondary", "danger", "card", "header", "loginBanner", "h2", "strong", "code",
                     "cardValue", "cardTitle", "bigTitle", "error", "brand"):
            self.assertIn("#" + name, css, name)


if __name__ == "__main__":
    unittest.main()
