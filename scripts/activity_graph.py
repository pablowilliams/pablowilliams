"""Draws the contribution activity graph as an SVG committed to this repo.

Standard library only, by deliberate choice, and for a second reason here:
this replaces a third-party image service that started answering 402 when its
host ran out of quota. A picture on a profile page should not depend on
somebody else's billing, so the file is generated and committed rather than
hotlinked.

Fetching and drawing are kept apart so the drawing can be tested without a
network, which is the rule the rest of this repository follows.
"""

import json
import os
import sys
import urllib.request
from datetime import date, timedelta

USER = os.environ.get("GH_USER", "pablowilliams")
TOKEN = os.environ.get("GH_TOKEN", "")
OUT = os.environ.get("GH_OUT", "activity-graph.svg")

# Tokyo Night, matching the rest of the profile.
BG = "#1a1b27"
LINE = "#bf91f3"
ACCENT = "#70a5fd"
TEXT = "#c0caf5"
MUTED = "#565f89"
GRID = "#2a2e45"

WIDTH, HEIGHT = 880, 270
PAD_L, PAD_R, PAD_T, PAD_B = 48, 20, 70, 34

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch(login=USER, token=TOKEN):
    """Pull the contribution calendar. The only network call in this file."""
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "profile-activity-graph",
            "Authorization": "Bearer " + token,
        },
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        payload = json.load(response)
    if "errors" in payload:
        raise SystemExit("GitHub returned errors: %s" % payload["errors"])
    calendar = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = []
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            days.append((day["date"], int(day["contributionCount"])))
    return days


def longest_streak(days):
    """The longest run of consecutive days with at least one contribution.

    Counted on dates rather than on list position, so a gap in the data is a
    broken streak rather than an invisible join.
    """
    best = run = 0
    previous = None
    for iso, count in days:
        current = date.fromisoformat(iso)
        if count > 0:
            contiguous = previous is not None and current - previous == timedelta(days=1)
            run = run + 1 if contiguous else 1
            best = max(best, run)
            previous = current
        else:
            run = 0
            previous = None
    return best


def current_streak(days):
    """The run of contributing days ending at the last day in the data.

    A quiet day today does not end a streak, because the day is not over. A
    quiet day before that does.
    """
    if not days:
        return 0
    trimmed = list(days)
    if trimmed and trimmed[-1][1] == 0:
        trimmed = trimmed[:-1]
    run = 0
    previous = None
    for iso, count in reversed(trimmed):
        current = date.fromisoformat(iso)
        if count == 0:
            break
        if previous is not None and previous - current != timedelta(days=1):
            break
        run += 1
        previous = current
    return run


def _smooth(values, window=7):
    """A trailing mean, so the line reads as a trend rather than as noise."""
    out = []
    for i in range(len(values)):
        chunk = values[max(0, i - window + 1): i + 1]
        out.append(sum(chunk) / len(chunk))
    return out


def _escape(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render(days, login=USER, today=None):
    """Draw the SVG. No network, no clock unless one is handed in."""
    if not days:
        raise ValueError("no contribution data to draw")

    counts = [c for _, c in days]
    total = sum(counts)
    busiest = max(c for _, c in days)
    smoothed = _smooth(counts)
    ceiling = max(smoothed) or 1

    plot_w = WIDTH - PAD_L - PAD_R
    plot_h = HEIGHT - PAD_T - PAD_B

    def x_at(i):
        return PAD_L + (plot_w * i / (len(days) - 1) if len(days) > 1 else 0)

    def y_at(value):
        return PAD_T + plot_h - (plot_h * value / ceiling)

    points = [(x_at(i), y_at(v)) for i, v in enumerate(smoothed)]
    line = " ".join("%.1f,%.1f" % p for p in points)
    area = "%.1f,%.1f " % (PAD_L, PAD_T + plot_h) + line + " %.1f,%.1f" % (
        x_at(len(days) - 1),
        PAD_T + plot_h,
    )

    parts = []
    parts.append(
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img" aria-label="Contribution activity for %s">'
        % (WIDTH, HEIGHT, WIDTH, HEIGHT, _escape(login))
    )
    parts.append(
        '<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%%" stop-color="%s" stop-opacity="0.55"/>'
        '<stop offset="100%%" stop-color="%s" stop-opacity="0.02"/>'
        "</linearGradient></defs>" % (LINE, LINE)
    )
    parts.append(
        '<rect width="%d" height="%d" rx="10" fill="%s"/>' % (WIDTH, HEIGHT, BG)
    )

    # Heading, and the three figures that are worth stating.
    parts.append(
        '<text x="%d" y="26" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
        'font-size="15" font-weight="600">Contribution activity</text>' % (PAD_L, TEXT)
    )
    summary = "%d contributions   ·   busiest day %d   ·   longest streak %d days" % (
        total,
        busiest,
        longest_streak(days),
    )
    parts.append(
        '<text x="%d" y="26" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
        'font-size="12" text-anchor="end">%s</text>'
        % (WIDTH - PAD_R, MUTED, _escape(summary))
    )
    # The axis is a seven-day mean, not a daily count, and the summary quotes a
    # daily figure. Saying so next to the title stops the two reading as a
    # contradiction.
    stamp = (today or date.today()).strftime("%d %B %Y")
    parts.append(
        '<text x="%d" y="44" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
        'font-size="11">contributions a day, seven-day mean &#183; rebuilt %s</text>'
        % (PAD_L, MUTED, _escape(stamp))
    )

    # Horizontal guides, labelled in contributions a day.
    for fraction in (0, 0.5, 1.0):
        y = PAD_T + plot_h - plot_h * fraction
        parts.append(
            '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" stroke-width="1"/>'
            % (PAD_L, y, WIDTH - PAD_R, y, GRID)
        )
        parts.append(
            '<text x="%d" y="%.1f" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
            'font-size="10" text-anchor="end">%.0f</text>'
            % (PAD_L - 8, y + 3, MUTED, ceiling * fraction)
        )

    parts.append('<polygon points="%s" fill="url(#fill)"/>' % area)
    parts.append(
        '<polyline points="%s" fill="none" stroke="%s" stroke-width="2" '
        'stroke-linejoin="round" stroke-linecap="round"/>' % (line, LINE)
    )

    # Mark the peak of the line that is actually drawn. Marking the busiest
    # single day here would put a dot at a height the eye reads as the mean,
    # which is a different and much smaller number.
    peak = smoothed.index(max(smoothed))
    parts.append(
        '<circle cx="%.1f" cy="%.1f" r="3.5" fill="%s"/>'
        % (x_at(peak), y_at(smoothed[peak]), ACCENT)
    )

    # One tick per month, taken from the data rather than assumed.
    seen = set()
    for i, (iso, _) in enumerate(days):
        month = iso[:7]
        if month in seen:
            continue
        seen.add(month)
        label = date.fromisoformat(iso).strftime("%b")
        parts.append(
            '<text x="%.1f" y="%d" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
            'font-size="10" text-anchor="middle">%s</text>'
            % (x_at(i), HEIGHT - 12, MUTED, label)
        )

    parts.append("</svg>")
    return "\n".join(parts)


def main():
    if not TOKEN:
        raise SystemExit("GH_TOKEN is required")
    days = fetch()
    svg = render(days)
    with open(OUT, "w", encoding="utf-8") as handle:
        handle.write(svg + "\n")
    print(
        "wrote %s: %d days, %d contributions, longest streak %d, current streak %d"
        % (OUT, len(days), sum(c for _, c in days), longest_streak(days), current_streak(days)),
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
