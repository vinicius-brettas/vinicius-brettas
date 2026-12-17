"""Update public profile activity using only GitHub's REST API."""
import os
import json
import re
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
    page = 1
    while True:
        repos = api("/users/" + quote(OWNER, safe="") + "/repos", type="owner", per_page=100, page=page)
        for repo in repos:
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

if __name__ == "__main__":
    main()
