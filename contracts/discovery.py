# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }

from datetime import date
import html
import json
import re
from urllib.parse import urlencode

import genlayer as gl


def read_url(url, render=False):
    try:
        if render:
            return gl.nondet.web.render(url, mode="html")
        response = gl.nondet.web.get(url)
        return response.body.decode("utf-8") if response.status == 200 and response.body else ""
    except Exception:
        return ""


def xml_field(item, key):
    found = re.search(rf"<{key}(?:\s[^>]*)?>(.*?)</{key}>", item, re.S | re.I)
    if not found:
        return ""
    text = found[1].strip()
    return text[9:-3] if text.startswith("<![CDATA[") and text.endswith("]]>") else html.unescape(text)


def plain(value):
    value = re.sub(r"</?(?:p|br|div|li)\b[^>]*>", " ", value, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", value)).split())


def search_results(query, provider):
    if provider == "index":
        params = urlencode({"q": query})
        for host, path in (("html.duckduckgo.com", "html"), ("lite.duckduckgo.com", "lite")):
            url = f"https://{host}/{path}/?{params}"
            page = read_url(url)
            for attempt in range(2):
                links = []
                for attrs, title in re.findall(r"<a\b([^>]*)>(.*?)</a>", page, re.S | re.I):
                    if not re.search(r'\bclass="[^"]*\b(?:result-link|result__a)\b', attrs):
                        continue
                    target = re.search(r'\bhref="([^"]+)"', attrs)
                    if target:
                        links.append([plain(title), html.unescape(target[1])])
                if links:
                    return json.dumps(links[:16], ensure_ascii=False)
                if attempt == 0:
                    page = read_url(url, render=True)
        return "[]"
    params = urlencode({"q": query, "format": "rss"})
    endpoint = "https://www.bing.com/news/search?" if provider == "news" else "https://www.bing.com/search?"
    text = read_url(endpoint + params)
    matches = re.findall(r"<item\b[^>]*>(.*?)</item>", text, re.S | re.I)
    return json.dumps([[plain(xml_field(item, "title")), xml_field(item, "link")] for item in matches[:24]], ensure_ascii=False)


def fixtures_data():
    root = "https://fantasy.premierleague.com/api/"
    fixtures = json.loads(read_url(root + "fixtures/"))
    bootstrap = json.loads(read_url(root + "bootstrap-static/"))
    teams = [[team["id"], team["name"], team["short_name"]] for team in bootstrap["teams"]]
    keys = ("event", "id", "code", "team_h", "team_a", "kickoff_time", "team_h_score", "team_a_score", "finished")
    rows = [[fixture[key] for key in keys] for fixture in fixtures]
    return json.dumps({"teams": teams, "fixtures": rows}, separators=(",", ":"))


def post_entries(start, end):
    url = "https://trumpstruth.org/feed?" + urlencode({"start_date": start, "end_date": end, "limit": "100"})
    text = read_url(url)
    if not text:
        return ""
    posts = []
    for item in re.findall(r"<item\b[^>]*>(.*?)</item>", text, re.S):
        if xml_field(item, "archive:postType") != "original" or xml_field(item, "archive:removed") == "true":
            continue
        posts.append([xml_field(item, "link"), xml_field(item, "truth:originalUrl"),
                      xml_field(item, "pubDate"), plain(xml_field(item, "description"))[:2000]])
    return json.dumps(posts, ensure_ascii=False)


class Discovery(gl.contract.Contract):
    def __init__(self):
        pass

    @gl.public.write
    def search(self, query: str, provider: str) -> str:
        query = " ".join(query.split())
        if not any(c.isalnum() for c in query) or not query.isprintable() or not 3 <= len(query) <= 240 or provider not in ("web", "news", "index"):
            raise gl.vm.UserError("Enter a search query")
        return gl.eq_principle.strict_eq(lambda: search_results(query, provider))

    @gl.public.write
    def football(self) -> str:
        return gl.eq_principle.strict_eq(fixtures_data)

    @gl.public.write
    def posts(self, start: str, end: str) -> str:
        if any(re.fullmatch(r"20\d\d-\d\d-\d\d", value) is None for value in (start, end)):
            raise gl.vm.UserError("Invalid date")
        try:
            if date.fromisoformat(start) > date.fromisoformat(end):
                raise ValueError()
        except ValueError:
            raise gl.vm.UserError("Invalid date range")
        return gl.eq_principle.strict_eq(lambda: post_entries(start, end))
