"""Read public sources and resolve the two supported Sourcecheck search types."""

import json
import re
import unicodedata
import xml.etree.ElementTree as XML
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from urllib.parse import parse_qs, quote as urlquote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen


PREMIER = "https://fantasy.premierleague.com/api/"
ARCHIVE = "https://www.trumpstruth.org"
PROFILE = "https://truthsocial.com/@realDonaldTrump"
CHINESE_NAMES = {
    "ARS": ["阿森纳", "枪手"], "AVL": ["阿斯顿维拉", "维拉"], "BOU": ["伯恩茅斯"],
    "BRE": ["布伦特福德"], "BHA": ["布莱顿"], "CHE": ["切尔西"], "COV": ["考文垂"],
    "CRY": ["水晶宫"], "EVE": ["埃弗顿"], "FUL": ["富勒姆"], "HUL": ["赫尔城"],
    "IPS": ["伊普斯维奇"], "LEE": ["利兹联", "Leeds United"], "LIV": ["利物浦"],
    "MCI": ["曼城", "Manchester City"], "MUN": ["曼联", "曼徹斯特聯", "曼彻斯特联", "Manchester United", "Man United"],
    "NEW": ["纽卡斯尔", "纽卡", "Newcastle United"], "NFO": ["诺丁汉森林", "Nottingham Forest"],
    "TOT": ["热刺", "托特纳姆", "Tottenham Hotspur", "Tottenham"], "SUN": ["桑德兰"],
    "BUR": ["伯恩利"], "WOL": ["狼队", "Wolverhampton"], "WHU": ["西汉姆", "West Ham United"],
}
TOPICS = {
    "关税": ("tariff",), "停火": ("ceasefire",), "俄乌": ("russia", "ukraine"),
    "乌克兰": ("ukraine",), "普京": ("putin",), "美联储": ("federal reserve", "fed"),
    "移民": ("immigration", "immigrants"), "选举": ("election",), "伊朗": ("iran",),
    "中国": ("china", "chinese"), "加沙": ("gaza",), "夏令时": ("daylight saving",),
}
SCORE = re.compile(r"(?<![\d-])(\d{1,2})\s*(?:比|:|[-–])\s*(\d{1,2})(?![\d-])")
EXPLICIT_DATE = re.compile(r"\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)|(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})[日号]?")
QUOTED = re.compile(r'["“「](.+?)["”」]')
ORIGINAL_URL = re.compile(r"https://truthsocial\.com/@realDonaldTrump/(?:posts/)?\d+/?", re.I)
ARCHIVE_URL = re.compile(r"https://(?:www\.)?trumpstruth\.org/statuses/(\d+)")
VERIFY_DOMAINS = {
    "gov", "gov.uk", "edu", "europa.eu", "un.org", "who.int", "esa.int", "oecd.org", "worldbank.org",
    "bbc.com", "bbc.co.uk", "apnews.com", "reuters.com", "theguardian.com", "cnn.com", "abcnews.com",
    "abcnews.go.com", "cnbc.com", "aljazeera.com", "dw.com", "france24.com", "npr.org", "cbc.ca",
    "nature.com", "science.org", "scientificamerican.com", "space.com", "arstechnica.com", "nodejs.org",
    "python.org", "rust-lang.org", "premierleague.com", "fifa.com", "uefa.com", "espn.com", "apple.com",
    "microsoft.com", "google.com", "openai.com", "news.cn", "xinhuanet.com", "people.com.cn", "cctv.com",
    "chinanews.com.cn", "caixin.com", "thepaper.cn", "scmp.com",
}


class LookupError(ValueError):
    pass


@lru_cache(maxsize=64)
def cached_fetch(url, bucket):
    agent = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
             if url.startswith("https://lite.duckduckgo.com/") else "Sourcecheck/0.2 (+public fact-check preview)")
    request = Request(url, headers={"User-Agent": agent, "Accept": "*/*"})
    with urlopen(request, timeout=10) as response:
        data = response.read(12_000_001)
    if len(data) > 12_000_000:
        raise LookupError("数据源响应过大，请稍后重试。")
    return data


def fetch(url):
    return cached_fetch(url, int(monotonic() // 75))


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "br", "div", "li"):
            self.parts.append(" ")

    def handle_data(self, data):
        self.parts.append(data)


def plaintext(html):
    parser = PlainText()
    parser.feed(html)
    parser.close()
    return " ".join("".join(parser.parts).split())


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def extract_day(query, today):
    found = EXPLICIT_DATE.search(query)
    if found:
        year, month, day, chinese_year, chinese_month, chinese_day = found.groups()
        try:
            return date(int(year or chinese_year or today.year), int(month or chinese_month), int(day or chinese_day))
        except ValueError as error:
            raise LookupError("日期无效。可以用 2026-12-05 这样的格式。") from error
    for offset, pattern in ((2, r"前天"), (1, r"昨天|昨晚|\byesterday\b|\blast night\b"), (0, r"今天|今晚|\btoday\b|\btonight\b")):
        if re.search(pattern, query, re.I):
            return today - timedelta(days=offset)
    return None


def team_matches(query, teams):
    candidates = []
    for team in teams:
        aliases = [team["name"], team["short_name"], *CHINESE_NAMES.get(team["short_name"], [])]
        for alias in aliases:
            pattern = re.escape(alias) if not alias.isascii() else rf"(?<![a-z]){re.escape(alias)}(?![a-z])"
            match = re.search(pattern, query, re.I)
            if match:
                candidates.append((match.start(), -len(alias), team))
    seen = set()
    matches = []
    for _, _, team in sorted(candidates, key=lambda hit: hit[:2]):
        if team["id"] not in seen:
            matches.append(team)
            seen.add(team["id"])
    return matches


def sports_lookup(query, day, zone, now):
    teams = json.loads(fetch(PREMIER + "bootstrap-static/"))["teams"]
    matches = team_matches(query, teams)
    if len(matches) != 2 or not day or not re.fullmatch(r"Premier League: .+? vs .+? [0-9]{1,2}[-–:][0-9]{1,2} on 20[0-9]{2}-[0-9]{2}-[0-9]{2}",query,re.I):
        raise LookupError("请输入一支或两支英超球队，例如「曼联 2 比 1 赢了」。")
    team = matches[0]
    indexed = {item["id"]: item for item in teams}
    ids = {item["id"] for item in matches}
    fixtures = json.loads(fetch(PREMIER + "fixtures/"))
    candidates = []
    for fixture in fixtures:
        if not ids <= {fixture["team_h"], fixture["team_a"]} or not fixture.get("kickoff_time"):
            continue
        kickoff = datetime.fromisoformat(fixture["kickoff_time"])
        if kickoff.date() != day:
            continue
        if not day and (not fixture["finished"] or kickoff > now):
            continue
        candidates.append((kickoff, fixture))
    candidates.sort(key=lambda item: item[0], reverse=True)
    if len(candidates) != 1:
        return {"kind": "football", "verdict": "unknown", "message": "英超当前赛季数据中找不到符合条件的比赛。可以补充日期和对手。"}
    kickoff, match = candidates[0]
    home, away = indexed[match["team_h"]], indexed[match["team_a"]]
    hs, aw = match["team_h_score"], match["team_a_score"]
    completed = match["finished"] and isinstance(hs, int) and isinstance(aw, int)
    score = SCORE.search(EXPLICIT_DATE.sub("", query))
    expected = list(map(int, score.groups())) if score else None
    result_words = re.search(r"赢|获胜|战胜|击败|\b(?:won|beat)\b|输|不敌|负于|\blost\b|平局|战平|\b(?:drew|draw)\b", query, re.I)
    expected_outcome = None
    if result_words:
        value = result_words[0].lower()
        expected_outcome = 1 if value in ("赢", "获胜", "战胜", "击败", "won", "beat") else (-1 if value in ("输", "不敌", "负于", "lost") else 0)
    verdict = "unknown"
    chain = None
    source = PREMIER + "fixtures/?" + urlencode({"event": match["event"]}) if match["event"] else PREMIER + "fixtures/"
    if completed:
        actual = [hs, aw] if home["id"] == team["id"] else [aw, hs]
        outcome = (actual[0] > actual[1]) - (actual[0] < actual[1])
        verdict = "result"
        if expected or expected_outcome is not None:
            verdict = "true" if (expected is None or expected == actual) and (expected_outcome is None or expected_outcome == outcome) else "false"
            if match["event"]:
                chain = [match["event"], match["id"], match["code"], team["id"], kickoff.isoformat().replace("+00:00", "Z"),
                         expected or [], (expected_outcome + 1) if expected_outcome is not None else 3,
                         (away if team["id"] == home["id"] else home)["id"],
                         [team["name"], (away if team["id"] == home["id"] else home)["name"]]]
    display = lambda item: CHINESE_NAMES.get(item["short_name"], [item["name"]])[0]
    return {
        "kind": "football", "verdict": verdict, "home": display(home), "away": display(away),
        "homeScore": hs if completed else None, "awayScore": aw if completed else None,
        "kickoff": kickoff.isoformat(), "round": match["event"], "source": source, "chain": chain,
        "message": ("比赛尚无官方完场比分。" if not completed else
                    "按所填日期定位比赛。" if day else "未填写日期，按所选球队最近一场已完赛的英超比赛核验。"),
    }


def post_lookup(query, day, zone, today):
    quote = QUOTED.search(query)
    exact = normalized(quote[1]) if quote else ""
    query_normalized = normalized(query)
    topics = [word for label, words in TOPICS.items() if label in query_normalized for word in words]
    english_topic = re.search(r"\b(?:posted about|said about|say about)\s+([a-z][a-z ]{2,35})(?:[?!.]|$)", query_normalized)
    if english_topic and not topics:
        topics = [english_topic[1].strip()]
    explicit_topic = bool(re.search(r"说了|发文称|发文说|提到|\b(?:said|posted about)\b", query, re.I)
                          and not re.search(r"什么|哪些|什么消息|\bwhat\b", query, re.I))
    window = day or today
    if explicit_topic and not exact and not topics:
        return web_lookup(query, day)
    start = window - timedelta(days=1 if day or not (quote or topics or explicit_topic) else 7)
    end = window + timedelta(days=1)
    url = ARCHIVE + "/feed?" + urlencode({"start_date": start.isoformat(), "end_date": end.isoformat(), "limit": 250})
    entries = XML.fromstring(fetch(url)).findall("./channel/item")
    posts = []
    for entry in entries:
        archive = entry.findtext("link", "")
        original = entry.findtext("{https://truthsocial.com/ns}originalUrl", "")
        stamp = entry.findtext("pubDate", "")
        content = plaintext(entry.findtext("description", ""))
        post_type = entry.findtext("{https://www.trumpstruth.org/rss-extensions}postType", "")
        removed = entry.findtext("{https://www.trumpstruth.org/rss-extensions}removed", "") == "true"
        reference = ARCHIVE_URL.fullmatch(archive)
        if not reference or not stamp or not content or (post_type and post_type != "original") or removed:
            continue
        published = parsedate_to_datetime(stamp)
        local_day = published.astimezone(timezone.utc).date()
        if day and day != local_day or not day and not (start <= local_day <= today):
            continue
        text = normalized(content)
        exact_match = 8 <= len(exact) <= 180 and exact in text
        position = text.find(exact) if exact_match else 0
        match_topic = any(re.search(rf"\b{re.escape(term)}\w*\b", text) for term in topics)
        if exact and not exact_match or topics and not (match_topic or exact_match):
            continue
        # Excerpts are bounded; the original and archive are always linked.
        snippet = " ".join(content[max(0, position - 20):].split()[:25])
        utc_day = published.astimezone(timezone.utc).date().isoformat()
        posts.append({
            "id": reference[1], "archive": archive, "original": original if ORIGINAL_URL.fullmatch(original) else "",
            "published": published.isoformat(), "excerpt": snippet[:220],
            "exact": exact_match, "chain": [reference[1], utc_day, quote[1]] if exact_match else None,
        })
    posts.sort(key=lambda item: item["published"], reverse=True)
    verdict = "true" if exact and posts else "unknown" if exact or topics or explicit_topic or not posts else "posts"
    if exact:
        message = "在日期范围内找到包含该原话的存档。" if posts else "在所查日期的存档中没有找到这段原话，证据不足。"
    elif topics or explicit_topic:
        message = ("以下是按关键词匹配的相关发文。核对原话时，请用引号标出英文原句。" if posts else
                   "在所查日期内未找到相关发文，证据不足。")
    else:
        message = f"{day.isoformat() if day else '最近两日'} · 共找到 {len(posts)} 条可读的公开原创发文。" if posts else "所查日期暂无可读的公开发文存档。可以查看原账号，或试试其他日期。"
    return {"kind": "posts", "verdict": verdict, "message": message, "posts": posts[:12],
            "count": len(posts), "source": ARCHIVE, "profile": PROFILE}


class SearchResults(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.results = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a" and {"result__a", "result-link"} & set(values.get("class", "").split()):
            self.current = [values.get("href", ""), []]

    def handle_data(self, data):
        if self.current:
            self.current[1].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.current:
            href, parts = self.current
            self.results.append(("".join(parts), href))
            self.current = None


def web_entries(query):
    url = "https://lite.duckduckgo.com/lite/?" + urlencode({"q": query})
    parser = SearchResults()
    parser.feed(fetch(url).decode("utf-8"))
    return parser.results


def news_entries(query):
    url = "https://www.bing.com/news/search?" + urlencode({"q": query, "format": "rss"})
    return [(item.findtext("title", ""), item.findtext("link", ""))
            for item in XML.fromstring(fetch(url)).findall("./channel/item")]


def web_feed_entries(query):
    url = "https://www.bing.com/search?" + urlencode({"q": query, "format": "rss"})
    return [(item.findtext("title", ""), item.findtext("link", ""))
            for item in XML.fromstring(fetch(url)).findall("./channel/item")]


def source_url(href):
    parsed = urlsplit(href)
    if parsed.hostname in ("duckduckgo.com", "lite.duckduckgo.com", "www.bing.com"):
        params = parse_qs(parsed.query)
        target = (params.get("uddg") or params.get("url") or [None])[0]
        if target:
            parsed = urlsplit(target)
    if parsed.scheme != "https" or parsed.netloc != parsed.hostname or not parsed.hostname or "." not in parsed.hostname:
        return None
    path = urlquote(parsed.path or "/", safe="/%.+~!$&'()*;,=:@[]-_")
    if len(path) > 375:
        return None
    return urlunsplit(("https", parsed.netloc, path, "", ""))


def web_lookup(query, day):
    claim = re.sub(r"(?:是真的吗|是真是假|是真是假啊|对吗|属实吗|是真的吗啊)[？?。\s]*$", "", query).strip(" ?？。")
    claim = re.sub(r"^(?:帮我)?(?:查一下|核实一下|验证一下)\s*", "", claim).strip()
    if len(claim) < 3:
        raise LookupError("请写出要核验的说法，或提出一个包含主体的新闻问题。")
    question = bool(re.search(r"发生了什么|怎么回事|有哪些|什么消息|发了什么|说了什么|什么时候|为何|为什么|\b(?:what|when|why|who|where|how)\b", claim, re.I))
    if day and not EXPLICIT_DATE.search(claim):
        claim = re.sub(r"前天|昨天|昨晚|今天|今晚|\b(?:yesterday|last night|today|tonight)\b", day.isoformat(), claim, flags=re.I)
    raw_question = claim if question else re.sub(r"\s*\b(?:is this true|fact check)\b\s*", " ", claim, flags=re.I).strip()
    search_text = re.sub(r"发生了什么|怎么回事|有哪些|什么消息|发了什么|说了什么|什么时候|为何|为什么", " ", raw_question).strip()
    if len(search_text) < 3:
        search_text = raw_question
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(provider, search_text) for provider in (web_entries, news_entries, web_feed_entries)]
        batches = []
        unavailable = 0
        for task in tasks:
            try:
                batches.append(task.result())
            except (OSError, ValueError, XML.ParseError):
                unavailable += 1
        if unavailable == len(tasks):
            raise OSError("Both current search feeds failed")
    sources = []
    used = set()
    verified = []
    for batch in batches:
        for title, href in batch:
            try:
                url = source_url(href)
            except ValueError:
                continue
            if not url or url in used or not title.strip():
                continue
            used.add(url)
            host = urlsplit(url).hostname
            verifiable = any(host == domain or host.endswith("." + domain) for domain in VERIFY_DOMAINS)
            sources.append({"title": " ".join(title.split())[:220], "url": url, "publisher": host, "verifiable": verifiable})
            if verifiable:
                verified.append(sources[-1])
    chosen = []
    selected_hosts = set()
    terms = set(re.findall(r"[a-z0-9]{2,}", search_text.lower()))
    phrases = set(re.findall(r"(?=([\u4e00-\u9fff]{2}))", search_text))
    def rank(item):
        description = (item["title"] + " " + item["url"]).lower()
        score = len(terms & set(re.findall(r"[a-z0-9]{2,}", description)))
        score += sum(phrase in description for phrase in phrases)
        return score + min(3, urlsplit(item["url"]).path.count("/"))
    verified.sort(key=rank, reverse=True)
    for source in verified:
        publisher = source["publisher"].removeprefix("www.")
        if publisher not in selected_hosts:
            chosen.append(source)
            selected_hosts.add(publisher)
        if len(chosen) == 2:
            break
    urls = [source["url"] for source in chosen]
    return {
        "kind": "web", "verdict": "pending" if urls else "unknown", "question": question, "claim": raw_question,
        "sources": (chosen + [source for source in sources if source not in chosen])[:8],
        "chain": [raw_question, urls, question] if urls else None,
        "message": "已找到可进一步核验的来源。" if urls else "现有搜索结果不足以给出结论。可以补充人名、地点或日期。",
    }


def lookup(query, offset, now=None):
    query = unicodedata.normalize("NFKC", query.strip())
    if not 3 <= len(query) <= 240 or not -720 <= offset <= 840:
        raise LookupError("请输入 3 到 240 字的查询。")
    zone = timezone(timedelta(minutes=offset))
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(zone).date()
    day = extract_day(query, today)
    if (re.search(r"特朗普|川普|\b(?:donald )?trump\b|realDonaldTrump", query, re.I)
            and re.search(r"发文|发了|发帖|说了|提到|truth social|\b(?:post|posts|posted|said)\b", query, re.I)):
        return post_lookup(query, day, zone, today)
    known_team = any(not alias.isascii() and alias in query for aliases in CHINESE_NAMES.values() for alias in aliases)
    football_terms = re.search(r"比分|赛果|打平|赢了|输了|获胜|击败|战胜|不敌|\b(?:won|beat|scored|lost|score|result)\b", query, re.I)
    has_score = SCORE.search(EXPLICIT_DATE.sub("", query))
    other_competition = re.search(r"欧冠|欧联|足总杯|联赛杯|champions league|europa league|fa cup", query, re.I)
    if not other_competition and (football_terms or has_score) and (known_team or re.search(r"英超|premier league|manchester united", query, re.I)):
        try:
            result = sports_lookup(query, day, zone, now)
        except LookupError:
            pass
        else:
            if result.get("home"):
                return result
    return web_lookup(query, day)
