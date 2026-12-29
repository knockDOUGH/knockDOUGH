#!/usr/bin/env python3
"""Draw the profile graphics and write the game's data.

Reads GH_USER and GH_TOKEN from the environment. Writes assets/*.svg (shown in
README.md) and site/data.json (read by the game in site/index.html).
Standard library only.
"""
import json
import math
import os
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

# Neon line art on a black panel, the same in GitHub's light and dark themes.
# Each kind of chart has its own colours. Only the calendar, the game and the
# Play card use the scale from few contributions (blue) to many (red).
NEON = ["#2aa8ff", "#39ff14", "#f4ff1f", "#ff9a1f", "#ff3322"]
WEEKDAY, YEARS = "#4dffdb", "#ff6ec7"
LANGUAGES = {"JavaScript": "#c9a6ff", "CSS": "#c8f4ff", "C#": "#ffa8bd", "HTML": "#ffd9b8", "PHP": "#a8ffcf"}
BRIGHT, LINE, INK, DIM, GRID, PANEL = "#39ff14", "#1c7a34", "#d9ffd6", "#7fb586", "#123a1d", "#050a06"

CARD_CSS = f"""
svg{{font-family:{FONT};font-variant-numeric:tabular-nums}}
.box{{fill:{PANEL};stroke:{LINE}}}
.big{{fill:{PANEL};stroke:{BRIGHT};stroke-width:3;paint-order:stroke;font-weight:700;letter-spacing:1px}}
.text{{fill:{INK};font-size:13px}} .dim{{fill:{DIM};font-size:12px}}
.title{{fill:{BRIGHT};font-size:13px;font-weight:600}}
.line{{fill:{PANEL};stroke-width:1.5;stroke-linejoin:round}}
"""


# ---------- data ----------

def graphql(query, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                 "User-Agent": "profile-graphics",
                 # Which day a contribution falls on; the Action would otherwise use UTC.
                 "Time-Zone": "America/Los_Angeles"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def fetch_days(login):
    """[(date, count)] for the last year, oldest first."""
    data = graphql("""query($login: String!) { user(login: $login) {
        contributionsCollection { contributionCalendar { weeks {
          contributionDays { date contributionCount } } } } } }""", login=login)
    weeks = data["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [(date.fromisoformat(d["date"]), d["contributionCount"])
            for week in weeks for d in week["contributionDays"]]


def fetch_years(login):
    """{year: contributions} for every year since the first one."""
    first = graphql("""query($login: String!) { user(login: $login) {
        contributionsCollection { contributionYears } } }""", login=login)
    years = sorted(first["user"]["contributionsCollection"]["contributionYears"])
    parts = " ".join(f"""y{year}: contributionsCollection(
        from: "{year}-01-01T00:00:00Z", to: "{year}-12-31T23:59:59Z") {{
          contributionCalendar {{ totalContributions }} }}""" for year in years)
    data = graphql(f"query($login: String!) {{ user(login: $login) {{ {parts} }} }}", login=login)
    return {year: data["user"][f"y{year}"]["contributionCalendar"]["totalContributions"] for year in years}


# ---------- 3D calendar ----------

def sunday_first(day):
    return (day.weekday() + 1) % 7


def tint(color, amount=.2):
    """The colour laid thinly over the panel."""
    mix = (round(int(color[i:i + 2], 16) * amount + int(PANEL[i:i + 2], 16) * (1 - amount)) for i in (1, 3, 5))
    return "#" + "".join(f"{part:02x}" for part in mix)


def points(*xy):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)


def calendar_svg(days, width, week_step, day_step, tallest):
    """Isometric blocks, one per day, with a dough ball hopping along each week's peak.

    week_step and day_step are how far one week or one day moves on screen.
    Heights use a log scale, so one huge day does not flatten the rest.
    """
    offset = sunday_first(days[0][0])
    cells = [((i + offset) // 7, (i + offset) % 7, day, count)
             for i, (day, count) in enumerate(days)]
    weeks = cells[-1][0] + 1
    top_count = max(max(count for *_, count in cells), 1)
    left = 7 * -day_step[0] + (width - weeks * week_step[0] - 7 * -day_step[0]) / 2
    head = tallest + 42
    height = head + weeks * week_step[1] + 7 * day_step[1] + 26

    def at(week, day, up=0.0):
        return (left + week * week_step[0] + day * day_step[0],
                head + week * week_step[1] + day * day_step[1] - up)

    def level(count):
        return math.log1p(count) / math.log1p(top_count)

    css = [f"svg{{font-family:{FONT}}}.m{{font-size:11px;fill:{DIM}}}.z{{fill:none;stroke:{GRID};stroke-width:.7}}",
           ".b{stroke-width:1;stroke-linejoin:round;transform-box:fill-box;transform-origin:50% 100%;animation:rise .5s ease-out both}",
           "@keyframes rise{from{transform:scaleY(0)}}"]
    # Tinted, slightly see-through faces: the lines behind stay faint.
    css += [f".n{i}{{fill:{tint(color)};fill-opacity:.85;stroke:{color}}}" for i, color in enumerate(NEON)]
    blocks, months, peaks = [], [], {}
    gap = 0.1
    for week, day, when, count in cells:
        lo_w, hi_w, lo_d, hi_d = week + gap, week + 1 - gap, day + gap, day + 1 - gap
        up = 4 + (tallest - 4) * level(count) if count else 0
        if count >= peaks.get(week, (-1,))[0]:
            peaks[week] = (count, at(week + .5, day + .5, up))
        roof = points(at(lo_w, lo_d, up), at(hi_w, lo_d, up), at(hi_w, hi_d, up), at(lo_w, hi_d, up))
        if not count:
            blocks.append(f'<polygon class="z" points="{roof}"/>')
        else:
            glow = min(int(level(count) * len(NEON)), len(NEON) - 1)
            front = points(at(lo_w, hi_d, up), at(hi_w, hi_d, up), at(hi_w, hi_d), at(lo_w, hi_d))
            side = points(at(hi_w, lo_d, up), at(hi_w, hi_d, up), at(hi_w, hi_d), at(hi_w, lo_d))
            blocks.append(f'<g class="b n{glow}" style="animation-delay:{week * 12}ms">'
                          f'<polygon points="{front}"/><polygon points="{side}"/>'
                          f'<polygon points="{roof}"/></g>')
        if when.day == 1 and week < weeks - 1:
            x, y = at(week, 7)
            months.append(f'<text class="m" x="{x:.0f}" y="{y + 15:.0f}">{when:%b}</text>')

    # The ball: the outer group slides sideways, the inner one bounces.
    stops = [peaks[week][1] for week in range(0, weeks, 3)]
    if (weeks - 1) % 3:
        stops.append(peaks[weeks - 1][1])
    slide, bounce = [], []
    travel = 88  # percent of the loop spent hopping; the rest is a pause
    for i, (x, y) in enumerate(stops):
        when = travel * i / (len(stops) - 1)
        slide.append(f"{when:.2f}%{{transform:translateX({x:.1f}px)}}")
        bounce.append(f"{when:.2f}%{{transform:translateY({y:.1f}px);animation-timing-function:ease-out}}")
        if i + 1 < len(stops):
            apex = min(y, stops[i + 1][1]) - 24
            middle = when + travel / (len(stops) - 1) / 2
            bounce.append(f"{middle:.2f}%{{transform:translateY({apex:.1f}px);animation-timing-function:ease-in}}")
    x, y = stops[-1]
    slide.append(f"100%{{transform:translateX({x:.1f}px)}}")
    bounce.append(f"100%{{transform:translateY({y:.1f}px)}}")
    css += [f"@keyframes slide{{{''.join(slide)}}}@keyframes bounce{{{''.join(bounce)}}}",
            f".sl{{transform:translateX({x:.1f}px);animation:slide 14s linear 1.2s infinite both}}",
            f".bo{{transform:translateY({y:.1f}px);animation:bounce 14s linear 1.2s infinite both}}",
            "@media (prefers-reduced-motion:reduce){.b,.sl,.bo{animation:none}}"]
    ball = (f'<g class="sl"><g class="bo"><g fill="none" stroke="{BRIGHT}" stroke-width="1.5" stroke-linecap="round">'
            f'<circle cy="-8" r="11" stroke-width="4" opacity=".2"/><circle cy="-8" r="8" fill="{PANEL}"/>'
            '<path d="M-2.6-10v1M2.6-10v1M-3-6q3 2.6 6 0"/></g></g></g>')
    legend = f'<text class="m" x="20" y="{height - 16:.0f}">Fewer</text>'
    for i, color in enumerate(NEON):
        legend += (f'<rect class="n{i}" x="{56 + i * 16}" y="{height - 26:.0f}" width="11" height="11" rx="2"/>')
    legend += f'<text class="m" x="{60 + len(NEON) * 16}" y="{height - 16:.0f}">More</text>'
    total = sum(count for *_, count in cells)
    # Crop the empty sky, leaving room for the highest hop.
    sky = max(0, min(y for _, y in stops) - 44)
    sky = min(sky, head - 8)
    height -= sky
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height:.0f}" '
            f'viewBox="0 {sky:.0f} {width} {height:.0f}" role="img" aria-label="{total:,} contributions as 3D blocks">'
            f'<style>{"".join(css)}</style>'
            f'<rect x=".5" y="{sky + .5:.1f}" width="{width - 1}" height="{height - 1:.0f}" rx="10" fill="{PANEL}" stroke="{LINE}"/>'
            f'{"".join(blocks)}{"".join(months)}{legend}{ball}</svg>\n')


# ---------- cards ----------

def card(label, body, height=168):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="{height}" '
            f'viewBox="0 0 400 {height}" role="img" aria-label="{escape(label)}">'
            f'<style>{CARD_CSS}</style>'
            f'<rect class="box" x=".5" y=".5" width="399" height="{height - 1}" rx="10"/>{body}</svg>\n')


def text(x, y, value, cls="text", size=None, anchor=None):
    extra = (f' font-size="{size}"' if size else "") + (f' text-anchor="{anchor}"' if anchor else "")
    return f'<text class="{cls}" x="{x}" y="{y}"{extra}>{escape(str(value))}</text>'


def pretty(day):
    return f"{day:%b} {day.day}"


def stats_card(days):
    total = sum(count for _, count in days)
    active = sum(1 for _, count in days if count)
    best_day, best_count = max(days, key=lambda item: item[1])
    body = text(20, 30, "Last 12 months", "title") + text(20, 84, f"{total:,}", "big", 44)
    body += text(20, 106, "contributions", "dim")
    rows = [("Busiest day", f"{pretty(best_day)} ({best_count:,})"), ("Active days", f"{active} of {len(days)}"),
            ("Average active day", f"{total / max(active, 1):.0f} contributions")]
    for i, (name, value) in enumerate(rows):
        body += text(200, 48 + i * 40, name, "dim") + text(200, 65 + i * 40, value)
    return card(f"{total:,} contributions in the last 12 months, {active} active days", body)


def years_card(years):
    total, best = sum(years.values()), max(years.values()) or 1
    body = text(20, 30, "All time", "title") + text(20, 84, f"{total:,}", "big", 44)
    body += text(20, 106, f"contributions since {min(years)}", "dim")
    step = 200 / len(years)
    for i, (year, count) in enumerate(years.items()):
        tall = max(2, 96 * count / best)
        x = 180 + i * step
        body += (f'<rect class="line" style="fill:{tint(YEARS)}" stroke="{YEARS}" x="{x:.1f}" '
                 f'y="{136 - tall:.1f}" width="{step - 5:.1f}" height="{tall:.1f}" rx="2"/>')
        if i in (0, len(years) - 1):
            body += text(f"{x + step / 2 - 2:.0f}", 153, f"\u2019{year % 100}", "dim", anchor="middle")
    return card(f"{total:,} contributions since {min(years)}", body)


def facts_card(days, years):
    counts = sorted((count for _, count in days), reverse=True)
    total, running, half = sum(counts) or 1, 0, 0
    while running < total / 2:
        running += counts[half]
        half += 1
    weekend = sum(count for day, count in days if day.weekday() > 4) / total
    this_year = max(years)
    facts = [(f"{half}", "days made half my year"), (f"{weekend:.0%}", "happens on weekends"),
             (f"{years[this_year] / sum(years.values()):.0%}", f"of all time was in {this_year}")]
    if years.get(this_year - 1):
        facts.append((f"{years[this_year] / years[this_year - 1]:.1f}\u00d7", f"{this_year} vs {this_year - 1}"))
    body = text(20, 30, "Odd facts", "title")
    for i, (value, label) in enumerate(facts):
        x, y = 20 + i % 2 * 180, 70 + i // 2 * 60
        body += text(x, y, value, "big", 30) + text(x, y + 20, label, "dim")
    return card("Odd facts: " + "; ".join(f"{value} {label}" for value, label in facts), body)


def streaks(days):
    """(current, longest). Today without a contribution does not end a streak."""
    longest = run = 0
    for _, count in days:
        run = run + 1 if count else 0
        longest = max(longest, run)
    current = 0
    for i, (_, count) in enumerate(reversed(days)):
        if count:
            current += 1
        elif i:
            break
    return current, longest


def streak_card(days):
    current, longest = streaks(days)
    weekday = [0] * 7
    for day, count in days:
        weekday[sunday_first(day)] += count
    peak = max(max(weekday), 1)
    body = text(20, 30, "Streak", "title") + text(20, 84, current, "big", 44)
    body += text(20, 106, "day in a row" if current == 1 else "days in a row", "dim")
    body += text(20, 138, f"Longest: {longest} days")
    body += text(200, 30, "By weekday", "title")
    for i, count in enumerate(weekday):
        tall = max(3, 88 * count / peak)
        strong = .5 if count == peak else .15
        body += f'<rect class="line" style="fill:{tint(WEEKDAY, strong)}" stroke="{WEEKDAY}" x="{200 + i * 26}" y="{136 - tall:.1f}" width="18" height="{tall:.1f}" rx="3"/>'
        body += text(209 + i * 26, 153, "SMTWTFS"[i], "dim", anchor="middle")
    return card(f"Current streak {current} days, longest {longest} days", body)


def languages_card(history):
    """One bar per year of public work, split by language."""
    totals = {}
    for year in history.values():
        for name, lines in year.items():
            totals[name] = totals.get(name, 0) + lines
    top = max(sum(year.values()) for year in history.values())
    body = text(20, 30, "Public code I wrote, in lines", "title")
    for i, (year, languages) in enumerate(history.items()):
        x, y = 62.0, 46 + i * 25
        body += text(20, y + 13, year, "dim")
        for name, lines in sorted(languages.items(), key=lambda item: -item[1]):
            width = 268 * lines / top
            if name in LANGUAGES and width >= 3:
                color = LANGUAGES[name]
                body += (f'<rect class="line" style="fill:{tint(color)}" stroke="{color}" x="{x:.1f}" y="{y}" '
                         f'width="{width - 3:.1f}" height="16" rx="2"/>')
            x += width
        body += text(f"{x + 4:.0f}", y + 13, f"{sum(languages.values()):,}", "dim")
    for i, (name, color) in enumerate(LANGUAGES.items()):
        x, y = 20 + i % 3 * 124, 137 + i // 3 * 18
        body += (f'<circle class="line" style="fill:{tint(color)}" stroke="{color}" cx="{x + 5}" cy="{y - 4}" r="4.5"/>'
                 + text(x + 16, y, f"{name} {totals.get(name, 0):,}", "dim"))
    return card("Lines I added to public repos: " + ", ".join(f"{n} {totals.get(n, 0):,}" for n in LANGUAGES), body)


def play_card():
    """Links to the game. The ball drops and flattens the tower on a loop."""
    css = """
.d{animation:drop 2.6s infinite both}.s{transform-origin:300px 138px;animation:squash 2.6s infinite both}
@keyframes drop{0%{transform:translateY(-96px);animation-timing-function:ease-in}
30%{transform:translateY(46px);animation-timing-function:ease-out}42%{transform:translateY(22px);animation-timing-function:ease-in}
54%,88%{transform:translateY(46px);opacity:1}96%,100%{transform:translateY(46px);opacity:0}}
@keyframes squash{0%,27%{transform:none}33%,88%{transform:scale(1.25,.12)}100%{transform:none}}
@media (prefers-reduced-motion:reduce){.d,.s{animation:none}}"""
    body = f"<style>{css}</style>" + text(20, 30, "Knock the dough", "title")
    body += text(20, 68, "Play my year", "big", 26)
    body += text(20, 94, "Throw dough at my contributions", "dim") + text(20, 111, "and flatten as many as you can.", "dim")
    body += ('<rect x="20" y="126" width="76" height="26" rx="13" class="line" stroke="#39ff14"/>'
             '<text x="58" y="143" text-anchor="middle" font-size="12" font-weight="600" fill="#39ff14">Play</text>')
    for x, tall, i in ((235, 34, 1), (262, 52, 2), (316, 44, 3), (343, 26, 0)):
        body += f'<rect x="{x}" y="{138 - tall}" width="22" height="{tall}" rx="2" class="line" style="fill:{tint(NEON[i])}" stroke="{NEON[i]}"/>'
    body += f'<rect class="s line" x="289" y="72" width="22" height="66" rx="2" style="fill:{tint(NEON[4])}" stroke="{NEON[4]}"/>'
    body += (f'<g class="d"><g fill="none" stroke="{BRIGHT}" stroke-width="1.5" stroke-linecap="round">'
             f'<circle cx="300" cy="72" r="13" fill="{PANEL}"/><path d="M296 69v2M304 69v2M295.5 76q4.5 4 9 0"/></g></g>')
    return card("Play a game: knock down my contributions with dough", body)


def main():
    login = os.environ["GH_USER"]
    days, years = fetch_days(login), fetch_years(login)
    history = json.loads((ROOT / "scripts/public-languages.json").read_text())["years"]
    files = {
        "assets/calendar.svg": calendar_svg(days, 804, (12.8, 3.6), (-8.6, 6.0), 100),
        "assets/calendar-compact.svg": calendar_svg(days[-(25 * 7 + sunday_first(days[-1][0]) + 1):],
                                                    400, (12.2, 4.2), (-8.6, 6.6), 90),
        "assets/stats.svg": stats_card(days),
        "assets/streak.svg": streak_card(days),
        "assets/languages.svg": languages_card(history),
        "assets/years.svg": years_card(years),
        "assets/facts.svg": facts_card(days, years),
        "assets/play.svg": play_card(),
        "site/data.json": json.dumps({"login": login, "start": days[0][0].isoformat(),
                                      "counts": [count for _, count in days]}) + "\n",
    }
    for name, content in files.items():
        (ROOT / name).write_text(content)
        print(f"wrote {name} ({len(content):,} bytes)")


if __name__ == "__main__":
    main()
