#!/usr/bin/env python3
"""Render the SHASH-OS images and keep the README's image URLs cache-busted.

  python scripts/render.py            -> boot + terminal
  python scripts/render.py boot       -> boot screen only (stats refresh)
  python scripts/render.py terminal   -> shared terminal only (after visitor commands)
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from svg import (CW, LH, THEMES, Doc, at, between, crt_defs, crt_overlay, cursor,  # noqa: E402
                 line, typed, until, wrap_svg)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
ASSETS = ROOT / "assets"
README = ROOT / "README.md"
PROFILE = json.loads((DATA / "profile.json").read_text(encoding="utf-8"))

SMALL_FONT = {  # figlet "small" glyphs used for the BIOS vendor logo
    "S": [" ___ ", "/ __|", "\\__ \\", "|___/"],
    "H": [" _  _ ", "| || |", "| __ |", "|_||_|"],
    "A": ["   _   ", "  /_\\  ", " / _ \\ ", "/_/ \\_\\"],
}
PIXEL_FONT = {  # 5x7 bitmap letters for the neofetch logo (drawn as rects, font-independent)
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
}


def pixel_logo(x, y, word, cell, t0, step=0.05):
    """Chunky pixel-art word with a drop shadow; each pixel row appears in turn."""
    out = []
    for r in range(7):
        shadow, main = [], []
        for li, ch in enumerate(word):
            for c, bit in enumerate(PIXEL_FONT[ch][r]):
                if bit != "#":
                    continue
                px = x + (li * 6 + c) * cell
                py = y + r * cell
                shadow.append(f'<rect class="dimfill" x="{px + 3:.1f}" y="{py + 3:.1f}" '
                              f'width="{cell - 1.5:.1f}" height="{cell - 1.5:.1f}"/>')
                main.append(f'<rect class="accfill" x="{px:.1f}" y="{py:.1f}" '
                            f'width="{cell - 1.5:.1f}" height="{cell - 1.5:.1f}"/>')
        out.append(at(t0 + r * step, "".join(shadow) + "".join(main)))
    return "".join(out)
KNIGHT = [
    "     _,,",
    "    /  o\\",
    "   /  ,_/",
    "  /   \\",
    " /_____\\",
    "(_______)",
]


def load_json(name, default):
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def num(v):
    return "syncing" if v is None else f"{v:,}"


def uptime(created):
    now = dt.datetime.now(dt.timezone.utc)
    months = (now.year - created.year) * 12 + now.month - created.month - (1 if now.day < created.day else 0)
    years, months = divmod(max(months, 0), 12)
    parts = []
    if years:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if months or not years:
        parts.append(f"{months} month{'s' if months != 1 else ''}")
    return ", ".join(parts)


def mix(c1, c2, f):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(a, b))


def bezel(th, w, h, rx):
    return (f'<defs><linearGradient id="bez" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{th["bez0"]}"/><stop offset="1" stop-color="{th["bez1"]}"/>'
            f'</linearGradient></defs>'
            f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="{rx}" fill="url(#bez)" '
            f'stroke="{th["bezhl"]}" stroke-opacity=".55"/>')


# --------------------------------------------------------------------------- boot screen
def render_boot(stats, prof, theme):
    th = THEMES[theme]
    d = Doc()
    W, H = 900, 604
    SX, SY, SW, SH, RX = 36, 28, 828, 520, 18
    X0, Y0 = SX + 26, SY + 32

    def Y(row):
        return Y0 + row * LH

    def X(col):
        return X0 + col * CW

    now = dt.datetime.now(dt.timezone.utc)
    created = dt.datetime.fromisoformat(stats["created_at"])
    last = dt.datetime.fromisoformat(stats["last_push"])
    commits = stats.get("commits")
    jobs_now = [j for j in prof["jobs"] if j["status"] == "now"]
    jobs_next = [j for j in prof["jobs"] if j["status"] == "upcoming"]
    A, B, C = [], [], []

    # ---- phase A: BIOS power-on self test -------------------------------------------
    logo = ["".join(SMALL_FONT[ch][i] for ch in "SHASH") for i in range(4)]
    lx = SX + SW - 26 - len(logo[0]) * CW
    for i, l in enumerate(logo):
        A.append(at(0.7, line(lx, Y(i), [(l, "acc")])))
    A.append(at(0.8, line(X0, Y(0), [("SHASH-BIOS v2.0", "hi"),
                                      (f"  (C) {created.year}-{now.year} Bangalore Megatrends, Inc.", "fg")])))
    A.append(at(0.95, line(X0, Y(1), [(f"BIOS Date {created:%m/%d/%y}  Rev 2.0.{stats['repos']}", "dim")])))
    A.append(at(1.15, line(X0, Y(3), [("CPU0 : ", "fg"), ("Full-Stack Engine @ 4.20GHz", "hi"),
                                       ("  (AI-accelerated)", "dim")])))
    A.append(at(1.4, line(X0, Y(4), [("Memory Test : ", "fg")])))
    steps, t = 7, 1.45
    contrib = stats.get("contributions")
    if contrib:
        for k in range(1, steps):
            A.append(between(t + (k - 1) * 0.08, t + k * 0.08,
                             line(X(14), Y(4), [(f"{contrib * k // steps:,} contributions", "fg")])))
        final = [(f"{contrib:,} contributions ", "hi"), ("OK", "acc")]
    else:
        final = [("syncing with github ... ", "fg"), ("OK", "acc")]
    A.append(at(t + (steps - 1) * 0.08, line(X(14), Y(4), final)))

    slots = ["Primary Master", "Primary Slave", "Secondary Master", "Secondary Slave"]
    devices = [(j["org"], f"[{j['title']}{' - upcoming' if j['status'] == 'upcoming' else ''}]")
               for j in prof["jobs"]] + [(dv, "") for dv in prof["bios_devices"]]
    t = 2.1
    for i, (slot, (dev, tag)) in enumerate(zip(slots, devices)):
        label = f"Detecting {slot:<17}... "
        A.append(at(t, line(X0, Y(6 + i), [(label, "fg")])))
        A.append(at(t + 0.22, line(X(len(label)), Y(6 + i), [(dev, "hi"), (f"  {tag}" if tag else "", "dim")])))
        t += 0.34
    A.append(at(t + 0.1, line(X0, Y(11), [("USB Devices  : ", "fg"), (prof["usb_devices"], "hi")])))
    A.append(at(t + 0.3, line(X0, Y(12), [
        ("Repositories : ", "fg"),
        (f"{num(stats['repos'])} found, {num(stats['stars'])} stars, {num(stats['followers'])} followers", "hi"),
        (" ..... ", "fg"), ("OK", "acc")])))
    A.append(at(t + 0.6, line(X0, Y(14), [("Press ", "dim"), ("DEL", "hi"), (" to run SETUP, ", "dim"),
                                           ("F12", "hi"), (" for Boot Menu", "dim")])))
    ty, t_end = typed(d, X0, Y(15), [("Booting SHASH-OS from /dev/github ...", "fg")], t + 0.85, cps=55)
    A.append(ty)
    t_a = t_end + 0.45

    # ---- phase B: login ---------------------------------------------------------------
    t_b = t_a + 0.25
    B.append(at(t_b, line(X0, Y(0), [("SHASH-OS 2.0 LTS ", "hi"), ("shash-os tty1", "dim")])))
    B.append(at(t_b + 0.3, line(X0, Y(2), [("shash-os login: ", "fg")])))
    ty, t2 = typed(d, X(16), Y(2), [("guest", "hi")], t_b + 0.65, cps=8)
    B.append(ty)
    B.append(at(t2 + 0.25, line(X0, Y(3), [("Password: ", "fg")])))
    B.append(at(t2 + 0.95, line(X0, Y(4), [(f"Last login: {last:%a %b %d %H:%M:%S %Y} from github.com", "dim")])))
    B.append(at(t2 + 1.15, line(X0, Y(6), [("Welcome to SHASH-OS 2.0 LTS. ", "fg"),
                                            ("A shared terminal is open below - type 'help'.", "hi")])))
    t_b_end = t2 + 2.0

    # ---- phase C: neofetch ------------------------------------------------------------
    t_c = t_b_end + 0.2
    prompt = [("guest", "acc"), ("@shash-os", "fg"), (":~$ ", "dim")]
    C.append(at(t_c, line(X0, Y(0), prompt)))
    ty, t3 = typed(d, X(18), Y(0), [("neofetch", "hi")], t_c + 0.35, cps=12)
    C.append(ty)
    t = t3 + 0.3
    C.append(pixel_logo(X0 + 4, Y(2) - 12, "SP", 12, t))
    for i, l in enumerate(KNIGHT):
        C.append(at(t + (7 + i) * 0.05, line(X(3), Y(8 + i), [(l, "dim")])))

    def kv(key, value, cls="fg"):
        return [(f"{key:<10}", "acc"), (value, cls)]

    if stats.get("streak_current") is None:
        streak = "syncing"
    else:
        cur, best = stats["streak_current"], stats["streak_best"]
        streak = f"{cur} day{'s' if cur != 1 else ''} current, {best} day{'s' if best != 1 else ''} best"
    langs = ", ".join(f"{n} {p}%" for n, p in stats["languages"][:3]) or "syncing"
    info = [
        [("guest", "acc"), ("@", "fg"), ("shash-os", "acc")],
        [("-" * 14, "dim")],
        kv("OS", f"SHASH-OS 2.0 LTS x86_64 ({prof['location']})"),
        kv("Host", f"{prof['name']} - {prof['role']}"),
        kv("Now", " | ".join(f"{j['short_title']} @ {j['short_org']}" for j in jobs_now)),
        kv("Next", " | ".join(f"{j['title']} @ {j['short_org']}" for j in jobs_next) + " (upcoming)", "hi"),
        kv("Uptime", f"{uptime(created)} on GitHub (since {created:%b %Y})"),
        kv("Commits", f"{num(commits)} public, {num(stats.get('contributions'))} total contributions"),
        kv("Streak", streak),
        kv("Langs", langs),
        kv("Stack", prof["stack_line"]),
        kv("Cloud", prof["cloud_line"]),
        kv("Security", prof["security_line"]),
        kv("Motto", f"\"{prof['fun_fact']}\""),
    ]
    ix = X(20)
    for i, segs in enumerate(info):
        C.append(at(t + i * 0.05, line(ix, Y(2 + i), segs)))
    t_col = t + len(info) * 0.05 + 0.1
    row_colors = 2 + len(info) + 1
    row_prompt = row_colors + 2
    blocks = "".join(
        f'<rect x="{ix + k * 3 * CW:.1f}" y="{Y(row_colors) - 13:.1f}" width="{3 * CW:.1f}" height="16" '
        f'fill="{mix(th["scr0"], th["hi"], (k + 1) / 8)}"/>' for k in range(8))
    C.append(at(t_col, blocks))
    C.append(at(t_col + 0.35, line(X0, Y(row_prompt), prompt) + cursor(X(18), Y(row_prompt))))

    # ---- assemble -----------------------------------------------------------------------
    cx, cy = SX + SW / 2, SY + SH / 2
    beam = (f'<g transform="translate({cx} {cy})"><g>'
            f'<animateTransform attributeName="transform" type="scale" values="0.55 0.003;1 0.003;1 1" '
            f'keyTimes="0;0.45;1" dur="0.6s" fill="freeze"/>'
            f'<rect x="{-SW / 2}" y="{-SH / 2}" width="{SW}" height="{SH}" class="fgfill" opacity="0">'
            f'<animate attributeName="opacity" values="0.95;0.55;0" keyTimes="0;0.45;1" dur="0.75s" fill="freeze"/>'
            f'</rect></g></g>')
    content = (beam + until(t_a, "".join(A)) +
               f'<g opacity="0"><set attributeName="opacity" to="1" begin="{t_b:.2f}s" fill="freeze"/>'
               f'{until(t_b_end, "".join(B))}</g>' + "".join(C))
    label_y = SY + SH + 34
    body = (bezel(th, W, H, 28) +
            f'<rect x="{SX - 9}" y="{SY - 9}" width="{SW + 18}" height="{SH + 18}" rx="{RX + 8}" fill="{th["rim"]}"/>'
            f'<rect x="{SX}" y="{SY}" width="{SW}" height="{SH}" rx="{RX}" fill="url(#scr)"/>'
            f'<g clip-path="url(#screen)"><g class="flk" filter="url(#glow)">{content}</g></g>'
            + crt_overlay(SX, SY, SW, SH, RX) +
            f'<text x="{SX + 4}" y="{label_y}" fill="{th["label"]}" font-size="13" font-weight="700" '
            f'letter-spacing="4">SHASH-OS</text>'
            f'<text x="{SX + 118}" y="{label_y}" fill="{th["label"]}" font-size="11" letter-spacing="2">'
            f'CRT-2400 // 1024x768 // {theme.upper()} MODE</text>'
            f'<text x="{SX + SW - 62}" y="{label_y}" fill="{th["label"]}" font-size="11" letter-spacing="2">PWR</text>'
            f'<circle cx="{SX + SW - 10}" cy="{label_y - 4}" r="5" fill="{th["led"]}" filter="url(#ledglow)"/>'
            f'<circle cx="{SX + SW - 10}" cy="{label_y - 4}" r="3.2" fill="{th["led"]}"/>')
    defs = crt_defs(th, SX, SY, SW, SH, RX) + "".join(d.defs)
    title = (f"SHASH-OS boot sequence for {prof['name']}: BIOS self test, login, then neofetch with live GitHub "
             f"stats ({num(stats['repos'])} repos, {num(stats['stars'])} stars, "
             f"{num(stats.get('contributions'))} contributions)")
    return wrap_svg(W, H, title, defs, body, th)


# --------------------------------------------------------------------------- shared terminal
def entry_lines(entry):
    rows = [[(entry["user"], "acc"), ("@shash-os", "fg"), (":~$ ", "dim"), (entry["cmd"], "hi")]]
    rows += [[(l[:100], "fg")] for l in entry["out"]]
    return rows


def render_terminal(state, prof, theme):
    th = THEMES[theme]
    d = Doc()
    W, ROWS, TB = 900, 17, 36
    SX, SY, SW = 12, TB, W - 24
    SH = 26 + ROWS * LH
    H = SY + SH + 12
    RX = 10
    X0, Y0 = SX + 18, SY + 28

    history = state.get("history", [])
    rows = []  # (segs, entry_index, line_index); li == -1 is a blank spacer between commands
    for ei, e in enumerate(history):
        if ei > 0:
            rows.append(([], ei, -1))
        for li, segs in enumerate(entry_lines(e)):
            rows.append((segs, ei, li))
    if not history:
        rows = [([("SHASH-OS shared shell. Nobody has typed anything yet - be the first!", "fg")], -1, 0)]
    rows = rows[-(ROWS - 2):]  # leave room for a spacer + the waiting prompt
    while rows and rows[0][2] == -1:  # never start the window with a spacer
        rows.pop(0)
    newest = len(history) - 1

    parts, t_done = [], 0.3
    for r, (segs, ei, li) in enumerate(rows):
        y = Y0 + r * LH
        if li == -1:
            continue
        if ei != newest or newest < 0:
            parts.append(line(X0, y, segs))
        elif li == 0:  # newest command gets typed out
            prefix = segs[:3]
            plen = sum(len(s) for s, _ in prefix)
            parts.append(line(X0, y, prefix))
            ty, t_done = typed(d, X0 + plen * CW, y, segs[3:], 0.6, cps=14)
            parts.append(ty)
            t_done += 0.2
        else:
            parts.append(at(t_done + (li - 1) * 0.05, line(X0, y, segs)))
    n_out = sum(1 for _, ei, li in rows if ei == newest and li > 0)
    t_prompt = t_done + n_out * 0.05 + 0.15
    yp = Y0 + (len(rows) + 1) * LH
    prompt = [("guest", "acc"), ("@shash-os", "fg"), (":~$ ", "dim")]
    parts.append(at(t_prompt, line(X0, yp, prompt) + cursor(X0 + 18 * CW, yp)))

    total = state.get("total", 0)
    last = f" | last: @{history[-1]['user']}" if history else ""
    body = (bezel(th, W, H, 14) +
            "".join(f'<circle cx="{26 + i * 20}" cy="{TB / 2 + 1}" r="6" fill="{c}"/>'
                    for i, c in enumerate(("#ff5f56", "#ffbd2e", "#27c93f"))) +
            f'<text x="92" y="{TB / 2 + 5}" fill="{th["bartext"]}" font-size="13" font-weight="700">'
            f'guest@shash-os: ~ (shared shell)</text>'
            f'<text x="{W - 22}" y="{TB / 2 + 5}" text-anchor="end" fill="{th["bartext"]}" font-size="11">'
            f'{total:,} cmds{last}</text>'
            f'<rect x="{SX}" y="{SY}" width="{SW}" height="{SH}" rx="{RX}" fill="url(#scr)"/>'
            f'<g clip-path="url(#screen)"><g class="flk" filter="url(#glow)">{"".join(parts)}</g></g>'
            + crt_overlay(SX, SY, SW, SH, RX))
    defs = crt_defs(th, SX, SY, SW, SH, RX) + "".join(d.defs)
    title = (f"SHASH-OS shared terminal on {prof['name']}'s profile: {total} commands run so far"
             + (f", latest: {history[-1]['cmd']}" if history else ""))
    return wrap_svg(W, H, title, defs, body, th)


# --------------------------------------------------------------------------- README sync
COMMAND_ROW = ["whoami", "ls projects", "nmap skills", "cat missions", "neofetch", "netstat",
               "fortune", "cowsay", "sl", "sudo hire-me", "help"]


def issue_link(cmd):
    import urllib.parse
    login = PROFILE["login"]
    q = urllib.parse.urlencode({
        "title": f"cmd: {cmd}",
        "body": "Press **Submit new issue**. SHASH-OS runs your command and adds it to the shared terminal "
                "on the profile (usually within a minute). Change the command in the title if you like - "
                "keep the `cmd:` prefix. `help` lists everything.",
    }, quote_via=urllib.parse.quote)
    return f"https://github.com/{login}/{login}/issues/new?{q}"


def profile_blocks():
    p = PROFILE
    login = p["login"]
    contacts = " · ".join(f'<a href="{c["url"]}"><code>{c["name"]}</code></a>' for c in p["contacts"])
    contacts += f' · <a href="https://github.com/{login}?tab=repositories&sort=updated"><code>repos</code></a>'
    commands = " · ".join(f"[`{c}`]({issue_link(c)})" for c in COMMAND_ROW)
    now_jobs = " and ".join(f"{j['title']} @ {j['org']}" for j in p["jobs"] if j["status"] == "now")
    nxt = " and ".join(f"{j['title']} @ {j['org']}" for j in p["jobs"] if j["status"] == "upcoming")
    whoami = "\n".join([
        "```yaml",
        f"name: {p['name']}",
        f"role: {p['role']}",
        f"location: {p['location']}",
        f"currently: {now_jobs}",
        f"upcoming: {nxt}",
        "interests: [" + ", ".join(f'"{i}"' for i in p["interests"]) + "]",
        f"fun_fact: \"{p['fun_fact']}\"",
        "```"])
    nmap = ["```", "PORT      STATE  SERVICE             PROFICIENCY",
            "───────── ────── ─────────────────── ──────────────────────────────────────"]
    for port, svc, pct, note in p["skills"]:
        bar = "█" * (pct // 4) + "░" * (24 - pct // 4)
        nmap.append(f"{port:<9} open   {svc:<19} {bar}  {pct}%{('  ' + note) if note else ''}")
    nmap.append("```")
    missions = ["```diff"] + [f"{sym} [{status}]{' ' * (10 - len(status))}{text}"
                              for sym, status, text in p["missions"]] + ["```"]
    # "whoami" and "nmap" blocks are only written if the README has their markers.
    return {"contacts": contacts, "commands": commands, "whoami": whoami,
            "nmap": "\n".join(nmap), "missions": "\n".join(missions)}


def picture(base, version, alt):
    login = PROFILE["login"]

    def url(theme):
        return f"https://raw.githubusercontent.com/{login}/{login}/main/assets/{base}-{theme}.svg?v={version}"

    return (f'<picture>\n'
            f'  <source media="(prefers-color-scheme: dark)" srcset="{url("dark")}">\n'
            f'  <source media="(prefers-color-scheme: light)" srcset="{url("light")}">\n'
            f'  <img alt="{alt}" src="{url("dark")}" width="100%">\n'
            f'</picture>')


def set_block(text, key, content):
    pat = re.compile(rf"(<!-- shash-os:{key} -->)(.*?)(<!-- /shash-os:{key} -->)", re.S)
    return pat.sub(lambda m: f"{m.group(1)}\n{content}\n{m.group(3)}", text)


def sync_readme(boot_version=None, term_version=None):
    if not README.exists():
        return
    text = README.read_text(encoding="utf-8")
    for key, block in profile_blocks().items():
        text = set_block(text, key, block)
    if boot_version is not None:
        text = set_block(text, "boot", picture(
            "boot", boot_version,
            "SHASH-OS boot sequence: BIOS self test, login, then neofetch with live GitHub stats"))
    if term_version is not None:
        text = set_block(text, "terminal", picture(
            "terminal", term_version, "SHASH-OS shared terminal: the latest commands typed by visitors"))
    README.write_text(text, encoding="utf-8")


def write_boot():
    stats = load_json("stats.json", None)
    if stats is None:
        raise SystemExit("data/stats.json missing - run scripts/stats.py first")
    ASSETS.mkdir(exist_ok=True)
    svgs = {theme: render_boot(stats, PROFILE, theme) for theme in THEMES}
    for theme, svg in svgs.items():
        (ASSETS / f"boot-{theme}.svg").write_text(svg, encoding="utf-8")
    sync_readme(boot_version=content_version(svgs))


def write_terminal():
    state = load_json("terminal.json", {"history": [], "total": 0, "visitors": []})
    ASSETS.mkdir(exist_ok=True)
    svgs = {theme: render_terminal(state, PROFILE, theme) for theme in THEMES}
    for theme, svg in svgs.items():
        (ASSETS / f"terminal-{theme}.svg").write_text(svg, encoding="utf-8")
    sync_readme(term_version=content_version(svgs))


def content_version(svgs):
    """Fingerprint of the rendered images: any visual change gets a fresh URL past GitHub's image cache."""
    import hashlib
    return hashlib.sha1("".join(svgs[k] for k in sorted(svgs)).encode()).hexdigest()[:12]


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("boot", "all"):
        write_boot()
    if what in ("terminal", "all"):
        write_terminal()
    print(f"rendered: {what}")
