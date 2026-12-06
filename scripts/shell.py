#!/usr/bin/env python3
"""SHASH-OS shared shell.

Visitors open an issue titled "cmd: <command>". This script (run by the shell workflow):
  1. lists every open issue whose title starts with "cmd:",
  2. matches the command against a fixed table below - input is NEVER executed,
  3. appends known commands + output to data/terminal.json (unknown ones are only
     answered in the issue, so arbitrary text never lands on the profile),
  4. replies on the issue, closes it, and re-renders the terminal SVGs.

Local test without GitHub:  python scripts/shell.py --local "nmap skills" --user someone
"""
import argparse
import datetime as dt
import json
import os
import random
import sys
import textwrap
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
STATE_FILE = DATA / "terminal.json"
PROFILE = render.PROFILE
LOGIN = PROFILE["login"]
MAX_HISTORY = 60
MAX_CMD_LEN = 60
MAX_PER_RUN = 25


def stats():
    return render.load_json("stats.json", {})


def num(v):
    return render.num(v)


def now():
    return dt.datetime.now(dt.timezone.utc)


issue_link = render.issue_link


# --------------------------------------------------------------------------- commands
def c_help(_):
    return [
        "SHASH-OS shared shell - anything you run here shows up for every visitor:",
        "  whoami         about me              ls projects    pinned repos",
        "  nmap skills    skill scan            cat missions   current quests",
        "  neofetch       system info           netstat        where to find me",
        "  uptime         time online           fortune        random wisdom",
        "  sudo hire-me   you know you want to  cowsay         a cow, saying things",
        "  ping shash     latency check         sl             all aboard",
        "  history        recent visitors       date           server time",
    ]


def c_whoami(_):
    now_jobs = " | ".join(f"{j['title']} @ {j['short_org']}" for j in PROFILE["jobs"] if j["status"] == "now")
    nxt = " | ".join(f"{j['title']} @ {j['org']}" for j in PROFILE["jobs"] if j["status"] == "upcoming")
    return [
        f"name:      {PROFILE['name']}",
        f"role:      {PROFILE['role']} ({PROFILE['location']})",
        f"now:       {now_jobs}",
        f"next:      {nxt} (upcoming)",
        f"interests: {', '.join(PROFILE['interests'])}",
        f"fun_fact:  \"{PROFILE['fun_fact']}\"",
    ]


def c_ls(_, hidden=False):
    out = []
    if hidden:
        out += ["drwx------  .ssh/                 (nope)", "-rw-------  .env                  (also nope)"]
    for p in stats().get("projects", [])[:6]:
        desc = p["description"][:42].rstrip() or "-"
        out.append(f"drwxr-xr-x  {p['name'][:26]:<26} *{p['stars']:<3} {p['language'][:10]:<10} {desc}")
    return out or ["ls: syncing repositories with github..."]


def c_nmap(_):
    out = ["PORT      STATE  SERVICE             PROFICIENCY",
           "--------- ------ ------------------- ------------------------------"]
    for port, svc, pct, note in PROFILE["skills"]:
        bar = "█" * (pct // 4) + "░" * (24 - pct // 4)
        out.append(f"{port:<9} open   {svc:<19} {bar}  {pct}%{('  ' + note) if note else ''}")
    return out


def c_missions(_):
    return [f"{sym} [{status}]{' ' * (10 - len(status))}{text}" for sym, status, text in PROFILE["missions"]]


def c_neofetch(_):
    s = stats()
    created = dt.datetime.fromisoformat(s["created_at"]) if s.get("created_at") else now()
    nxt = ", ".join(f"{j['short_title']} @ {j['short_org']}" for j in PROFILE["jobs"] if j["status"] == "upcoming")
    return [
        f"guest@shash-os  OS: SHASH-OS 2.0 LTS   Uptime: {render.uptime(created)} on GitHub",
        f"Repos: {num(s.get('repos'))}   Stars: {num(s.get('stars'))}   Followers: {num(s.get('followers'))}   "
        f"Contributions: {num(s.get('contributions'))}",
        f"Langs: {', '.join(f'{n} {p}%' for n, p in s.get('languages', [])[:3])}   Next: {nxt}",
    ]


def c_netstat(_):
    out = ["Proto  Local Address      Foreign Address                              State"]
    for c in PROFILE["contacts"]:
        out.append(f"tcp    shash-os:443       {c['label']:<44} ESTABLISHED")
    return out


def c_uptime(_):
    s = stats()
    created = dt.datetime.fromisoformat(s["created_at"]) if s.get("created_at") else now()
    days = (now() - created).days
    users = len(load_state()["visitors"]) + 1
    return [f" {now():%H:%M:%S} up {days} days, {users} user{'s' if users != 1 else ''}, "
            f"load average: {num(s.get('commits'))} commits, {num(s.get('repos'))} repos"]


def c_date(_):
    return [now().strftime("%a %b %d %H:%M:%S UTC %Y")]


def c_fortune(_):
    return [random.choice(PROFILE["fortunes"])]


def c_cowsay(_):
    text = random.choice(PROFILE["fortunes"])
    lines = textwrap.wrap(text, 38) or [""]
    w = max(len(l) for l in lines)
    out = [" " + "_" * (w + 2)]
    if len(lines) == 1:
        out.append(f"< {lines[0]:<{w}} >")
    else:
        for i, l in enumerate(lines):
            left, right = ("/", "\\") if i == 0 else (("\\", "/") if i == len(lines) - 1 else ("|", "|"))
            out.append(f"{left} {l:<{w}} {right}")
    out.append(" " + "-" * (w + 2))
    out += ["        \\   ^__^", "         \\  (oo)\\_______", "            (__)\\       )\\/\\",
            "                ||----w |", "                ||     ||"]
    return out


def c_hire(_):
    out = ["[sudo] password for guest: ",
           "access granted. initiating recruitment protocol..."]
    for c in PROFILE["contacts"][:2]:
        out.append(f"  -> {c['label']}")
    out.append("status: open to interesting problems. response time: fast.")
    return out


def c_sudo(_):
    return ["guest is not in the sudoers file. This incident will be reported.",
            "(psst: 'sudo hire-me' is the only sudo that works here)"]


def c_rm(_):
    return ["rm: cannot remove '/': nice try.",
            "this incident has been logged (and honestly, appreciated)."]


def c_ping(_):
    return ["PING shash (127.0.0.1): 56 data bytes",
            "64 bytes from shash: icmp_seq=0 ttl=64 time=0.42 ms",
            "64 bytes from shash: icmp_seq=1 ttl=64 time=0.39 ms",
            "64 bytes from shash: icmp_seq=2 ttl=64 time=0.41 ms",
            "--- 0% packet loss. fastest replies on linkedin. ---"]


def c_sl(_):
    return ["   ____",
            "  |SH|_____    ________",
            "  |  |  .  |__| SHASH  |   choo choo!",
            " _|__|_____|__|__OS____|_",
            "   O-O  O-O     O-O  O-O     (you typed 'sl' - did you mean 'ls'?)"]


def c_history(_):
    hist = load_state()["history"][-8:]
    if not hist:
        return ["history: empty. you could be the first."]
    start = load_state()["total"] - len(hist) + 1
    return [f" {start + i:>5}  @{e['user']:<20} {e['cmd']}" for i, e in enumerate(hist)]


def c_exit(_):
    return ["logout: there is no escape. the shell stays open for the next visitor."]


def c_editor(_):
    return ["you are now trapped in vim. (open another issue with  cmd: :q!  to escape)"]


def c_vim_quit(_):
    return ["you escaped vim. most people never do. respect."]


def c_secret(_):
    return ["Permission denied.", "good recon though - OWASP A01 (Broken Access Control) noted."]


def c_hack(_):
    return ["[*] scanning target... [*] enumerating... [!] target is a portfolio.",
            "suggestion: try 'nmap skills' instead."]


def c_chess(_):
    return ["chess engine warming up... a playable board is coming to this terminal soon.",
            "meanwhile: Chessworld.ai is where I build the real thing."]


def c_clear(_):
    return ["clear: this is a shared screen - only root can wipe it. try 'history' instead."]


def c_pwd(_):
    return [f"/home/guest/{LOGIN}"]


def c_git(_):
    s = stats()
    return ["On branch main",
            f"Your branch is ahead of 'origin/expectations' by {num(s.get('commits'))} commits.",
            "nothing to commit, working tree clean (for once)"]


def c_coffee(_):
    return ["make: *** No rule to make target 'coffee'. Stop.", "(the dev is the coffee machine here)"]


def c_python(_):
    return ["Python 3.12 (shash-os) on github", ">>> import antigravity", "you are now flying. pip install wings"]


def c_uname(_):
    s = stats()
    return [f"SHASH-OS shash-os 2.0.{s.get('repos', 0)}-lts #{s.get('commits') or 0} SMP x86_64 GNU/Bangalore"]


EXACT = {
    "help": c_help, "?": c_help, "man": c_help, "commands": c_help,
    "whoami": c_whoami, "who": c_whoami, "id": c_whoami, "finger": c_whoami, "cat whoami.yaml": c_whoami,
    "ls": c_ls, "ls projects": c_ls, "ls ~/projects": c_ls, "ls -l": c_ls, "ll": c_ls, "dir": c_ls,
    "ls -a": lambda a: c_ls(a, True), "ls -la": lambda a: c_ls(a, True), "ls -al": lambda a: c_ls(a, True),
    "cat missions": c_missions, "cat missions.log": c_missions, "cat /var/log/missions.log": c_missions,
    "missions": c_missions,
    "neofetch": c_neofetch, "fastfetch": c_neofetch, "screenfetch": c_neofetch,
    "netstat": c_netstat, "netstat -connections": c_netstat, "contact": c_netstat, "ifconfig": c_netstat,
    "socials": c_netstat,
    "uptime": c_uptime, "date": c_date, "fortune": c_fortune,
    "sudo hire-me": c_hire, "sudo hire me": c_hire, "hire-me": c_hire, "hire me": c_hire, "sudo hireme": c_hire,
    "sl": c_sl, "history": c_history,
    "exit": c_exit, "logout": c_exit, "quit": c_exit, ":q": c_exit, ":wq": c_exit, ":q!": c_vim_quit,
    "vim": c_editor, "vi": c_editor, "nano": c_editor, "emacs": c_editor,
    "cat .env": c_secret, "cat secrets": c_secret, "cat /etc/shadow": c_secret, "cat /etc/passwd": c_secret,
    "chess": c_chess, "play chess": c_chess, "stockfish": c_chess,
    "clear": c_clear, "cls": c_clear, "reset": c_clear,
    "pwd": c_pwd, "git status": c_git, "git log": c_git,
    "make coffee": c_coffee, "coffee": c_coffee, "python": c_python, "python3": c_python,
    "uname -a": c_uname, "uname": c_uname,
}
PREFIX = [("nmap", c_nmap), ("cowsay", c_cowsay), ("sudo ", c_sudo), ("rm ", c_rm),
          ("ping", c_ping), ("hack", c_hack)]


def normalize(raw):
    cmd = " ".join(raw.strip().split())
    while cmd[:1] in ("$", ">", "#"):
        cmd = cmd[1:].strip()
    return cmd[:MAX_CMD_LEN]


def run_command(raw):
    """Returns (known, display_cmd, output_lines). Nothing is ever executed."""
    cmd = normalize(raw)
    if not cmd or any(not (32 <= ord(ch) < 127) for ch in cmd):
        return False, cmd, []
    key = cmd.lower()
    fn = EXACT.get(key)
    if fn is None:
        for prefix, handler in PREFIX:
            if key == prefix.strip() or key.startswith(prefix):
                fn = handler
                break
    if fn is None:
        return False, cmd, []
    display = key if len(key) <= 40 else key[:40]
    return True, display, [l[:100] for l in fn(key)][:12]


# --------------------------------------------------------------------------- state
_STATE = None


def load_state():
    global _STATE
    if _STATE is None:
        _STATE = render.load_json("terminal.json", {"history": [], "total": 0, "visitors": []})
    return _STATE


def record(user, cmd, out):
    st = load_state()
    st["history"].append({"user": user, "cmd": cmd, "out": out, "t": now().isoformat(timespec="seconds")})
    st["history"] = st["history"][-MAX_HISTORY:]
    st["total"] = st.get("total", 0) + 1
    if user not in st["visitors"] and user != LOGIN:
        st["visitors"].append(user)
        st["visitors"] = st["visitors"][-2000:]


def save_state():
    STATE_FILE.write_text(json.dumps(load_state(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- GitHub API
def api(method, path, body=None):
    token = os.environ["GITHUB_TOKEN"]
    url = f"https://api.github.com{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "User-Agent": "shash-os-shell", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else None


def reply_body(user, known, cmd, out):
    safe = cmd.replace("`", "'")
    suggestions = " ".join(f"[`{c}`]({issue_link(c)})" for c in ("whoami", "nmap skills", "fortune", "sudo hire-me"))
    if known:
        shown = "\n".join([f"{user}@shash-os:~$ {safe}"] + out).replace("```", "'''")
        return (f"```console\n{shown}\n```\n"
                f"Done - your command is now on the shared terminal at **[github.com/{LOGIN}]"
                f"(https://github.com/{LOGIN})** (give it a minute and refresh).\n\n"
                f"Run another: {suggestions}")
    return (f"```console\n{user}@shash-os:~$ {safe}\nbash: {safe}: command not found\n```\n"
            f"That one isn't installed on SHASH-OS. Try [`help`]({issue_link('help')}) to see every "
            f"command, or: {suggestions}")


def process_issues():
    repo = os.environ.get("GITHUB_REPOSITORY", f"{LOGIN}/{LOGIN}")
    issues = api("GET", f"/repos/{repo}/issues?state=open&per_page=100&sort=created&direction=asc") or []
    handled = 0
    for iss in issues:
        if handled >= MAX_PER_RUN:
            break
        if "pull_request" in iss:
            continue
        title = iss.get("title") or ""
        if not title.lower().startswith("cmd:"):
            continue
        user = iss["user"]["login"]
        number = iss["number"]
        if iss["user"].get("type") == "Bot":
            api("PATCH", f"/repos/{repo}/issues/{number}", {"state": "closed", "state_reason": "not_planned"})
            continue
        known, cmd, out = run_command(title[4:])
        if known:
            record(user, cmd, out)
        api("POST", f"/repos/{repo}/issues/{number}/comments", {"body": reply_body(user, known, cmd, out)})
        api("PATCH", f"/repos/{repo}/issues/{number}",
            {"state": "closed", "state_reason": "completed" if known else "not_planned"})
        handled += 1
        print(f"#{number} @{user}: {cmd!r} -> {'ok' if known else 'unknown'}")
    return handled


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", help="run one command locally instead of reading issues")
    ap.add_argument("--user", default="guest")
    ap.add_argument("--dry", action="store_true", help="with --local: print only, don't save")
    args = ap.parse_args()
    if args.local is not None:
        known, cmd, out = run_command(args.local)
        print(f"{args.user}@shash-os:~$ {cmd}")
        print("\n".join(out) if known else f"bash: {cmd}: command not found")
        if known and not args.dry:
            record(args.user, cmd, out)
            save_state()
            render.write_terminal()
        return
    handled = process_issues()
    if handled:
        save_state()
        render.write_terminal()
    print(f"processed {handled} command issue(s)")


if __name__ == "__main__":
    main()
