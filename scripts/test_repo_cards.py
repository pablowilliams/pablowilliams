"""Tests for the repository cards. No network.

The brace rule matters most here. These cards are drawn from repository
descriptions, which are free text, and the chess bot runs str.format() over
the README. A brace that reaches the SVG would not break the README directly,
but the same cleaning function guards both, so it is held to the rule here.
"""

import unittest
import xml.etree.ElementTree as ET

import repo_cards as rc


def repo(**kwargs):
    base = {
        "name": "touchstone",
        "description": "An assistant that refuses to state unverified numbers.",
        "language": "Python",
        "stars": 3,
        "forks": 1,
    }
    base.update(kwargs)
    return base


class TestClean(unittest.TestCase):
    def test_braces_are_stripped(self):
        self.assertNotIn("{", rc.clean("a {brace} here"))
        self.assertNotIn("}", rc.clean("a {brace} here"))

    def test_markup_is_escaped(self):
        self.assertEqual(rc.clean('<b>&"'), "&lt;b&gt;&amp;&quot;")

    def test_whitespace_is_collapsed(self):
        self.assertEqual(rc.clean("a   b\n\nc"), "a b c")

    def test_none_is_empty(self):
        self.assertEqual(rc.clean(None), "")


class TestWrap(unittest.TestCase):
    def test_short_text_is_one_line(self):
        self.assertEqual(rc.wrap("a short one"), ["a short one"])

    def test_it_never_exceeds_the_line_limit(self):
        lines = rc.wrap("word " * 80)
        self.assertLessEqual(len(lines), 2)

    def test_a_truncated_description_says_so(self):
        lines = rc.wrap("word " * 80)
        self.assertTrue(lines[-1].endswith("…"))

    def test_text_that_fits_is_not_marked_truncated(self):
        lines = rc.wrap("just a few words")
        self.assertFalse(lines[-1].endswith("…"))

    def test_empty_text_gives_no_lines(self):
        self.assertEqual(rc.wrap(""), [])

    def test_lines_respect_the_width(self):
        for line in rc.wrap("alpha beta gamma delta epsilon zeta eta theta iota"):
            self.assertLessEqual(len(line), 54)


class TestRender(unittest.TestCase):
    def test_it_produces_parseable_svg(self):
        root = ET.fromstring(rc.render(repo()))
        self.assertTrue(root.tag.endswith("svg"))

    def test_the_name_is_shown(self):
        self.assertIn("touchstone", rc.render(repo()))

    def test_a_description_with_markup_cannot_break_the_svg(self):
        svg = rc.render(repo(description='</text><script>alert(1)</script>'))
        ET.fromstring(svg)
        self.assertNotIn("<script>", svg)

    def test_a_description_with_braces_leaves_none_behind(self):
        svg = rc.render(repo(description="uses {placeholders} inside"))
        self.assertNotIn(chr(123), svg)
        self.assertNotIn(chr(125), svg)

    def test_a_repo_with_no_description_still_draws(self):
        ET.fromstring(rc.render(repo(description="")))

    def test_a_repo_with_no_language_still_draws(self):
        svg = rc.render(repo(language=""))
        ET.fromstring(svg)

    def test_zero_stars_are_not_printed(self):
        """A card reading 'star 0' is noise, not information."""
        svg = rc.render(repo(stars=0, forks=0))
        self.assertNotIn("★", svg)
        self.assertNotIn("⑂", svg)

    def test_stars_are_printed_when_there_are_some(self):
        self.assertIn("★ 3", rc.render(repo(stars=3)))

    def test_an_unknown_language_gets_the_neutral_colour(self):
        svg = rc.render(repo(language="Brainfuck"))
        self.assertIn(rc.MUTED, svg)

    def test_a_known_language_gets_its_own_colour(self):
        self.assertIn(rc.LANGUAGE_COLOUR["Python"], rc.render(repo(language="Python")))

    def test_every_pinned_repo_name_is_a_safe_filename(self):
        for name in rc.REPOS:
            self.assertNotIn("/", name)
            self.assertNotIn("..", name)


if __name__ == "__main__":
    unittest.main()
