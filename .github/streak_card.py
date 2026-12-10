"""Draws streak-dark.svg and streak-light.svg from your GitHub contribution calendar.

Usage: GH_TOKEN=... GH_USER=... python3 .github/streak_card.py
       python3 .github/streak_card.py test   # self-check of the streak math
"""
import json
import os
import sys
import urllib.request
from datetime import date, timedelta


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GH_TOKEN']}"},
    )
    body = json.load(urllib.request.urlopen(req, timeout=60))
    if "errors" in body:
        sys.exit(f"GitHub API error: {body['errors']}")
    return body["data"]


def fetch_days(login):
    """{date: count} for every day from your first contribution year until today (UTC)."""
    years = gql(
        "query($l:String!){user(login:$l){contributionsCollection{contributionYears}}}", l=login
    )["user"]["contributionsCollection"]["contributionYears"]
    q = """query($l:String!,$f:DateTime!,$t:DateTime!){user(login:$l){contributionsCollection(from:$f,to:$t){
           contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    days = {}
    for y in years:
        cal = gql(q, l=login, f=f"{y}-01-01T00:00:00Z", t=f"{y}-12-31T23:59:59Z")
        for w in cal["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[date.fromisoformat(d["date"])] = d["contributionCount"]
    return days


def stats(days, today):
    """Total, first contribution day, current streak (n, start, end), longest streak (n, start, end)."""
    active = sorted(d for d, c in days.items() if c > 0 and d <= today)
    total = sum(c for d, c in days.items() if d <= today)
    first = active[0] if active else today
    longest, run_start, prev = (0, today, today), None, None
    for d in active:
        run_start = d if prev is None or d - prev != timedelta(1) else run_start
        n = (d - run_start).days + 1
        if n > longest[0]:
            longest = (n, run_start, d)
        prev = d
    # A day with no contributions yet doesn't break the streak until it's over.
    end = today if days.get(today, 0) > 0 else today - timedelta(1)
    start = end
    while days.get(start, 0) > 0:
        start -= timedelta(1)
    n = (end - start).days
    current = (n, start + timedelta(1), end) if n else (0, today, today)
    return total, first, current, longest


def fmt(d, today):
    return f"{d:%b} {d.day}" + (f", {d.year}" if d.year != today.year else "")


def rng(a, b, today):
    return fmt(a, today) if a == b else f"{fmt(a, today)} - {fmt(b, today)}"


THEMES = {
    "dark": dict(text="#FEFEFE", muted="#9E9E9E", accent="#FB8C00", line="#E4E2E2"),
    "light": dict(text="#151515", muted="#464646", accent="#FB8C00", line="#E4E2E2"),
}


def svg(total, first, current, longest, today, t):
    font = "font-family='\"Segoe UI\", Ubuntu, sans-serif' text-anchor='middle'"
    def col(x, num, label, sub, label_color, num_y=79, label_y=124, sub_y=146):
        return (f"<text x='{x}' y='{num_y}' {font} font-weight='700' font-size='28' fill='{t['text']}'>{num:,}</text>"
                f"<text x='{x}' y='{label_y}' {font} font-weight='{700 if label_color == t['accent'] else 400}' font-size='14' fill='{label_color}'>{label}</text>"
                f"<text x='{x}' y='{sub_y}' {font} font-size='12' fill='{t['muted']}'>{sub}</text>")
    return f"""<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 495 195' width='495' height='195'>
<mask id='ring'><rect width='495' height='195' fill='white'/><circle cx='247.5' cy='32' r='13' fill='black'/></mask>
<line x1='165' y1='28' x2='165' y2='170' stroke='{t['line']}' stroke-opacity='0.5'/>
<line x1='330' y1='28' x2='330' y2='170' stroke='{t['line']}' stroke-opacity='0.5'/>
<circle cx='247.5' cy='71' r='40' fill='none' stroke='{t['accent']}' stroke-width='5' mask='url(#ring)'/>
<path d='M247.5 20c-1 4-8 8-8 15a8 8 0 0 0 16 0c0-4-2-6-3-8 0 3-2 5-4 5 1-4 0-8-1-12z' fill='{t['accent']}'/>
{col(82.5, total, 'Total Contributions', fmt(first, today) + ' - Present', t['text'])}
{col(247.5, current[0], 'Current Streak', rng(current[1], current[2], today), t['accent'], label_y=136, sub_y=161)}
{col(412.5, longest[0], 'Longest Streak', rng(longest[1], longest[2], today) if longest[0] else '-', t['text'])}
</svg>
"""


def selftest():
    d = lambda s: date.fromisoformat(s)
    today = d("2026-12-09")
    days = {d("2026-12-01"): 2, d("2026-12-02"): 1, d("2026-12-03"): 0, d("2026-12-04"): 3,
            d("2026-12-05"): 1, d("2026-12-06"): 1, d("2026-12-07"): 1, d("2026-12-08"): 4, d("2026-12-09"): 0}
    total, first, cur, lng = stats(days, today)
    assert total == 13 and first == d("2026-12-01")
    assert cur == (5, d("2026-12-04"), d("2026-12-08")), cur  # today empty: streak still alive
    assert lng == (5, d("2026-12-04"), d("2026-12-08")), lng
    days[d("2026-12-08")] = 0
    assert stats(days, today)[2] == (0, today, today)  # yesterday empty: streak broken
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        selftest()
        sys.exit()
    today = date.today()  # runner clock is UTC, same as the calendar
    s = stats(fetch_days(os.environ["GH_USER"]), today)
    for name, theme in THEMES.items():
        with open(f"streak-{name}.svg", "w") as f:
            f.write(svg(*s, today, theme))
    print("total=%d current=%d longest=%d" % (s[0], s[2][0], s[3][0]))
