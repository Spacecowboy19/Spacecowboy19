#!/usr/bin/env python3
"""Generate a custom GitHub stats card (light + dark SVG) via the GraphQL API."""

import datetime
import html
import json
import os
import urllib.request

LOGIN = os.environ.get("STATS_LOGIN", "Spacecowboy19")
TOKEN = os.environ["METRICS_TOKEN"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    name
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


def render(t, user):
    W, H, PAD = 800, 392, 24
    FONT = "Courier New, monospace"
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

    # heatmap data
    weeks = calendar["weeks"]
    max_day = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=0)

    def level(n):
        if n == 0 or max_day == 0:
            return 0
        q = n / max_day
        return 1 if q <= 0.25 else 2 if q <= 0.5 else 3 if q <= 0.75 else 4

    out = []
    out.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'font-family="{FONT}">'
    )
    out.append(f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>')

    # header
    out.append(f'<text x="{PAD}" y="{PAD+18}" font-size="18" font-weight="bold" fill="{t["accent"]}">&#9618; GITHUB STATS</text>')
    out.append(f'<text x="{W-PAD}" y="{PAD+18}" font-size="12" fill="{t["dim"]}" text-anchor="end">@{e(LOGIN)}</text>')
    out.append(f'<line x1="{PAD}" y1="{PAD+30}" x2="{W-PAD}" y2="{PAD+30}" stroke="{t["border"]}"/>')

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
        out.append(f'<text x="{x}" y="112" font-size="26" font-weight="bold" fill="{t["accent"]}">{value}</text>')
        out.append(f'<text x="{x}" y="132" font-size="10" letter-spacing="1.5" fill="{t["dim"]}">{label}</text>')

    # languages
    out.append(f'<text x="{PAD}" y="172" font-size="11" letter-spacing="2" fill="{t["dim"]}">TOP LANGUAGES</text>')
    bar_y, bar_h, bar_w = 182, 10, W - 2 * PAD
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
        out.append(f'<circle cx="{lx+5}" cy="209" r="4.5" fill="{color}"/>')
        out.append(f'<text x="{lx+14}" y="213" font-size="11" fill="{t["text"]}">{e(label)}</text>')
        lx += 14 + len(label) * 7 + 22

    # contribution heatmap
    out.append(f'<text x="{PAD}" y="252" font-size="11" letter-spacing="2" fill="{t["dim"]}">CONTRIBUTIONS — LAST YEAR</text>')
    out.append(f'<text x="{W-PAD}" y="252" font-size="11" fill="{t["dim"]}" text-anchor="end">{total_contrib:,} total</text>')

    x0, y0, cell, gap = PAD + 28, 274, 10, 3
    step = cell + gap
    for i, day_name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="{PAD}" y="{y0 + i * step + 9}" font-size="9" fill="{t["dim"]}">{day_name}</text>')

    prev_month = None
    for wi, week in enumerate(weeks):
        days = week["contributionDays"]
        month = datetime.date.fromisoformat(days[0]["date"]).month
        if month != prev_month:
            label = datetime.date.fromisoformat(days[0]["date"]).strftime("%b")
            out.append(f'<text x="{x0 + wi * step}" y="{y0 - 8}" font-size="9" fill="{t["dim"]}">{label}</text>')
            prev_month = month
        for day in days:
            di = datetime.date.fromisoformat(day["date"]).weekday()
            di = (di + 1) % 7  # convert Mon=0 to Sun=0
            color = t["cells"][level(day["contributionCount"])]
            out.append(
                f'<rect x="{x0 + wi * step}" y="{y0 + di * step}" width="{cell}" height="{cell}" rx="2" fill="{color}"/>'
            )

    out.append(
        f'<text x="{W-PAD}" y="{H-10}" font-size="9" fill="{t["dim"]}" text-anchor="end">'
        f'updated {datetime.date.today().isoformat()}</text>'
    )
    out.append('</svg>')
    return "\n".join(out)


def main():
    user = fetch()
    os.makedirs("assets", exist_ok=True)
    for name, theme in THEMES.items():
        with open(f"assets/stats.{name}.svg", "w") as f:
            f.write(render(theme, user))
        print(f"wrote assets/stats.{name}.svg")


if __name__ == "__main__":
    main()
