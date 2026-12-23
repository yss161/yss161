#!/usr/bin/env python3
"""Generate the GitHub contribution activity graph used by the profile README.

Fetches the contribution calendar from the GitHub GraphQL API and renders two
SVGs (dark + light) with the same colors as the rest of the profile cards.
Only uses the Python standard library, so it runs on a bare `ubuntu-latest`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import date
from xml.sax.saxutils import escape

W, H = 860, 220
PAD_L, PAD_R, PAD_T, PAD_B = 46, 22, 48, 32

THEMES = {
    "dark": {
        "bg": "#0D1117",
        "border": "#21262D",
        "grid": "#21262D",
        "text": "#C9D1D9",
        "muted": "#8FA8C0",
        "title": "#38BDF8",
        "line": "#38BDF8",
        "area": "#1E4A6E",
        "point": "#FFFFFF",
    },
    "light": {
        "bg": "#FFFFFF",
        "border": "#D8DEE4",
        "grid": "#EAEEF2",
        "text": "#24292F",
        "muted": "#6E7781",
        "title": "#0369A1",
        "line": "#0369A1",
        "area": "#BAE6FD",
        "point": "#FFFFFF",
    },
}

FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,'PingFang SC','Microsoft YaHei',sans-serif"


def fetch_calendar(login: str) -> list[dict]:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN / GH_TOKEN 未设置")
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"login": login}}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "activity-graph-svg",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise SystemExit(f"GraphQL 错误: {payload['errors']}")
    weeks = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    return days


def nice_scale(max_value: int) -> tuple[int, int]:
    """Return (axis_max, tick_step) so the chart has 3-5 grid lines."""
    if max_value <= 0:
        return 4, 1
    raw = max_value / 4
    magnitude = 10 ** (len(str(int(raw))) - 1) if raw >= 1 else 1
    for factor in (1, 2, 2.5, 5, 10):
        step = max(1, int(factor * magnitude))
        if step * 4 >= max_value:
            break
    axis_max = ((max_value + step - 1) // step) * step
    while axis_max // step < 3:
        step = max(1, step // 2)
        axis_max = ((max_value + step - 1) // step) * step
    return axis_max, step


def render(days: list[dict], theme_name: str) -> str:
    c = THEMES[theme_name]
    values = [int(d["contributionCount"]) for d in days]
    dates = [date.fromisoformat(d["date"]) for d in days]
    n = len(values)
    total = sum(values)
    max_value = max(values) if values else 0
    axis_max, step = nice_scale(max_value)

    plot_w = W - PAD_L - PAD_R
    plot_h = H - PAD_T - PAD_B
    base_y = PAD_T + plot_h

    def x_at(i: int) -> float:
        return PAD_L + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)

    def y_at(v: int) -> float:
        return PAD_T + plot_h * (1 - v / axis_max)

    pts = [(x_at(i), y_at(v)) for i, v in enumerate(values)]
    line_points = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area_d = (
        f"M {pts[0][0]:.1f} {base_y:.1f} "
        + " ".join(f"L {x:.1f} {y:.1f}" for x, y in pts)
        + f" L {pts[-1][0]:.1f} {base_y:.1f} Z"
    )
    first_label = f"{dates[0].month}/{dates[0].day}"
    last_label = f"{dates[-1].month}/{dates[-1].day}"
    title = f"最近 {n} 天的贡献"
    subtitle = f"{first_label} – {last_label} · 共 {total} 次" if n else ""

    parts: list[str] = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" role="img" aria-label="{escape(title)}，{escape(subtitle)}">'
    )
    parts.append(
        f"<defs><linearGradient id=\"area-{theme_name}\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\">"
        f"<stop offset=\"0\" stop-color=\"{c['area']}\" stop-opacity=\"0.75\"/>"
        f"<stop offset=\"1\" stop-color=\"{c['area']}\" stop-opacity=\"0\"/>"
        "</linearGradient></defs>"
    )
    parts.append(
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" '
        f'fill="{c["bg"]}" stroke="{c["border"]}"/>'
    )
    parts.append(
        f'<g font-family="{FONT}">'
        f'<text x="{PAD_L}" y="27" font-size="15" font-weight="700" fill="{c["title"]}">{escape(title)}</text>'
        f'<text x="{W - PAD_R}" y="27" font-size="12" text-anchor="end" fill="{c["muted"]}">{escape(subtitle)}</text>'
    )

    # horizontal grid + y-axis labels
    tick = 0
    while tick <= axis_max:
        y = y_at(tick)
        parts.append(
            f'<line x1="{PAD_L}" y1="{y:.1f}" x2="{W - PAD_R}" y2="{y:.1f}" '
            f'stroke="{c["grid"]}" stroke-width="1" stroke-dasharray="{"0" if tick == 0 else "3 4"}"/>'
        )
        parts.append(
            f'<text x="{PAD_L - 8}" y="{y + 3.5:.1f}" font-size="10.5" text-anchor="end" '
            f'fill="{c["muted"]}">{tick}</text>'
        )
        tick += step

    # x-axis labels (about every 7 days, always include the last day)
    if n:
        step_x = max(1, round((n - 1) / 4))
        indices = list(range(0, n, step_x))
        if indices[-1] != n - 1:
            if n - 1 - indices[-1] < step_x / 2 and len(indices) > 1:
                indices[-1] = n - 1
            else:
                indices.append(n - 1)
        for i in indices:
            anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
            parts.append(
                f'<text x="{x_at(i):.1f}" y="{H - 11}" font-size="10.5" text-anchor="{anchor}" '
                f'fill="{c["muted"]}">{dates[i].month}/{dates[i].day}</text>'
            )

    parts.append(f'<path d="{area_d}" fill="url(#area-{theme_name})"/>')
    parts.append(
        f'<polyline points="{line_points}" fill="none" stroke="{c["line"]}" '
        f'stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    for (x, y), v in zip(pts, values):
        if v == max_value and max_value > 0:
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{c["point"]}" '
                f'stroke="{c["line"]}" stroke-width="2"/>'
            )
    parts.append("</g></svg>")
    return "".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default=os.environ.get("GITHUB_REPOSITORY", "").split("/")[0])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--out-dir", default="dist")
    ap.add_argument("--data", help="本地 JSON 文件（离线测试用，格式同 contributionCalendar）")
    args = ap.parse_args()

    if args.data:
        with open(args.data, encoding="utf-8") as f:
            days = json.load(f)
    else:
        if not args.user:
            raise SystemExit("缺少 --user 或 GITHUB_REPOSITORY")
        days = fetch_calendar(args.user)

    days = days[-args.days :] if args.days > 0 else days
    if not days:
        raise SystemExit("没有拿到贡献数据")
    os.makedirs(args.out_dir, exist_ok=True)
    for theme in ("dark", "light"):
        path = os.path.join(args.out_dir, f"activity-graph-{theme}.svg")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(render(days, theme))
        print(f"wrote {path} ({len(days)} days)")


if __name__ == "__main__":
    sys.exit(main())