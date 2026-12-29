#!/usr/bin/env python3
"""Draw the last 53 weeks of GitHub contributions as a redwood grove.

One tree is one week. Its height is the week's total (log scale) and its seven
layers of foliage are the seven days, Sunday at the top: the busier the day, the
denser and darker its leaves. Standard library only.

  GITHUB_TOKEN=... python grove.py --user kunjalp --out grove
  python grove.py --days days.json --out grove      # {"2026-01-04": 3, ...}
"""
import argparse, datetime as dt, json, math, os, random, urllib.request

W, H, GROUND = 880, 326, 236
LEFT, STEP, WEEKS = 26, 15.9, 53
MAX_TREE = 208
LEAF = 1.4

THEMES = {
    "light": dict(leaf=[["#86a878", "#66895b", "#a3bf92"], ["#8dbb72", "#6f9f58", "#a9cf8e"],
                        ["#5f9f52", "#457f3e", "#7db56b"], ["#3a7d42", "#286133", "#569757"],
                        ["#1f5a33", "#123f23", "#377648"]],
                  rest=["#8fa383", "#6f8567", "#a9b99c"],
                  root=["#b08468", "#a67a5f", "#9c7056", "#56372a"],
                  bark=["#7f5442", "#4f3329", "#a87860"], soil=["#8a5a3e", "#75492f", "#a0704f", "#5f3a26"],
                  moss=["#7fae6b", "#679a57", "#97c17f"], needle=["#b9653f", "#cf8455"], stone=["#b3aca3", "#989188"],
                  slug=["#f2c94a", "#e0a92a", "#b67d14", "#fbe08a", "#6b4a16"], text="#57606a"),
    "dark": dict(leaf=[["#3d5c41", "#2c4631", "#4f7152"], ["#417348", "#305838", "#548a59"],
                       ["#579a58", "#417c46", "#70b26c"], ["#7dbf6d", "#5f9f56", "#98d485"],
                       ["#abe08e", "#86c46f", "#c6f0ac"]],
                 rest=["#374d3c", "#293b2e", "#475f4b"],
                 root=["#a67660", "#966853", "#865b48", "#35221a"],
                 bark=["#8b5f4c", "#50352b", "#b5846b"], soil=["#5e3f2e", "#4c3225", "#735039", "#3c281e"],
                 moss=["#4c7a47", "#3f683c", "#5e8e56"], needle=["#a45a3a", "#bd7850"], stone=["#6e6a66", "#59554f"],
                 slug=["#f5cd50", "#e0a92a", "#a97312", "#ffe79a", "#4a3310"], text="#8b949e"),
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


# Friendlier names for repos. Public repos not listed here appear under their own name.
NAMES = {
    "ucsc_dining_tracker": "Sammy's Palate", "kunjal-portfolio": "Portfolio website", "britishraj": "Heirloom",
    "ETC-project": "APPS Plausibility Checker", "apps-plausibility-checker": "APPS Plausibility Checker",
    "kunjalp": "GitHub profile", "fs-4-firmware": "Formula Slug firmware",
}
HIDE = {"lift-log"}


def query(token, q, **variables):
    req = urllib.request.Request("https://api.github.com/graphql",
                                 json.dumps({"query": q, "variables": variables}).encode(),
                                 {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors") or not (body.get("data") or {}).get("user"):
        raise SystemExit(f"GitHub API error: {body.get('errors') or 'user not found'}")
    return body["data"]["user"]["contributionsCollection"]


def fetch(user, token):
    cal = query(token, "query($u:String!){user(login:$u){contributionsCollection{contributionCalendar"
                       "{weeks{contributionDays{date contributionCount}}}}}}", u=user)["contributionCalendar"]
    return {d["date"]: d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]}


def fetch_projects(user, token):
    """Commits per day for each public repo: {name: {"2026-01-04": 3, ...}}. Private repos are never listed."""
    rows = query(token, "query($u:String!){user(login:$u){contributionsCollection{commitContributionsByRepository"
                        "(maxRepositories:100){repository{name isPrivate}contributions(first:100)"
                        "{nodes{occurredAt commitCount}}}}}}", u=user)["commitContributionsByRepository"]
    out = {}
    for row in rows:
        repo = row["repository"]
        if repo["isPrivate"] or repo["name"] in HIDE: continue
        days = out.setdefault(NAMES.get(repo["name"], repo["name"]), {})
        for n in row["contributions"]["nodes"]:
            day = n["occurredAt"][:10]; days[day] = days.get(day, 0) + n["commitCount"]
    return out


def first_sunday(today):
    return today - dt.timedelta(days=(today.weekday() + 1) % 7 + 7 * (WEEKS - 1))


def summary(counts, projects, today):
    """What the interactive version shows when you point at a tree."""
    weeks = []
    for i in range(WEEKS):
        days = [str(first_sunday(today) + dt.timedelta(7 * i + d)) for d in range(7)]
        per = {n: sum(p.get(d, 0) for d in days) for n, p in projects.items()}
        weeks.append({"start": days[0], "total": sum(counts.get(d, 0) for d in days),
                      "projects": sorted(([n, c] for n, c in per.items() if c), key=lambda x: -x[1])})
    return {"left": LEFT, "step": STEP, "width": W, "weeks": weeks}


def level(n):
    return 0 if n == 0 else 1 if n < 3 else 2 if n < 8 else 3 if n < 20 else 4


def lum(c):
    return sum(int(c[i:i + 2], 16) * w for i, w in ((1, .3), (3, .59), (5, .11)))


class Ink:
    """Collects little squares by colour and size. Each group is one path of zero-length
    square-capped strokes on a 0.1px grid, about 8 bytes a square. Dark colours go first."""
    def __init__(self): self.d = {}
    def sq(self, x, y, s, c): self.d.setdefault((c, s), []).append((round(x * 10), round(y * 10)))
    def out(self):
        o = ""
        for (c, s), pts in sorted(self.d.items(), key=lambda kv: (lum(kv[0][0]), kv[0])):
            px = py = 0; d = ""
            for x, y in pts:
                dx, dy = x - px, y - py; px, py = x, y
                d += f"m{dx}{'' if dy < 0 else ' '}{dy}h0"
            o += f'<path class="q" stroke="{c}" stroke-width="{round(s * 10)}" d="{d}"/>'
        return o


def ground_y(x):
    return GROUND + 2.2 * math.sin(x * .021) + 1.4 * math.sin(x * .057 + 1)


def fern(ink, x, gy, size, pal, rnd):
    """A sword fern: arching fronds with leaflets that shorten toward the tip."""
    n = rnd.choice((6, 7, 8))
    for j in range(n):
        a = -1 + 2 * j / (n - 1) + rnd.uniform(-.08, .08)
        ln = size * rnd.uniform(9, 12)
        c = pal[1] if j % 3 == 0 else pal[0]
        for m in range(15):
            q = m / 14
            fx, fy = x + a * ln * q * 1.05, gy - ln * (1.15 - .45 * abs(a)) * (q - .62 * q * q * (abs(a) + .25))
            leaf = 1.7 * size * (1 - q) ** .7 * (q > .12)
            ink.sq(fx, fy, .8, pal[1])
            ink.sq(fx - leaf * .5, fy - leaf * .7, .9, pal[2] if q > .5 else c); ink.sq(fx + leaf * .5, fy + leaf * .7, .9, c)


def tree(i, days, top, t):
    rnd = random.Random(f"tree{i}{days}")
    total = sum(days)
    x = LEFT + STEP * (i + .5) + rnd.uniform(-1.2, 1.2)
    gy = ground_y(x) + 2
    if total == 0:                      # a quiet week is a fern, not a gap
        ink = Ink()
        fern(ink, x, gy, rnd.uniform(.75, 1.15), t["leaf"][0], rnd)
        return x, 0, ink.out()
    k = math.log1p(total) / math.log1p(top)
    h = 30 + k * (MAX_TREE - 30)
    half = 5.5 + 13.5 * k ** 1.4
    tw = 1.1 + 5.0 * k ** 1.35
    b = t["bark"]
    # tapering trunk that swells into a buttressed base
    s = (f'<path fill="{b[0]}" d="M{x-.6:.1f} {gy-h+4:.1f}h1.2C{x+tw*.55:.1f} {gy-h*.62:.1f} {x+tw*.86:.1f} {gy-h*.36:.1f} {x+tw:.1f} {gy-h*.10:.1f}'
         f'Q{x+tw*1.12:.1f} {gy-3:.1f} {x+tw*1.95+1:.1f} {gy+3:.1f}H{x-tw*1.95-1:.1f}Q{x-tw*1.12:.1f} {gy-3:.1f} {x-tw:.1f} {gy-h*.10:.1f}'
         f'C{x-tw*.86:.1f} {gy-h*.36:.1f} {x-tw*.55:.1f} {gy-h*.62:.1f} {x-.6:.1f} {gy-h+4:.1f}z"/>')
    # deep vertical furrows, lit from the left, broken up so they read as fibrous bark
    dark = light = ""
    for _ in range(int(4 + 34 * k ** 1.6)):
        f = rnd.uniform(-.9, .9); q0 = rnd.random() ** 1.3 * .5; q1 = q0 + rnd.uniform(.05, .17)
        at = lambda q: (x + f * tw * (1 - q * .85) * (1 + .85 * max(0, .07 - q) / .07), gy + 1.5 - q * h)
        (x1, y1), (x2, y2) = at(q0), at(q1)
        seg = f"M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}"
        if rnd.random() < .62 + .25 * f: dark += seg
        else: light += seg
    s += (f'<g fill="none" stroke-width="{.5 + .35*k:.2f}" stroke-linecap="round"><path stroke="{b[1]}" d="{dark}"/>'
          f'<path stroke="{b[2]}" d="{light}"/></g>' if dark and light else "")
    # Coast redwood habit: a pointed tip, a crown that fills out fast and then stays
    # columnar, uneven limbs that dip and lift at the tip, sprays hanging below them,
    # and a bare lower trunk that gets longer as the tree gets taller.
    bare = .10 + .30 * k ** 1.3
    crown = h * (1 - bare)
    back, front = Ink(), Ink()
    limbs = max(14, round(crown / 2.7))
    for j in range(limbs):
        f = (j + .5) / limbs
        lv = level(days[min(6, int(f * 7))])
        pal = t["rest"] if lv == 0 else t["leaf"][lv]
        side = 1 if j % 2 else -1
        shape = min(1, (f / .5)) ** .72 * (1 - .38 * max(0, (f - .72) / .28))
        reach = half * (.03 + .97 * shape) * rnd.choice((.5, .68, .85, .95, 1.05, 1.2))
        y0 = gy - h + crown * f
        dip = reach * rnd.uniform(.16, .34)
        for ink, sd, scale, dens in ((back, -side, .82, 1.5), (front, side, 1, 2.35)):
            r = reach * scale
            for _ in range(int(dens * r * (.95 + .13 * lv)) + 2):
                e = rnd.random() ** .85 * 1.12 - .12          # a little foliage crosses the trunk
                limb = dip * (1.9 * max(0, e) - 1.0 * max(0, e) ** 2.6)
                hang = (2.2 + 3.4 * k) * (.3 + .7 * shape) * (1 - .55 * max(0, e)) * rnd.random() ** 1.2
                v = hang / ((2.2 + 3.4 * k) * (.3 + .7 * shape))
                if ink is back: c = pal[1]
                else: c = pal[2] if v < .16 else pal[1] if v > .52 else pal[0]
                ink.sq(x + sd * e * r, y0 + limb + hang - 1, LEAF, c)
    if k > .5:                                            # dead stubs below the crown
        for _ in range(4):
            yy = gy - h * rnd.uniform(bare * .55, bare * .98); sd = rnd.choice((-1, 1)); ln = rnd.uniform(2, 5)
            s += f'<path stroke="{b[1]}" stroke-width=".8" stroke-linecap="round" d="M{x+sd*tw*.7:.1f} {yy:.1f}l{sd*ln:.1f} {ln*.25:.1f}"/>'
    s = back.out() + s + front.out()
    delay = -rnd.uniform(0, 7)
    return x, h, f'<g class="s" style="transform-origin:{x:.0f}px {gy:.0f}px;animation-delay:{delay:.1f}s">{s}</g>'


def wander(x, y, ang, length, w, rnd, floor, out, depth=0):
    """Grow one root: it drifts like a real one, thins as it goes, and forks into finer roots."""
    step = 1.5
    n = max(4, int(length / step))
    turn, L, R, kids = 0, [], [], []
    fork_at = {int(n * q) for q in ((.34, .64) if depth == 0 else (.5,))} if depth < 2 and length > 9 else set()
    sgn = rnd.choice((-1, 1))
    for i in range(n + 1):
        q = i / n
        o = w / 2 * (1 - q) ** .9 + .15
        nx, ny = -math.sin(ang), math.cos(ang)
        L.append((x + nx * o, y + ny * o)); R.append((x - nx * o, y - ny * o))
        if i in fork_at:
            sgn = -sgn
            kids.append((x, y, ang + sgn * rnd.uniform(.45, .85), length * (1 - q) * rnd.uniform(.6, .85), o * 1.35))
        turn = turn * .72 + rnd.gauss(0, .13)
        ang += turn
        level_out = 0 if ang < math.pi / 2 else math.pi
        ang += (level_out - ang) * (.05 if y < floor - 5 else .22)       # roots level off, never plunge
        if (x > W - 34 and math.cos(ang) > 0) or (x < 34 and math.cos(ang) < 0):
            ang = math.pi / 2 + (ang - math.pi / 2) * .5                  # turn down at the edge of the soil
            if x > W - 20 or x < 20: ang = math.pi - ang
        x += math.cos(ang) * step; y += max(-.15, math.sin(ang) * step)
    pts = L + R[::-1]
    mid = lambda p, r: ((p[0] + r[0]) / 2, (p[1] + r[1]) / 2)
    m0 = mid(pts[-1], pts[0]); d = f"M{m0[0]:.1f} {m0[1]:.1f}"
    for i, c in enumerate(pts):                                           # smooth through midpoints
        m = mid(c, pts[(i + 1) % len(pts)]); d += f"Q{c[0]:.1f} {c[1]:.1f} {m[0]:.1f} {m[1]:.1f}"
    out[depth].append(d + "z")
    for k in kids: wander(*k, rnd, floor, out, depth + 1)


def roots(x, h, t, rnd):
    """Redwood roots are shallow and wide: they run out sideways, fork often, and have no taproot."""
    k = (h - 30) / (MAX_TREE - 30)
    gy, tw = ground_y(x) + 2, 1.1 + 5.0 * k ** 1.35
    n = 3 + round(1.6 * k)
    out = ([], [], [])
    for i in range(n):
        a = -1 + 2 * i / (n - 1)
        ang = math.pi / 2 - a * rnd.uniform(.85, 1.12)
        length = (9 + 27 * k) * (.72 + .38 * abs(a)) * rnd.uniform(.85, 1.15)
        w = (1.8 + 5.4 * k ** 1.2) * (1.1 - .25 * abs(a) * rnd.random())
        wander(x + a * tw * 1.25, gy - .5, ang, length, w, rnd, GROUND + 25, out)
    c = t["root"]
    return "".join(f'<path fill="{c[d]}" stroke="{c[3]}" stroke-width="{(.45, .3, .15)[d]}" d="{"".join(out[d])}"/>'
                   for d in (2, 1, 0) if out[d])


def ground(t, trees):
    rnd = random.Random("soil")
    x0, x1 = 10, W - 10
    so = t["soil"]
    def layer(depth, colour, inset):
        xs = range(x0 + inset, x1 - inset + 1, 6)
        taper = lambda x: min(1, (x - x0 - inset) / 60, (x1 - inset - x) / 60) ** .5
        up = " ".join(f"{x} {ground_y(x)+1:.1f}" for x in xs)
        lo = " ".join(f"{x} {ground_y(x)+1.5+taper(x)*(depth+2.6*math.sin(x*.09)+1.8*math.sin(x*.23+depth)):.1f}" for x in reversed(xs))
        return f'<path fill="{colour}" d="M{up}L{lo}z"/>'
    s = layer(25, so[0], 5) + layer(12, so[3], 0)
    ink = Ink()
    for _ in range(9000):
        x = rnd.uniform(x0, x1); r = rnd.random() ** 1.35 * 42
        edge = min(1, (x - x0) / 26, (x1 - x) / 26)
        if rnd.random() > edge * (1.15 - (r / 42) ** 1.6): continue
        wave = r + 2.5 * math.sin(x * .045) + 1.5 * math.sin(x * .13)
        band = 1 if wave < 8 else 0 if wave < 20 else 2     # dark duff, red clay, pale subsoil
        c = so[band] if rnd.random() < .66 else rnd.choice(so)
        ink.sq(x, ground_y(x) + 2 + r, rnd.choice((1.4, 1.4, 1.9, 2.4)), c)
    s += ink.out()
    s += "".join(roots(x, h, t, rnd) for x, h in trees if h > 45)
    top = Ink()
    for _ in range(700):
        x = rnd.uniform(x0 + 20, x1 - 20); q = rnd.random()
        top.sq(x, ground_y(x) + 5 + q * 24, 1.4, rnd.choice(so[:2]))
    for _ in range(16):                                      # buried stones, built from squares
        cx, cy, rx = rnd.uniform(34, W - 34), GROUND + rnd.uniform(14, 32), rnd.uniform(2.4, 5)
        for _ in range(int(rx * 9)):
            a, q = rnd.uniform(0, 6.283), rnd.random() ** .5
            yy = math.sin(a) * q * rx * .6
            top.sq(cx + math.cos(a) * q * rx, cy + yy, 1.4, t["stone"][int(yy > 0)])
    for _ in range(3000):                                    # moss, fallen needles
        x = rnd.uniform(x0, x1)
        top.sq(x, ground_y(x) + rnd.gauss(1.6, 1.3), LEAF, rnd.choice(t["moss"] if rnd.random() < .76 else t["needle"]))
    for x, h in trees:                                       # sword ferns around the big trunks
        if h > 95 and rnd.random() < .75:
            fx = x + rnd.choice((-1, 1)) * rnd.uniform(6, 9)
            fern(top, fx, ground_y(fx) + 2, rnd.uniform(.8, 1.2), t["leaf"][2], rnd)
    for _ in range(75):                                      # grass tufts
        x = rnd.uniform(x0 + 8, x1 - 8)
        for k in (-1, 0, 1):
            for m in range(3 + (k == 0)):
                top.sq(x + k * (1 + m * .7), ground_y(x) - m * 1.3, 1, rnd.choice(t["moss"]))
    return s + top.out()


def slug(t):
    """A banana slug in profile, gliding right with its head lifted. Local units, y up is negative."""
    body, mid, deep, shine, spot = t["slug"]
    rnd = random.Random("sammy")
    x0 = LEFT + STEP * 18.9
    base = ground_y(x0 + 24) + 1.6
    def line(d, c, w, o=1): return f'<path d="{d}" stroke="{c}" stroke-width="{w}" opacity="{o}"/>'
    outline = ("M-1 0C6 -.8 9 -5.6 16 -8C22 -10 28.5 -10.4 33 -9.2C36 -8.4 37.6 -9.6 40.4 -10.9"
               "C44 -12.5 47.8 -10.6 47.6 -7.6C47.4 -5 44.6 -4.4 42.6 -2.7C41 -1.3 39.4 0 36 0z")
    g = line("M" + "L".join(f"{d} {ground_y(x0 + d) + .9 - base:.1f}" for d in range(-42, 12, 3)), shine, 1.1, .6)   # slime trail
    g2 = ""
    for d, x, y in (("q.6 -5.4 4.6 -8.6", 44.6, -10.6), ("q-1 -5 .8 -9.8", 42.2, -11)):  # eye stalks
        dx, dy = map(float, d.split()[-2:])
        g2 += line(f"M{x} {y}{d}", mid, 1.5) + line(f"M{x-.25} {y}{d}", body, .7)
        g2 += (f'<circle cx="{x+dx}" cy="{y+dy}" r="1.25" fill="{mid}"/><circle cx="{x+dx+.25}" cy="{y+dy-.2}" r=".75" fill="{spot}"/>')
    g2 += line("M47 -6.8q2 .1 2.7 1.7M46.2 -5.6q1.4 .5 1.7 1.8", mid, .95)              # feelers
    g2 += f'<clipPath id="b"><path d="{outline}"/></clipPath><g clip-path="url(#b)"><path d="{outline}" fill="{body}"/>'
    g2 += f'<path d="M-1 0C8 -2.6 28 -3.6 42.6 -2.7C41 -1.3 39.4 0 36 0z" fill="{mid}"/>'   # foot, in shade
    for i in range(19):                                                               # frilled foot edge
        x = 4 + i * 1.85
        g2 += line(f"M{x:.1f} -.25l.5 {-.5 - 1.2 * math.sin(math.pi * (i + 1) / 20):.1f}", deep, .4, .8)
    for i in range(9):                                                                # long skin wrinkles
        x = 6.5 + i * 1.95; top = -3.6 - 4.6 * math.sin(min(1, (x - 1) / 24) * 1.5)
        g2 += line(f"M{x:.1f} -3.3q{.9 + i*.05:.1f} {(top+3.3)*.5:.1f} {2.3:.1f} {top+3.3:.1f}", mid, .4, .75)
    g2 += f'<path d="M24.6 -9.9C22.4 -6.6 25 -4.3 29.4 -4.4C33.8 -4.5 37 -6 36.2 -9C31 -10.6 27 -10.3 24.6 -9.9z" fill="{shine}" opacity=".45"/>'
    g2 += line("M24.6 -9.7C22.4 -6.6 25 -4.3 29.4 -4.4C33.8 -4.5 37 -6 36.2 -8.8", deep, .6)      # mantle
    g2 += f'<ellipse cx="32.6" cy="-6.3" rx=".95" ry=".6" fill="{spot}"/>'              # breathing pore
    g2 += line("M10.5 -5.4C15 -8.1 21 -9.2 25.4 -9.3M28 -9.4C30 -9.6 32 -9.1 33.6 -8.6M40.4 -10C42.6 -11 44.8 -10.7 46 -9.2", shine, .9)
    for x, y, r in ((8.6, -3.7, .45), (11.8, -5.3, .7), (14.6, -4.1, .5), (17.2, -6.6, .85), (20.3, -4.7, .55),
                    (21.6, -7.5, .5), (27.2, -7.2, .7), (29.6, -5.7, .4), (38.8, -6.4, .5), (41, -8, .35)):
        g2 += f'<ellipse cx="{x}" cy="{y}" rx="{r*1.35:.2f}" ry="{r}" fill="{spot}" opacity=".8" transform="rotate({rnd.randint(-35, 10)} {x} {y})"/>'
    g2 += "</g>" + line("M44.6 -5.9q1.3 .5 2.2 -.3", deep, .5)                                  # mouth
    return f'<g fill="none" stroke-linecap="round" stroke-linejoin="round" transform="translate({x0:.1f} {base:.1f})">{g}<g class="c">{g2}</g></g>'


def render(counts, theme, noun, today):
    t = THEMES[theme]
    start = first_sunday(today)
    weeks = [[counts.get(str(start + dt.timedelta(7 * i + d)), 0) for d in range(7)] for i in range(WEEKS)]
    total, top = sum(map(sum, weeks)), max(20, max(map(sum, weeks)))
    trees = [tree(i, w, top, t) for i, w in enumerate(weeks)]
    trees = sorted(((x, h, f'<g data-w="{i}">{s}</g>') for i, (x, h, s) in enumerate(trees)), key=lambda p: -p[1])
    labels, last = "", -9
    for i in range(WEEKS):
        d = start + dt.timedelta(7 * i)
        first = next((d + dt.timedelta(k) for k in range(7) if (d + dt.timedelta(k)).day == 1), None)
        if first and i - last > 2 and i < WEEKS - 1:
            labels += f'<text x="{LEFT + STEP * i:.0f}" y="{H-24}">{MONTHS[first.month-1]}</text>'; last = i
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 18 {W} {H-18}" role="img" aria-labelledby="t">'
            f'<title id="t">Redwood grove of {total} {noun} in the last year. Each tree is one week.</title>'
            '<style>.q{fill:none;stroke-linecap:square;transform:scale(.1)}text{font:12px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;fill:' + t["text"] + '}'
            '@media(prefers-reduced-motion:no-preference){.s{animation:s 7s ease-in-out infinite}.c{animation:c 24s ease-in-out infinite alternate}}@keyframes c{to{transform:translateX(9px)}}'
            '@keyframes s{0%,100%{transform:skewX(-.35deg)}50%{transform:skewX(.45deg)}}</style>'
            + "".join(s for *_, s in trees) + ground(t, [(x, h) for x, h, _ in trees]) + slug(t) + labels +
            f'<text x="{LEFT}" y="{H-4}">{total:,} {noun} in the last year</text>'
            f'<text x="{W-LEFT}" y="{H-4}" text-anchor="end">1 tree = 1 week</text></svg>')


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--user"); p.add_argument("--days"); p.add_argument("--out", default="grove")
    p.add_argument("--noun", default="contributions"); p.add_argument("--today")
    a = p.parse_args()
    counts = json.load(open(a.days)) if a.days else fetch(a.user, os.environ["GITHUB_TOKEN"])
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.fromisoformat(max(counts))
    os.makedirs(a.out, exist_ok=True)
    projects = {} if a.days else fetch_projects(a.user, os.environ["GITHUB_TOKEN"])
    with open(os.path.join(a.out, "grove.json"), "w", encoding="utf-8") as f:
        json.dump(summary(counts, projects, today), f, separators=(",", ":"))
    for theme in THEMES:
        with open(os.path.join(a.out, f"grove-{theme}.svg"), "w", encoding="utf-8", newline="\n") as f:
            f.write(render(counts, theme, a.noun, today))


if __name__ == "__main__":
    main()
