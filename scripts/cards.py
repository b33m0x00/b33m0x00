"""Render the profile README terminal windows as SVGs in assets/.

Live numbers (GitHub, Hack The Box) are cached in assets/stats.json, so a run
without one of the tokens keeps the last known values for that section.

Env:
  GITHUB_TOKEN  token for the GitHub GraphQL API
  GH_USER       GitHub login (default b33m0x00)
  HTB_TOKEN     Hack The Box App Token
  HTB_ID        numeric Hack The Box user id (default 200688)
  HTB_SAMPLE    JSON with HTB profile fields, used instead of the API (local previews)
"""

import datetime as dt
import json
import os
import pathlib
import urllib.request
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
CACHE = OUT / "stats.json"
GH_USER = os.environ.get("GH_USER", "b33m0x00")
HTB_ID = os.environ.get("HTB_ID", "200688")
UA = f"profile-cards (+https://github.com/{GH_USER})"

BG, LINE, INK, MUTE, BLUE, GREEN = "#0d1117", "#30363d", "#c9d1d9", "#8b949e", "#58a6ff", "#3fb950"
FONT = "'JetBrains Mono','SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace"

# figlet -f "ANSI Shadow" AP
LOGO = r"""
 █████╗ ██████╗
██╔══██╗██╔══██╗
███████║██████╔╝
██╔══██║██╔═══╝
██║  ██║██║
╚═╝  ╚═╝╚═╝
""".strip("\n").splitlines()

# neofetch-style info, same fields as andrei.pavalachi.com
INFO = [
    ("Name", "Andrei Pavalachi"),
    ("Role", "Cloud Solutions Architect"),
    ("Focus", "AWS | Security | AI Infrastructure"),
    ("Current", ["Founding Architect @ Kreator AI", "Founder @ Faceless Moldova"]),
    ("Location", "Chișinău, Moldova"),
    ("Education", "MSc Cybersecurity @ UTM"),
    ("Lang", "English, Romanian, Russian"),
    ("", ""),
    ("Web", "andrei.pavalachi.com"),
    ("LinkedIn", "in/b33m0x00"),
    ("Email", "andrei.pavalachi@hotmail.com"),
]
HTB_GREEN = "#9fef00"

PALETTE = ["#484f58", "#ff7b72", "#3fb950", "#d29922", "#58a6ff", "#bc8cff", "#39c5cf", "#c9d1d9"]

STACK = {
    "cloud": "AWS Lambda, ECS, API Gateway, S3, CloudFront, RDS, Azure",
    "devops": "Docker, Kubernetes, Helm, GitHub Actions",
    "backend": ".NET, Node.js, Python",
    "security": "AppSec, Cloud Security, Pentesting",
}
CERTS = [
    ("eJPT", "eLearnSecurity Junior Penetration Tester", "INE Security"),
    ("AZ-900", "Microsoft Certified: Azure Fundamentals", "Microsoft"),
]


# ---------- data ----------

def http_json(url, headers=None, body=None):
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def gql(query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    data = http_json(
        "https://api.github.com/graphql",
        {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "Content-Type": "application/json"},
        body,
    )
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]


def github_stats():
    base = gql(
        """query($u:String!){user(login:$u){createdAt
             pullRequests{totalCount}
             repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){totalCount}}}""",
        {"u": GH_USER},
    )["user"]

    # Contribution calendar, one year per query, from account creation to today.
    days = []
    start = dt.datetime.fromisoformat(base["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    for year in range(start.year, now.year + 1):
        frm = max(start, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        to = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        cal = gql(
            """query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){
                 contributionsCollection(from:$f,to:$t){contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}""",
            {"u": GH_USER, "f": frm.isoformat(), "t": to.isoformat()},
        )["user"]["contributionsCollection"]["contributionCalendar"]
        for w in cal["weeks"]:
            days += [(d["date"], d["contributionCount"]) for d in w["contributionDays"]]
    days.sort()

    longest = run = 0
    for _, c in days:
        run = run + 1 if c else 0
        longest = max(longest, run)
    current = 0
    for i, (_, c) in enumerate(reversed(days)):
        if c:
            current += 1
        elif i > 0:  # today may still be empty
            break
    since = (now - dt.timedelta(days=365)).date().isoformat()
    recent = [c for d, c in days if d >= since]
    weeks = [sum(recent[i:i + 7]) for i in range(0, len(recent), 7)][-52:]

    return {
        "contributions": sum(c for _, c in days),
        "last 12 months": sum(c for d, c in days if d >= since),
        "current streak": f"{current} days",
        "longest streak": f"{longest} days",
        "pull requests": base["pullRequests"]["totalCount"],
        "contributed to": f'{base["repositoriesContributedTo"]["totalCount"]} repos',
        "_weeks": weeks,
    }


def htb_get(path):
    return http_json(
        f"https://labs.hackthebox.com/api/v4/user/{path}/{HTB_ID}",
        {"Authorization": "Bearer " + os.environ["HTB_TOKEN"], "Accept": "application/json"},
    )


def htb_stats():
    """Only the fields drawn on the card are kept; the API also returns private data."""
    if os.environ.get("HTB_SAMPLE"):
        return json.loads(os.environ["HTB_SAMPLE"])
    p = htb_get("profile/basic")["profile"]
    challenges = htb_get("profile/progress/challenges")["profile"]["challenge_owns"]["solved"]
    labs = [
        {"name": lab["name"], "pct": lab["completion_percentage"], "flags": f'{lab["owned_flags"]}/{lab["total_flags"]}'}
        for lab in htb_get("profile/progress/prolab")["profile"]["prolabs"]
        if lab.get("owned_flags")
    ]
    badges = len(htb_get("profile/badges")["badges"])
    req = p.get("rank_requirement") or 0
    return {
        "rank": p.get("rank"),
        "ranking": p.get("ranking"),
        "points": p.get("points"),
        "user_owns": p.get("user_owns"),
        "system_owns": p.get("system_owns"),
        "bloods": (p.get("user_bloods") or 0) + (p.get("system_bloods") or 0) + (p.get("challenge_bloods") or 0),
        "challenges": challenges,
        "respect": p.get("respects"),
        "badges": badges,
        "since": (p.get("joined_date") or "")[:4],
        "next_rank": p.get("next_rank"),
        "next_pct": round(100 * (p.get("rank_ownership") or 0) / req) if req else 0,
        "prolabs": labs,
    }


# ---------- drawing ----------

LH = 22          # line height
CW = 8.43        # monospace char width at 14px
X = 24           # left margin


def shown(v):
    """Hide empty and zero values, so the card never shows 'points 0'."""
    return v not in (None, "", 0, "0") and not str(v).startswith("0 ")


def fmt(v):
    return f"{v:,}" if isinstance(v, int) else str(v)


def t(x, y, s, fill=INK, extra=""):
    return f'<text x="{x:.0f}" y="{y:.0f}" fill="{fill}"{extra}>{escape(s)}</text>'


class Term:
    def __init__(self, title, w=860):
        self.title, self.w, self.y, self.out = title, w, 66, []
        self.cwd = title.split(': ', 1)[-1]

    def prompt(self, cmd, cursor=False):
        y = self.y
        self.out.append(
            f'<text x="{X}" y="{y}"><tspan fill="{GREEN}">andrei@cloud</tspan><tspan fill="{INK}">:</tspan>'
            f'<tspan fill="{BLUE}">{escape(self.cwd)}</tspan><tspan fill="{INK}">$ {escape(cmd)}</tspan></text>')
        if cursor:
            self.out.append(f'<rect class="c" x="{X + CW * (15 + len(self.cwd)):.0f}" y="{y - 12}" width="8.5" height="16" fill="{INK}"/>')
        self.y += LH

    def line(self, s, fill=INK, indent=0):
        self.out.append(t(X + CW * indent, self.y, s, fill))
        self.y += LH

    def kv(self, rows, cols=2, key_w=18):
        rows = [(k, v) for k, v in rows.items() if not k.startswith("_") and shown(v)]
        per = -(-len(rows) // cols)
        col_w = (self.w - 2 * X) / cols
        for i, (k, v) in enumerate(rows):
            x = X + col_w * (i // per)
            y = self.y + LH * (i % per)
            self.out.append(t(x, y, k, BLUE) + t(x + CW * key_w, y, fmt(v), INK, ' font-weight="700"'))
        self.y += LH * per

    def gap(self):
        self.y += LH * 0.6

    def art(self, lines, x=X, top=None, cw=9.6, ch=17):
        """Draw figlet 'ANSI Shadow' text as shapes, so it looks the same with any font."""
        top = self.y - 12 if top is None else top
        blocks, edges = [], []
        for r, row in enumerate(lines):
            for c, g in enumerate(row):
                x0, y0 = x + c * cw, top + r * ch
                x1, y1, cx, cy, o = x0 + cw, y0 + ch, x0 + cw / 2, y0 + ch / 2, 1.6
                if g == "█":
                    blocks.append(f"M{x0:.1f} {y0:.1f}h{cw + .3:.1f}v{ch + .3:.1f}h-{cw + .3:.1f}z")
                elif g == "═":
                    edges.append(f"M{x0:.1f} {cy - o:.1f}H{x1:.1f}M{x0:.1f} {cy + o:.1f}H{x1:.1f}")
                elif g == "║":
                    edges.append(f"M{cx - o:.1f} {y0:.1f}V{y1:.1f}M{cx + o:.1f} {y0:.1f}V{y1:.1f}")
                elif g == "╗":
                    edges.append(f"M{x0:.1f} {cy - o:.1f}H{cx + o:.1f}V{y1:.1f}M{x0:.1f} {cy + o:.1f}H{cx - o:.1f}V{y1:.1f}")
                elif g == "╔":
                    edges.append(f"M{x1:.1f} {cy - o:.1f}H{cx - o:.1f}V{y1:.1f}M{x1:.1f} {cy + o:.1f}H{cx + o:.1f}V{y1:.1f}")
                elif g == "╚":
                    edges.append(f"M{cx - o:.1f} {y0:.1f}V{cy + o:.1f}H{x1:.1f}M{cx + o:.1f} {y0:.1f}V{cy - o:.1f}H{x1:.1f}")
                elif g == "╝":
                    edges.append(f"M{cx + o:.1f} {y0:.1f}V{cy + o:.1f}H{x0:.1f}M{cx - o:.1f} {y0:.1f}V{cy - o:.1f}H{x0:.1f}")
        self.out.append(f'<path d="{"".join(edges)}" fill="none" stroke="#1f6feb" stroke-width="1"/>')
        self.out.append(f'<path d="{"".join(blocks)}" fill="{BLUE}"/>')
        return len(lines) * ch

    def neofetch(self):
        top = self.y - 4
        logo_h = self.art(LOGO, x=X + 6, top=top + 6, cw=14, ch=26)
        ix = X + 16 * 14 + 48
        y = self.y + 6
        head = f"{GH_USER}@cloud"
        self.out.append(f'<text x="{ix}" y="{y}" font-weight="700"><tspan fill="{BLUE}">{GH_USER}</tspan>'
                        f'<tspan fill="{INK}">@</tspan><tspan fill="{BLUE}">cloud</tspan></text>')
        y += LH
        self.out.append(t(ix, y, "─" * len(head), MUTE))
        y += LH
        for k, v in INFO:
            if not k:
                y += LH * 0.5
                continue
            self.out.append(t(ix, y, k, BLUE, ' font-weight="700"') + t(ix + CW * 11, y, ":"))
            items = v if isinstance(v, list) else [v]
            for n, item in enumerate(items):
                branch = ("└─ " if n == len(items) - 1 else "├─ ") if isinstance(v, list) else ""
                self.out.append(t(ix + CW * 13, y, branch, MUTE) + t(ix + CW * (13 + len(branch)), y, item))
                y += LH
        y += 8
        for i, c in enumerate(PALETTE):
            self.out.append(f'<rect x="{ix + i * 30}" y="{y - 14}" width="26" height="16" fill="{c}"/>')
        y += LH
        self.y = max(y, top + logo_h + 20) + 4

    def weeks(self, weeks):
        """Weekly contributions for the last 12 months, as terminal-style bars."""
        if not weeks:
            return
        self.y += 8
        self.out.append(t(X, self.y, "last 52 weeks", MUTE, ' font-size="12"'))
        self.y += 10
        h, gap = 46, 2
        bw = (self.w - 2 * X - gap * (len(weeks) - 1)) / len(weeks)
        top = max(weeks) or 1
        for i, c in enumerate(weeks):
            bh = max(2, h * c / top)
            op = 0.25 + 0.75 * c / top
            self.out.append(f'<rect x="{X + i * (bw + gap):.1f}" y="{self.y + h - bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="1" fill="{GREEN}" fill-opacity="{op:.2f}"/>')
        self.y += h + LH

    def htb(self, d):
        """neofetch-style Hack The Box widget: cube on the left, profile and rank bar on the right."""
        top = self.y
        cx, cy, r = X + 72, top + 62, 58
        k = r * 0.866
        P = lambda *pts: " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)
        T, UR, LR, B, LL, UL, C = (cx, cy - r), (cx + k, cy - r / 2), (cx + k, cy + r / 2), (cx, cy + r), (cx - k, cy + r / 2), (cx - k, cy - r / 2), (cx, cy)
        self.out.append(
            f'<g stroke="{HTB_GREEN}" stroke-width="1.5" stroke-linejoin="round">'
            f'<polygon points="{P(T, UR, C, UL)}" fill="{HTB_GREEN}" fill-opacity=".85"/>'
            f'<polygon points="{P(UL, C, B, LL)}" fill="{HTB_GREEN}" fill-opacity=".45"/>'
            f'<polygon points="{P(C, UR, LR, B)}" fill="{HTB_GREEN}" fill-opacity=".2"/></g>')
        ix, y = X + 180, top + 4
        self.out.append(f'<text x="{ix}" y="{y}" font-weight="700"><tspan fill="{HTB_GREEN}">{GH_USER}</tspan>'
                        f'<tspan fill="{INK}">@</tspan><tspan fill="{HTB_GREEN}">hackthebox</tspan></text>')
        y += LH
        self.out.append(t(ix, y, "─" * len(GH_USER + "@hackthebox"), MUTE))
        y += LH
        owns = " · ".join(f"{fmt(d[k])} {k.split('_')[0]}" for k in ("user_owns", "system_owns") if shown(d.get(k)))
        rank = d.get("rank") or ""
        if shown(d.get("ranking")):
            rank += f"  (#{fmt(d['ranking'])})"
        rows = [
            ("Rank", rank),
            ("Owns", owns),
            ("Challenges", f"{d['challenges']} solved" if shown(d.get("challenges")) else None),
            ("Points", d.get("points")),
            ("Bloods", d.get("bloods")),
            ("Badges", d.get("badges")),
            ("Respect", d.get("respect")),
            ("Since", d.get("since")),
        ]
        for k, v in rows:
            if shown(v):
                self.out.append(t(ix, y, k, HTB_GREEN, ' font-weight="700"') + t(ix + CW * 11, y, ": " + fmt(v)))
                y += LH

        bars = [("Pro Lab", lab["pct"], f"{lab['name']} · {lab['pct']}% · {lab['flags']} flags") for lab in d.get("prolabs", [])]
        if d.get("next_rank") and shown(d.get("next_pct")):
            bars.append(("Next rank", d["next_pct"], f"{d['next_rank']} · {d['next_pct']}%"))
        for label, pct, note in bars:
            pct = max(0.0, min(100.0, float(pct)))
            bx, bw = ix + CW * 13, 200
            self.out.append(t(ix, y, label, HTB_GREEN, ' font-weight="700"') + t(ix + CW * 11, y, ":"))
            self.out.append(f'<rect x="{bx:.0f}" y="{y - 12}" width="{bw}" height="14" rx="2" fill="#1a2332" stroke="{LINE}"/>'
                            f'<rect x="{bx:.0f}" y="{y - 12}" width="{bw * pct / 100:.0f}" height="14" rx="2" fill="{HTB_GREEN}"/>')
            self.out.append(t(bx + bw + 10, y, note, MUTE))
            y += LH
        self.y = max(y, cy + r + 18) + 4

    def svg(self):
        w, h = self.w, self.y + 6
        dots = "".join(f'<circle cx="{20 + i * 20}" cy="18" r="6" fill="{c}"/>'
                       for i, c in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")))
        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h:.0f}" viewBox="0 0 {w} {h:.0f}" font-family="{FONT}" font-size="14">
<style>.c{{animation:b 1.1s steps(1) infinite}}@keyframes b{{50%{{opacity:0}}}}@media(prefers-reduced-motion:reduce){{.c{{animation:none}}}}</style>
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1:.0f}" rx="10" fill="{BG}" stroke="{LINE}"/>
<path d="M.5 36H{w - .5}" stroke="{LINE}"/>{dots}
<text x="{w / 2}" y="22.5" fill="{MUTE}" font-size="12" text-anchor="middle">{escape(self.title)}</text>
{chr(10).join(self.out)}
</svg>"""


def render(stats):
    """One window per README section: {file name: svg}."""
    wins = {}

    term = Term("andrei@cloud: ~")
    term.prompt("neofetch")
    term.neofetch()
    wins["neofetch"] = term

    term = Term("andrei@cloud: ~/stack")
    term.prompt("cat stack.yml")
    for k, v in STACK.items():
        term.out.append(t(X, term.y, f"{k}:", BLUE) + t(X + CW * 10, term.y, f"[{v}]"))
        term.y += LH
    wins["stack"] = term

    term = Term("andrei@cloud: ~/certifications")
    term.prompt("ls -l certs/")
    for short, name, issuer in CERTS:
        term.out.append(t(X, term.y, short, BLUE, ' font-weight="700"') + t(X + CW * 10, term.y, name) + t(X + CW * 52, term.y, issuer, MUTE))
        term.y += LH
    wins["certifications"] = term

    if stats.get("github"):
        term = Term("andrei@cloud: ~/stats")
        term.prompt(f"gh stats {GH_USER}")
        term.kv(stats["github"])
        term.weeks(stats["github"].get("_weeks"))
        wins["stats"] = term

    if stats.get("htb"):
        term = Term("andrei@cloud: ~/security")
        term.prompt(f"htb --whoami")
        term.htb(stats["htb"])
        wins["security"] = term

    last = list(wins.values())[-1]
    last.gap()
    last.prompt("", cursor=True)
    for term in wins.values():
        term.y += 4
    return {name: term.svg() for name, term in wins.items()}


def main():
    OUT.mkdir(exist_ok=True)
    stats = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    if os.environ.get("GITHUB_TOKEN"):
        stats["github"] = github_stats()
    if os.environ.get("HTB_TOKEN") or os.environ.get("HTB_SAMPLE"):
        stats["htb"] = htb_stats()
    CACHE.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")
    for name, svg in render(stats).items():
        (OUT / f"{name}.svg").write_text(svg)
    print("windows written to", OUT)


if __name__ == "__main__":
    main()
