#!/usr/bin/env python3
"""Fetch live GitHub stats for SHASH-OS and write data/stats.json.

In GitHub Actions this uses GITHUB_TOKEN (or an optional STATS_TOKEN secret) with the
GraphQL API, which gives everything: repos, stars, followers, languages, pinned repos,
all-time commits/contributions and streaks.
Without a token (local runs) it falls back to the public REST API; contribution and
streak numbers are then left as None and show up as "syncing" until the Action runs.
Nothing here is hardcoded - every number comes from GitHub on every run.
"""
import datetime as dt
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE = json.loads((ROOT / "data" / "profile.json").read_text(encoding="utf-8"))
LOGIN = PROFILE["login"]
OUT = ROOT / "data" / "stats.json"
TOKEN = (os.environ.get("STATS_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
NOW = dt.datetime.now(dt.timezone.utc)


def request(url, body=None):
    headers = {"User-Agent": "shash-os-readme", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read().decode())


def gql(query, **variables):
    res = request("https://api.github.com/graphql", {"query": query, "variables": variables})
    if res.get("errors"):
        raise RuntimeError(res["errors"])
    return res["data"]


def parse_time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def lang_percentages(weights):
    total = sum(weights.values()) or 1
    top = sorted(weights.items(), key=lambda kv: kv[1], reverse=True)[:4]
    return [[name, round(100 * w / total)] for name, w in top]


def streaks(days):
    """days: {date: count}. Current streak counts back from today (or yesterday if today is 0)."""
    today = NOW.date()
    d = today if days.get(today, 0) > 0 else today - dt.timedelta(days=1)
    current = 0
    while days.get(d, 0) > 0:
        current += 1
        d -= dt.timedelta(days=1)
    best = run = 0
    prev = None
    for day in sorted(k for k, v in days.items() if v > 0):
        run = run + 1 if prev and (day - prev).days == 1 else 1
        best = max(best, run)
        prev = day
    return current, best


MAIN_QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    allRepos: repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
    repos: repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, first: 100,
                        orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        name description stargazerCount pushedAt
        primaryLanguage { name }
      }
    }
    pinnedItems(first: 6, types: REPOSITORY) {
      nodes { ... on Repository { name description stargazerCount primaryLanguage { name } } }
    }
  }
}"""

YEAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}"""


def repo_entry(r):
    lang = r.get("primaryLanguage") or {}
    return {
        "name": r["name"],
        "description": (r.get("description") or "").strip(),
        "stars": r.get("stargazerCount", 0),
        "language": lang.get("name") or "-",
    }


def fetch_graphql():
    u = gql(MAIN_QUERY, login=LOGIN)["user"]
    created = parse_time(u["createdAt"])
    repos = u["repos"]["nodes"]
    # Languages are counted per repo (primary language), like the "Top Languages by Repo" card.
    # Counting bytes lets bundled/minified JavaScript drown out everything else.
    weights = {}
    for r in repos:
        lang = (r.get("primaryLanguage") or {}).get("name")
        if lang:
            weights[lang] = weights.get(lang, 0) + 1
    pinned = [repo_entry(r) for r in u["pinnedItems"]["nodes"] if r]
    if not pinned:
        pinned = [repo_entry(r) for r in sorted(repos, key=lambda r: (-r["stargazerCount"], r["name"]))[:6]]

    commits = private = contributions = 0
    days = {}
    start = created
    while start < NOW:
        end = min(start + dt.timedelta(days=365), NOW)
        c = gql(YEAR_QUERY, login=LOGIN, **{"from": start.isoformat(), "to": end.isoformat()})
        coll = c["user"]["contributionsCollection"]
        commits += coll["totalCommitContributions"]          # public commits
        private += coll["restrictedContributionsCount"]      # private-repo activity (GitHub only gives a total)
        contributions += coll["contributionCalendar"]["totalContributions"]
        for w in coll["contributionCalendar"]["weeks"]:
            for day in w["contributionDays"]:
                days[dt.date.fromisoformat(day["date"])] = day["contributionCount"]
        start = end
    current, best = streaks(days)
    last_push = max((parse_time(r["pushedAt"]) for r in repos if r.get("pushedAt")), default=NOW)
    return {
        "created_at": created.isoformat(),
        "repos": u["allRepos"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "followers": u["followers"]["totalCount"],
        "languages": lang_percentages(weights),
        "language_basis": "repos",
        "projects": pinned,
        "last_push": last_push.isoformat(),
        "commits": commits,
        "private_contributions": private,
        "contributions": contributions,
        "streak_current": current,
        "streak_best": best,
    }


def fetch_rest():
    u = request(f"https://api.github.com/users/{LOGIN}")
    repos = request(f"https://api.github.com/users/{LOGIN}/repos?per_page=100&type=owner&sort=pushed")
    own = [r for r in repos if not r.get("fork")]
    weights = {}
    for r in own:
        if r.get("language"):
            weights[r["language"]] = weights.get(r["language"], 0) + 1
    top = sorted(own, key=lambda r: (-r["stargazers_count"], r["name"]))[:6]
    projects = [{"name": r["name"], "description": (r.get("description") or "").strip(),
                 "stars": r["stargazers_count"], "language": r.get("language") or "-"} for r in top]
    last_push = max((parse_time(r["pushed_at"]) for r in own if r.get("pushed_at")), default=NOW)
    return {
        "created_at": parse_time(u["created_at"]).isoformat(),
        "repos": u["public_repos"],
        "stars": sum(r["stargazers_count"] for r in own),
        "followers": u["followers"],
        "languages": lang_percentages(weights),
        "language_basis": "repos",
        "projects": projects,
        "last_push": last_push.isoformat(),
        "commits": None,
        "private_contributions": None,
        "contributions": None,
        "streak_current": None,
        "streak_best": None,
    }


def main():
    previous = {}
    if OUT.exists():
        previous = json.loads(OUT.read_text(encoding="utf-8"))
    if TOKEN:
        stats = fetch_graphql()
        source = "graphql"
    else:
        stats = fetch_rest()
        source = "rest"
        # REST can't see contributions; keep the last values the Action fetched, if any.
        for k in ("commits", "private_contributions", "contributions", "streak_current", "streak_best"):
            if stats[k] is None and previous.get(k) is not None:
                stats[k] = previous[k]
    stats["fetched_at"] = NOW.isoformat(timespec="seconds")
    stats["source"] = source
    OUT.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(f"stats ({source}): repos={stats['repos']} stars={stats['stars']} followers={stats['followers']} "
          f"commits={stats['commits']} contributions={stats['contributions']} "
          f"streak={stats['streak_current']}/{stats['streak_best']}")


if __name__ == "__main__":
    main()
