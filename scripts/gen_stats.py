#!/usr/bin/env python3
"""Generate custom GitHub stats + project cards (light + dark SVG) via the GraphQL API."""

import datetime
import html
import json
import math
import os
import urllib.request

LOGIN = os.environ.get("STATS_LOGIN", "Spacecowboy19")
TOKEN = os.environ["METRICS_TOKEN"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount date } }
      }
    }
    pinnedItems(first: 6, types: REPOSITORY) {
      nodes {
        ... on Repository {
          name description stargazerCount forkCount
          primaryLanguage { name color }
        }
      }
    }
    recent: repositories(first: 4, orderBy: {field: PUSHED_AT, direction: DESC},
                         ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes {
        name description stargazerCount forkCount
        primaryLanguage { name color }
      }
    }
  }
}
"""

THEMES = {
    "light": {
        "bg": "#ffffff", "border": "#d0d7de", "text": "#1f2328",
        "dim": "#656d76", "accent": "#0e7a3d", "faint": "#eaeef2",
        "cells": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
    },
    "dark": {
        "bg": "#0a0f0a", "border": "#1f6f33", "text": "#e6edf3",
        "dim": "#7d8590", "accent": "#00ff41", "faint": "#161b22",
        "cells": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
    },
}

QUOTES = [
    ("Talk is cheap. Show me the code.", "Linus Torvalds"),
    ("First, solve the problem. Then, write the code.", "John Johnson"),
    ("Make it work, make it right, make it fast.", "Kent Beck"),
    ("Simplicity is the soul of efficiency.", "Austin Freeman"),
    ("Code is like humor. When you have to explain it, it's bad.", "Cory House"),
    ("Programs must be written for people to read, and only incidentally for machines to execute.", "Harold Abelson"),
    ("The best error message is the one that never shows up.", "Thomas Fuchs"),
    ("Code never lies, comments sometimes do.", "Ron Jeffries"),
    ("Stay hungry, stay foolish.", "Steve Jobs"),
    ("while (alive) { learn(); }", "Space Cowboy"),
]

FONT = "Courier New, monospace"
W, PAD = 800, 24


def fetch():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": f"{LOGIN}-stats-card",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if "errors" in payload:
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def shade(hex_color, factor):
    """Darken a #rrggbb color by factor (0-1)."""
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(
        *(min(255, int(c * factor)) for c in (r, g, b))
    )


def iso_tower(x, y, h, top_color, out):
    """Append an isometric tower (top rhombus + two side faces)."""
    TW2, TH2 = 7, 3.5  # half tile width/height
    if h > 0:
        left, right = shade(top_color, 0.72), shade(top_color, 0.5)
        out.append(f'<polygon points="{x-TW2},{y-h+TH2} {x},{y-h+TH2*2} {x},{y+TH2*2} {x-TW2},{y+TH2}" fill="{left}"/>')
        out.append(f'<polygon points="{x},{y-h+TH2*2} {x+TW2},{y-h+TH2} {x+TW2},{y+TH2} {x},{y+TH2*2}" fill="{right}"/>')
    out.append(f'<polygon points="{x},{y-h} {x+TW2},{y-h+TH2} {x},{y-h+TH2*2} {x-TW2},{y-h+TH2}" fill="{top_color}"/>')


def render_stats(t, user):
    e = html.escape
    repos = user["repositories"]
    stars = sum(n["stargazerCount"] for n in repos["nodes"])
    followers = user["followers"]["totalCount"]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    total_contrib = calendar["totalContributions"]

    # language aggregation
    langs = {}
    for node in repos["nodes"]:
        for edge in node["languages"]["edges"]:
            name = edge["node"]["name"]
            entry = langs.setdefault(name, [0, edge["node"]["color"] or "#8b949e"])
            entry[0] += edge["size"]
    lang_total = sum(v[0] for v in langs.values()) or 1
    top_langs = sorted(langs.items(), key=lambda kv: -kv[1][0])[:5]

    # isometric calendar data (last 26 weeks)
    cells = []
    for i, week in enumerate(calendar["weeks"][-26:]):
        for d in week["contributionDays"]:
            j = (datetime.date.fromisoformat(d["date"]).weekday() + 1) % 7  # Sun=0
            cells.append((i, j, d["contributionCount"]))
    max_day = max((c for _, _, c in cells), default=0)

    def level(n):
        if n == 0 or max_day == 0:
            return 0
        q = n / max_day
        return 1 if q <= 0.25 else 2 if q <= 0.5 else 3 if q <= 0.75 else 4

    def tower_h(n):
        return 0 if n == 0 or max_day == 0 else 6 + 32 * (n / max_day) ** 0.6

    # center the iso grid horizontally
    diag = [i - j for i, j, _ in cells]
    cx = W / 2 - (max(diag) + min(diag)) * 7 / 2
    grid_y = 262

    H = int(grid_y + (26 + 6) * 3.5 + 62)

    out = []
    out.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'font-family="{FONT}">'
    )
    out.append(f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>')

    # numbers row
    stats = [
        ("REPOSITORIES", f"{repos['totalCount']:,}"),
        ("STARS", f"{stars:,}"),
        ("FOLLOWERS", f"{followers:,}"),
        ("CONTRIBUTIONS / YEAR", f"{total_contrib:,}"),
    ]
    cell_w = (W - 2 * PAD) / 4
    for i, (label, value) in enumerate(stats):
        x = PAD + i * cell_w
        out.append(f'<text x="{x}" y="72" font-size="26" font-weight="bold" fill="{t["accent"]}">{value}</text>')
        out.append(f'<text x="{x}" y="92" font-size="10" letter-spacing="1.5" fill="{t["dim"]}">{label}</text>')

    # languages
    out.append(f'<text x="{PAD}" y="132" font-size="11" letter-spacing="2" fill="{t["dim"]}">TOP LANGUAGES</text>')
    bar_y, bar_h, bar_w = 142, 10, W - 2 * PAD
    out.append(f'<clipPath id="barclip"><rect x="{PAD}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/></clipPath>')
    out.append(f'<g clip-path="url(#barclip)"><rect x="{PAD}" y="{bar_y}" width="{bar_w}" height="{bar_h}" fill="{t["faint"]}"/>')
    bx = PAD
    for name, (size, color) in top_langs:
        w = bar_w * size / lang_total
        out.append(f'<rect x="{bx:.1f}" y="{bar_y}" width="{w:.1f}" height="{bar_h}" fill="{color}"/>')
        bx += w
    out.append('</g>')
    lx = PAD
    for name, (size, color) in top_langs:
        pct = size / lang_total * 100
        label = f"{name} {pct:.1f}%"
        out.append(f'<circle cx="{lx+5}" cy="169" r="4.5" fill="{color}"/>')
        out.append(f'<text x="{lx+14}" y="173" font-size="11" fill="{t["text"]}">{e(label)}</text>')
        lx += 14 + len(label) * 7 + 22

    # 3D contribution calendar
    out.append(f'<text x="{PAD}" y="212" font-size="11" letter-spacing="2" fill="{t["dim"]}">CONTRIBUTIONS — LAST 26 WEEKS</text>')
    out.append(f'<text x="{W-PAD-160}" y="212" font-size="10" fill="{t["dim"]}" text-anchor="end">Less</text>')
    for li in range(5):
        out.append(f'<rect x="{W-PAD-152+li*13}" y="204" width="10" height="10" rx="2" fill="{t["cells"][li]}"/>')
    out.append(f'<text x="{W-PAD-76}" y="212" font-size="10" fill="{t["dim"]}">More</text>')

    for i, j, count in sorted(cells, key=lambda c: (c[0] + c[1], c[1])):
        x = cx + (i - j) * 7
        y = grid_y + (i + j) * 3.5
        iso_tower(x, y, tower_h(count), t["cells"][level(count)], out)

    # daily quote + updated
    quote, author = QUOTES[int(datetime.date.today().strftime("%j")) % len(QUOTES)]
    out.append(f'<text x="{W/2}" y="{H-26}" font-size="11" font-style="italic" fill="{t["dim"]}" text-anchor="middle">&#8220;{e(quote)}&#8221; — {e(author)}</text>')
    out.append(
        f'<text x="{W-PAD}" y="{H-10}" font-size="9" fill="{t["dim"]}" text-anchor="end">'
        f'updated {datetime.date.today().isoformat()}</text>'
    )
    out.append('</svg>')
    return "\n".join(out)


def render_projects(t, user):
    e = html.escape
    pinned = [n for n in user["pinnedItems"]["nodes"] if n]
    repos = pinned or [n for n in user["recent"]["nodes"] if n]
    repos = repos[:6]
    if not repos:
        return None

    cols, CW, CH, GAP = 2, 356, 84, 20
    rows = math.ceil(len(repos) / cols)
    H = PAD * 2 + rows * CH

    out = []
    out.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'font-family="{FONT}">'
    )
    for idx, repo in enumerate(repos):
        col, row = idx % cols, idx // cols
        x = PAD + col * (CW + GAP)
        y = PAD + row * CH
        out.append(f'<rect x="{x+0.5}" y="{y+0.5}" width="{CW-1}" height="{CH-12}" rx="10" fill="{t["bg"]}" stroke="{t["border"]}"/>')
        out.append(f'<text x="{x+16}" y="{y+24}" font-size="14" font-weight="bold" fill="{t["accent"]}">{e(repo["name"])}</text>')
        desc = (repo["description"] or "").strip()
        if len(desc) > 52:
            cut = desc[:52].rsplit(" ", 1)[0]
            line1, line2 = cut, desc[len(cut):].strip()[:52]
            if len(desc[len(cut):].strip()) > 52:
                line2 = line2.rsplit(" ", 1)[0] + "…"
            out.append(f'<text x="{x+16}" y="{y+42}" font-size="11" fill="{t["dim"]}">{e(line1)}</text>')
            out.append(f'<text x="{x+16}" y="{y+56}" font-size="11" fill="{t["dim"]}">{e(line2)}</text>')
        else:
            out.append(f'<text x="{x+16}" y="{y+44}" font-size="11" fill="{t["dim"]}">{e(desc)}</text>')
        my = y + CH - 18
        mx = x + 16
        lang = repo["primaryLanguage"]
        if lang:
            out.append(f'<circle cx="{mx+5}" cy="{my-3}" r="4.5" fill="{lang["color"] or "#8b949e"}"/>')
            out.append(f'<text x="{mx+14}" y="{my}" font-size="11" fill="{t["dim"]}">{e(lang["name"])}</text>')
            mx += 14 + len(lang["name"]) * 7 + 20
        out.append(f'<text x="{mx}" y="{my}" font-size="11" fill="{t["dim"]}">&#9733; {repo["stargazerCount"]:,}</text>')
        mx += 30 + len(f"{repo['stargazerCount']:,}") * 7 + 18
        out.append(f'<text x="{mx}" y="{my}" font-size="11" fill="{t["dim"]}">forks {repo["forkCount"]:,}</text>')
    out.append('</svg>')
    return "\n".join(out)


def main():
    user = fetch()
    os.makedirs("assets", exist_ok=True)
    for name, theme in THEMES.items():
        with open(f"assets/stats.{name}.svg", "w") as f:
            f.write(render_stats(theme, user))
        projects = render_projects(theme, user)
        if projects:
            with open(f"assets/projects.{name}.svg", "w") as f:
                f.write(projects)
        print(f"wrote assets/stats.{name}.svg and projects card")


if __name__ == "__main__":
    main()
