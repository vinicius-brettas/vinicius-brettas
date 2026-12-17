"""Update public profile activity using only GitHub's REST API."""
import os
import json
import re
from xml.sax.saxutils import escape
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode, quote

OWNER = os.environ["PROFILE_OWNER"]
TOKEN = os.environ["GITHUB_TOKEN"]
START = "<!-- activity:start -->"
END = "<!-- activity:end -->"

def api(path, **params):
    url = "https://api.github.com" + path
    if params:
        url += "?" + urlencode(params)
    req = Request(url, headers={"Authorization": "Bearer " + TOKEN,
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    with urlopen(req, timeout=30) as response:
        return json.load(response)

def search(query, limit=1):
    data = api("/search/issues", q=query, sort="updated", order="desc", per_page=limit)
    if data.get("incomplete_results"):
        raise RuntimeError("Incomplete GitHub search results")
    return data

def safe(value):
    return re.sub(r"[\r\n]+", " ", value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;").replace("!", "&#33;").replace("`", "&#96;")

def main():
    since = (datetime.now(timezone.utc) - timedelta(days=365)).date().isoformat()
    query = f"is:pr is:public author:{OWNER} created:>={since} -repo:{OWNER}/{OWNER}"
    prs = search(query, 10)
    merged = search(query + " is:merged")["total_count"]
    opened = search(query + " is:open")["total_count"]
    lines = ["### Pull requests públicos | Public pull requests",
             "", "Últimos 365 dias, excluindo este perfil / Last 365 days, excluding this profile.", "",
             "| Total | Merged | Open |", "| ---: | ---: | ---: |",
             f"| {prs['total_count']} | {merged} | {opened} |", "",
             "### Atividade recente | Recent activity", "",
             "| Repository | Pull request | Status |", "| --- | --- | --- |"]
    for pr in prs["items"]:
        name = pr["repository_url"].split("/repos/", 1)[1]
        status = "Merged" if (pr.get("pull_request") or {}).get("merged_at") else ("Open" if pr["state"] == "open" else "Closed")
        url = "https://github.com/" + quote(name, safe="/") + "/pull/" + str(int(pr["number"]))
        lines.append(f"| {safe(name)} | [#{pr['number']}]({url}) | {status} |")
    if not prs["items"]:
        lines.append("| — | No public pull requests | — |")
    lines += ["", "### Linguagens | Languages", ""]
    totals = {}
    public_repos = 0
    page = 1
    while True:
        repos = api("/users/" + quote(OWNER, safe="") + "/repos", type="owner", per_page=100, page=page)
        for repo in repos:
            if not repo["private"] and repo["name"] != OWNER:
                public_repos += 1
            if repo["private"] or repo["fork"] or repo["name"] == OWNER:
                continue
            for lang, size in api("/repos/" + quote(repo["full_name"], safe="/") + "/languages").items():
                totals[lang] = totals.get(lang, 0) + size
        if len(repos) < 100:
            break
        page += 1
    total = sum(totals.values())
    if total:
        lines += ["Percentual de bytes de código em repositórios públicos próprios, sem forks / Share of code bytes in owned public repositories, excluding forks.", ""]
        for lang, size in sorted(totals.items(), key=lambda x: (-x[1], x[0])):
            lines.append(f"- {safe(lang)}: {size / total:.1%}")
    else:
        lines.append("No public language data.")
    render_cards(prs["total_count"], merged, opened, public_repos, totals)
    lines += ["", "_Updated automatically using GitHub Actions._"]
    path = Path("README.md")
    old = path.read_text(encoding="utf-8")
    if old.count(START) != 1 or old.count(END) != 1 or old.index(START) > old.index(END):
        raise RuntimeError("Invalid activity markers")
    before, rest = old.split(START, 1)
    _, after = rest.split(END, 1)
    new = before + START + "\n\n" + "\n".join(lines) + "\n\n" + END + after
    if new != old:
        path.write_text(new, encoding="utf-8")

def svg(height, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="{height}" viewBox="0 0 800 {height}"><rect width="800" height="{height}" rx="16" fill="#0d1117"/><g font-family="system-ui,Segoe UI,sans-serif">{body}</g></svg>'

def label(x, y, value, size, color):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{escape(str(value))}</text>'

def render_cards(total, merged, opened, repos, languages):
    cards = ""
    for i, (name, value, color) in enumerate([
        ("Pull requests", total, "#58a6ff"), ("Merged PRs", merged, "#a371f7"),
        ("Open PRs", opened, "#3fb950"), ("Public repositories", repos, "#38bdf8")]):
        x, y = 12 + (i % 2) * 394, 12 + (i // 2) * 104
        cards += f'<rect x="{x}" y="{y}" width="382" height="94" rx="12" fill="#111b29" stroke="#28476a"/>'
        cards += label(x+20, y+38, value, 30, color) + label(x+20, y+68, name, 17, "#b1bac4")
    cards += label(24, 241, "Public PRs created in the last 365 days · Profile excluded", 14, "#a5c9f5")
    Path("assets/github-stats.svg").write_text(svg(258, cards), encoding="utf-8")
    colors = {"Java":"#b07219", "TypeScript":"#3178c6", "JavaScript":"#f1e05a", "Python":"#3572A5", "HTML":"#e34c26", "CSS":"#a371f7"}
    palette = ["#58a6ff", "#3fb950", "#a371f7", "#f0883e", "#38bdf8"]
    items = sorted(languages.items(), key=lambda item: (-item[1], item[0]))
    total_bytes = sum(languages.values())
    body = label(24, 32, "Language distribution", 21, "#58a6ff")
    x = 24
    if total_bytes:
        for i, (name, size) in enumerate(items):
            color = colors.get(name, palette[i % len(palette)])
            width = 752 * size / total_bytes
            body += f'<rect x="{x:.3f}" y="48" width="{width:.3f}" height="12" fill="{color}"/>'
            x += width
            y = 88 + i * 26
            body += f'<circle cx="30" cy="{y-5}" r="5" fill="{color}"/>'
            body += label(44, y, name, 16, "#e6edf3") + label(690, y, f"{size/total_bytes:.1%}", 16, "#a5c9f5")
    else:
        body += label(24, 84, "No public language data", 16, "#a5c9f5")
    Path("assets/languages.svg").write_text(svg(max(110, 100+len(items)*26), body), encoding="utf-8")

if __name__ == "__main__":
    main()
