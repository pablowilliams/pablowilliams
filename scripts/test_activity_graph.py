"""Tests for the activity graph. No network, by the same rule as the rest.

The streak arithmetic is the part worth testing: it is easy to write
something that looks right and quietly counts a gap as contiguous, and the
number goes on a public page.

Run with: python3 -m unittest discover -s scripts
"""

import unittest
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import activity_graph as ag


def series(counts, start="2026-01-01"):
    """Consecutive days from `start`, one entry per count given."""
    first = date.fromisoformat(start)
    return [((first + timedelta(days=i)).isoformat(), c) for i, c in enumerate(counts)]


class TestLongestStreak(unittest.TestCase):
    def test_no_contributions_is_no_streak(self):
        self.assertEqual(ag.longest_streak(series([0, 0, 0])), 0)

    def test_a_single_day_counts(self):
        self.assertEqual(ag.longest_streak(series([0, 1, 0])), 1)

    def test_it_takes_the_longest_run_not_the_last(self):
        self.assertEqual(ag.longest_streak(series([1, 1, 1, 0, 1, 1])), 3)

    def test_a_gap_in_the_dates_breaks_the_run(self):
        """Two contributing days a week apart are not a two-day streak."""
        days = [("2026-01-01", 1), ("2026-01-08", 1)]
        self.assertEqual(ag.longest_streak(days), 1)

    def test_a_whole_year_of_work_is_one_long_streak(self):
        self.assertEqual(ag.longest_streak(series([2] * 365)), 365)


class TestCurrentStreak(unittest.TestCase):
    def test_it_counts_back_from_the_end(self):
        self.assertEqual(ag.current_streak(series([0, 1, 1, 1])), 3)

    def test_a_quiet_final_day_does_not_end_it(self):
        """The last day in the calendar is today, and today is not over."""
        self.assertEqual(ag.current_streak(series([1, 1, 1, 0])), 3)

    def test_a_quiet_day_before_that_does_end_it(self):
        self.assertEqual(ag.current_streak(series([1, 1, 0, 0])), 0)

    def test_empty_data_is_zero_not_a_crash(self):
        self.assertEqual(ag.current_streak([]), 0)


class TestRender(unittest.TestCase):
    def setUp(self):
        self.days = series([i % 9 for i in range(365)])

    def test_it_produces_parseable_svg(self):
        root = ET.fromstring(ag.render(self.days, today=date(2026, 12, 25)))
        self.assertTrue(root.tag.endswith("svg"))
        self.assertEqual(root.get("width"), str(ag.WIDTH))

    def test_it_states_the_real_total(self):
        svg = ag.render(self.days, today=date(2026, 12, 25))
        self.assertIn("%d contributions" % sum(c for _, c in self.days), svg)

    def test_it_states_the_real_busiest_day(self):
        svg = ag.render(self.days, today=date(2026, 12, 25))
        self.assertIn("busiest day %d" % max(c for _, c in self.days), svg)

    def test_the_line_has_a_point_for_every_day(self):
        svg = ag.render(self.days, today=date(2026, 12, 25))
        root = ET.fromstring(svg)
        polyline = root.find(".//{http://www.w3.org/2000/svg}polyline")
        self.assertEqual(len(polyline.get("points").split()), len(self.days))

    def test_a_flat_empty_year_still_draws(self):
        """Dividing by a maximum of zero would be the obvious way to crash."""
        svg = ag.render(series([0] * 60), today=date(2026, 12, 25))
        ET.fromstring(svg)

    def test_no_data_is_refused_rather_than_drawn_blank(self):
        with self.assertRaises(ValueError):
            ag.render([])

    def test_a_name_with_markup_in_it_is_escaped(self):
        svg = ag.render(self.days, login='a<b>&"', today=date(2026, 12, 25))
        ET.fromstring(svg)  # would raise if the markup leaked through
        self.assertNotIn("a<b>", svg)

    def test_one_month_label_per_month(self):
        svg = ag.render(self.days, today=date(2026, 12, 25))
        months = len({iso[:7] for iso, _ in self.days})
        root = ET.fromstring(svg)
        labels = [
            t.text
            for t in root.findall(".//{http://www.w3.org/2000/svg}text")
            if t.get("text-anchor") == "middle"
        ]
        self.assertEqual(len(labels), months)

    def test_the_stamp_is_the_date_it_is_given(self):
        svg = ag.render(self.days, today=date(2026, 3, 4))
        self.assertIn("04 March 2026", svg)


if __name__ == "__main__":
    unittest.main()
