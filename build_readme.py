"""Refresh the generated blocks of README.md. Standard library only."""

import json
import os
import pathlib
import re
import urllib.request
import xml.etree.ElementTree as ET

USER = "GongJiYang"
FEED = "https://gongjiyang.github.io/feed.xml"
LIMIT = 5
README = pathlib.Path(__file__).parent / "README.md"
ATOM = {"a": "http://www.w3.org/2005/Atom"}

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 100, after: $after, privacy: PUBLIC,
                 isFork: false, ownerAffiliations: OWNER) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        releases(first: 3, orderBy: {field: CREATED_AT, direction: DESC}) {
          nodes { tagName publishedAt url isDraft }
        }
      }
    }
  }
}
"""


def fetch(url, data=None, headers=None):
    request = urllib.request.Request(
        url, data=data, headers={"User-Agent": "readme-builder", **(headers or {})}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def link(text, url, date):
    text = re.sub(r"([\\\[\]<>*_`])", r"\\\1", " ".join(text.split()))
    return f"[{text}]({url})<br><sub>{date[:10]}</sub>"


def posts():
    entries = ET.fromstring(fetch(FEED)).findall("a:entry", ATOM)
    if not entries:
        raise SystemExit("The feed has no entries; leaving README.md unchanged")
    items = [
        (
            entry.findtext("a:published", "", ATOM),
            entry.findtext("a:title", "", ATOM),
            entry.find("a:link", ATOM).get("href"),
        )
        for entry in entries
    ]
    items.sort(reverse=True)
    return [link(title, url, date) for date, title, url in items[:LIMIT]]


def releases():
    found, after = [], None
    while True:
        body = {"query": QUERY, "variables": {"login": USER, "after": after}}
        result = json.loads(
            fetch(
                "https://api.github.com/graphql",
                json.dumps(body).encode(),
                {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
            )
        )
        if result.get("errors"):
            raise SystemExit(result["errors"])
        page = result["data"]["user"]["repositories"]
        for repo in page["nodes"]:
            for release in repo["releases"]["nodes"]:
                if release["isDraft"]:
                    continue
                name = f"{repo['name']} {release['tagName']}"
                found.append((release["publishedAt"], name, release["url"]))
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    found.sort(reverse=True)
    return [link(name, url, date) for date, name, url in found[:LIMIT]]


def replace_block(source, name, lines):
    start, end = f"<!-- {name} starts -->", f"<!-- {name} ends -->"
    pattern = re.compile(f"{re.escape(start)}.*?{re.escape(end)}", re.S)
    if len(pattern.findall(source)) != 1:
        raise SystemExit(f"README.md needs exactly one {name} block")
    # Blank lines keep each item a separate Markdown paragraph inside <td>.
    block = "\n\n".join([start, *lines, end])
    return pattern.sub(lambda _: block, source)


if __name__ == "__main__":
    text = README.read_text(encoding="utf-8")
    text = replace_block(text, "posts", posts())
    text = replace_block(text, "releases", releases())
    README.write_text(text, encoding="utf-8")
