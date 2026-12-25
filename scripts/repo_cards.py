"""Draws a pin card per repository and commits them.

The third card service this profile relied on went down: github-readme-stats
answers 503 DEPLOYMENT_PAUSED for everyone, which put seven broken images in
the Shipped section at once. Two others had already gone to 402. The pattern
is clear enough to stop repeating, so the cards are drawn here.

Standard library only. Fetching and drawing are kept apart so the drawing is
tested without a network.

Repository names and descriptions are other people's data as far as this
script is concerned, even when the owner is us: they are escaped for XML and
stripped of braces at the seam, because the chess bot runs str.format() over
the README and a stray brace crashes it.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

USER = os.environ.get("GH_USER", "pablowilliams")
TOKEN = os.environ.get("GH_TOKEN", "")
OUT_DIR = os.environ.get("GH_CARD_DIR", "cards")

# The repositories pinned in the Shipped section, in the order they appear.
REPOS = [
    "touchstone",
    "longstop",
    "stratum-analytics",
    "signalops",
    "pipelinepulse",
    "coinlark",
    "calibration-portfolio",
]

BG = "#1a1b27"
BORDER = "#2a2e45"
TITLE = "#70a5fd"
TEXT = "#c0caf5"
MUTED = "#565f89"
ICON = "#bf91f3"

WIDTH, HEIGHT = 400, 120

# Language colours, as GitHub uses them. Only the ones that appear here, so
# an unknown language gets a neutral dot rather than a wrong one.
LANGUAGE_COLOUR = {
    "Python": "#3572A5",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "R": "#198CE7",
    "Jupyter Notebook": "#DA5B0B",
    "Shell": "#89e051",
    "Go": "#00ADD8",
    "Rust": "#dea584",
}


def api(path):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "profile-repo-cards",
            **({"Authorization": "Bearer " + TOKEN} if TOKEN else {}),
        },
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def fetch(user=USER, repos=REPOS):
    """Collect what each card needs. The only network calls in this file."""
    out = []
    for name in repos:
        try:
            data = api("/repos/%s/%s" % (user, name))
        except urllib.error.HTTPError as exc:
            # A repository that has been renamed or made private should not
            # take the whole run down, and should not be drawn from stale
            # guesses either.
            print("skipping %s: %s" % (name, exc), file=sys.stderr)
            continue
        out.append(
            {
                "name": data["name"],
                "description": data.get("description") or "",
                "language": data.get("language") or "",
                "stars": data.get("stargazers_count", 0),
                "forks": data.get("forks_count", 0),
            }
        )
    return out


def clean(text):
    """Strip braces and collapse whitespace, then escape for XML."""
    text = re.sub(r"[{}]", "", text or "")
    text = " ".join(text.split())
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def wrap(text, width=54, lines=2):
    """Break a description into at most `lines`, ending with an ellipsis.

    Measured in characters rather than in pixels, which is crude but has no
    dependency and no font metrics to get wrong. The width is chosen so the
    longest plausible line still fits the card.
    """
    words = text.split()
    out, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if len(candidate) <= width:
            current = candidate
            continue
        out.append(current)
        current = word
        if len(out) == lines:
            break
    if current and len(out) < lines:
        out.append(current)
    if not out:
        return []
    consumed = len(" ".join(out).split())
    if consumed < len(words):
        last = out[-1]
        out[-1] = (last[: width - 1].rstrip() + "…") if last else "…"
    return out


def render(repo):
    """One card. No network, no clock."""
    name = clean(repo["name"])
    description = clean(repo["description"])
    language = clean(repo["language"])
    colour = LANGUAGE_COLOUR.get(repo["language"], MUTED)

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img" aria-label="%s">'
        % (WIDTH, HEIGHT, WIDTH, HEIGHT, name)
    ]
    parts.append(
        '<rect x="0.5" y="0.5" width="%0.1f" height="%0.1f" rx="8" fill="%s" stroke="%s"/>'
        % (WIDTH - 1, HEIGHT - 1, BG, BORDER)
    )
    # The repository icon, drawn rather than fetched.
    parts.append(
        '<path transform="translate(18,20) scale(0.9)" fill="%s" d="M2 2.5A2.5 2.5 0 0 1 '
        '4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 1 1 '
        '0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 0 1-1.072 1.05A2.495 2.495 0 0 1 2 '
        '11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z"/>' % ICON
    )
    parts.append(
        '<text x="42" y="32" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
        'font-size="15" font-weight="600">%s</text>' % (TITLE, name)
    )

    y = 58
    for line in wrap(description):
        parts.append(
            '<text x="18" y="%d" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
            'font-size="12">%s</text>' % (y, TEXT, line)
        )
        y += 17

    footer = HEIGHT - 18
    x = 18
    if language:
        parts.append('<circle cx="%d" cy="%d" r="5" fill="%s"/>' % (x + 5, footer - 4, colour))
        parts.append(
            '<text x="%d" y="%d" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
            'font-size="12">%s</text>' % (x + 16, footer, TEXT, language)
        )
        x += 24 + 7 * len(language)

    for glyph, value in (("★", repo["stars"]), ("⑂", repo["forks"])):
        if not value:
            continue
        parts.append(
            '<text x="%d" y="%d" fill="%s" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
            'font-size="12">%s %d</text>' % (x, footer, MUTED, glyph, value)
        )
        x += 34 + 7 * len(str(value))

    parts.append("</svg>")
    return "\n".join(parts)


def main():
    repos = fetch()
    if not repos:
        raise SystemExit("no repositories could be read; refusing to erase the cards")
    os.makedirs(OUT_DIR, exist_ok=True)
    for repo in repos:
        path = os.path.join(OUT_DIR, repo["name"] + ".svg")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(render(repo) + "\n")
        print("wrote %s" % path, file=sys.stderr)


if __name__ == "__main__":
    main()
