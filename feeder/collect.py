"""Fetch every source in feeds.yaml and choose today's items by fixed rules (no AI)."""
import calendar
import concurrent.futures as cf
import hashlib
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import feedparser

UA = "Mozilla/5.0 (compatible; personal-feed-reader/1.0)"
RETRIES = 3
YT_API = "https://www.googleapis.com/youtube/v3/playlistItems"
ARXIV_LOCK = threading.Lock()  # arXiv allows one request at a time, three seconds apart


def feed_urls(src):
    """Addresses to try, in order."""
    if "youtube" in src:
        # UULF holds a channel's normal videos only; UU also has Shorts and streams.
        playlist = ("UU" if src.get("streams") else "UULF") + src["youtube"][2:]
        urls = ["https://www.youtube.com/feeds/videos.xml?playlist_id=" + playlist]
        if os.environ.get("YOUTUBE_API_KEY"):  # official and steadier than the public feeds
            urls.insert(0, YT_API + "?" + urllib.parse.urlencode({
                "part": "snippet,contentDetails", "maxResults": 15, "playlistId": playlist}))
        return urls
    if "arxiv" in src:
        q = {"search_query": " ".join(src["arxiv"].split()), "sortBy": "submittedDate",
             "sortOrder": "descending", "max_results": 40}
        return ["https://export.arxiv.org/api/query?" + urllib.parse.urlencode(q)]
    return [src["url"]]


def fetch(url, retries=RETRIES, pause=2.0):
    for attempt in range(retries):
        try:
            headers = {"User-Agent": UA, "Accept": "*/*"}
            if url.startswith(YT_API):  # a header keeps the key out of addresses and logs
                headers["X-Goog-Api-Key"] = os.environ["YOUTUBE_API_KEY"]
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            # YouTube feeds return random 404s, so those are retried too.
            if attempt == retries - 1:
                raise
            time.sleep(pause * 2 ** attempt)


def plain(text, limit=1500):
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def api_entries(raw):
    """Turn a YouTube Data API reply into entries shaped like feedparser's."""
    for v in json.loads(raw).get("items", []):
        vid, sn = v["contentDetails"]["videoId"], v["snippet"]
        when = v["contentDetails"].get("videoPublishedAt")
        if when:  # private and deleted videos have no date
            yield {"id": "yt:video:" + vid, "yt_videoid": vid, "title": sn["title"],
                   "link": "https://www.youtube.com/watch?v=" + vid, "summary": sn.get("description", ""),
                   "published_parsed": time.strptime(when[:19], "%Y-%m-%dT%H:%M:%S")}


def parse(raw, src, api=False):
    items = []
    for e in (api_entries(raw) if api else feedparser.parse(raw).entries):
        link = e.get("link", "")
        if not link.startswith(("http://", "https://")):
            continue
        when = e.get("published_parsed") or e.get("updated_parsed")
        body = e.get("summary") or (e.get("content") or [{}])[0].get("value", "")
        video = e.get("yt_videoid")
        items.append({
            "id": hashlib.sha1((e.get("id") or link).encode()).hexdigest()[:12],
            "title": plain(e.get("title", ""), 300) or "(untitled)",
            "url": link,
            "text": plain(body),
            "time": calendar.timegm(when) if when else None,
            "source": src["name"],
            "section": src["section"],
            "lang": src.get("lang", "en"),
            "video": video if video and re.fullmatch(r"[\w-]{11}", video) else None,
        })
    return items


def collect(sources):
    """Return ({source name: items}, [status per source])."""
    def one(src):
        err = None
        for url in feed_urls(src):
            try:
                if "arxiv" in src:
                    with ARXIV_LOCK:
                        raw = fetch(url, retries=4, pause=5)
                        time.sleep(3)
                else:
                    raw = fetch(url)
                items = parse(raw, src, url.startswith(YT_API))
                if items:
                    return items, None
                err = "feed had no entries"
            except Exception as e:  # one broken feed must never stop the others
                err = f"{type(e).__name__}: {e}"
        return [], err

    with cf.ThreadPoolExecutor(8) as pool:
        results = list(pool.map(one, sources))
    found = {s["name"]: r[0] for s, r in zip(sources, results)}
    status = [{"name": s["name"], "found": len(r[0]), "error": r[1]}
              for s, r in zip(sources, results)]
    return found, status


def select(config, found, seen, now):
    """Newest first within each source, one per source in turn, up to the caps."""
    chosen = []
    for section in config["sections"]:
        queues = []
        for src in config["sources"]:
            if src["section"] != section["id"]:
                continue
            oldest = now - src.get("days", section.get("days", 2)) * 86400
            fresh = [i for i in found.get(src["name"], [])
                     if i["id"] not in seen and i["time"] and oldest <= i["time"] <= now + 3600]
            fresh.sort(key=lambda i: i["time"], reverse=True)
            queues.append(fresh[:src.get("cap", config["default_cap"])])
        picked, ids = [], set()
        while any(queues) and len(picked) < section["max"]:
            for q in queues:
                if q and len(picked) < section["max"]:
                    item = q.pop(0)
                    if item["id"] not in ids:
                        ids.add(item["id"])
                        picked.append(item)
        chosen += picked
    return chosen[:config["max_items"]]
