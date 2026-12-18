import datetime as dt
import email.utils
import hashlib
import html
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

RAW_README_URL = (
    "https://raw.githubusercontent.com/v5tech/weibo-trending-hot-search/master/README.md"
)
OUT_PATH = "dist/feed.xml"
INDEX_PATH = "dist/index.html"
LIMIT = 50
SH_TZ = ZoneInfo("Asia/Shanghai")

ITEM_RE = re.compile(r"^\s*(?:\d+[.)、]|[-*+])\s+\[([^\]]+)\]\(([^)]+)\)\s+([\d,]+)\s*$")
TIME_RE = re.compile(r"最后更新时间\s+([0-9]{4}-[0-9]{2}-[0-9]{2}\s+[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.\d+)?)")


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "read-you-feed-builder/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_snapshot(md_text: str, limit: int = LIMIT):
    m = TIME_RE.search(md_text)
    raw_time = m.group(1) if m else dt.datetime.now(SH_TZ).strftime("%Y-%m-%d %H:%M:%S")
    base = raw_time.split(".", 1)[0]
    snapshot_dt = dt.datetime.strptime(base, "%Y-%m-%d %H:%M:%S").replace(tzinfo=SH_TZ)

    items, seen = [], set()
    for line in md_text.splitlines():
        hit = ITEM_RE.match(line)
        if not hit:
            continue
        title = html.unescape(hit.group(1).strip())
        link = hit.group(2).strip()
        heat = hit.group(3).replace(",", "")
        if not title or title in seen:
            continue
        seen.add(title)
        items.append((title, link, heat))
        if len(items) >= limit:
            break
    return raw_time, snapshot_dt, items


def build_rss(raw_time: str, snapshot_dt: dt.datetime, items):
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "微博热搜榜（每小时快照）"
    ET.SubElement(channel, "link").text = "https://github.com/v5tech/weibo-trending-hot-search"
    ET.SubElement(channel, "description").text = "由 v5tech/weibo-trending-hot-search 的快照生成，每 2 小时同步一次。"
    ET.SubElement(channel, "language").text = "zh-CN"
    ET.SubElement(channel, "lastBuildDate").text = email.utils.format_datetime(
        dt.datetime.now(dt.timezone.utc), usegmt=True
    )

    rows = "".join(
        "<li><a href='{}'>{}</a> <small>({})</small></li>".format(
            html.escape(link, quote=True), html.escape(title), html.escape(heat)
        )
        for title, link, heat in items
    )
    guid = hashlib.sha256(raw_time.encode("utf-8")).hexdigest()[:16]
    display_time = raw_time.split(".", 1)[0][:16]

    item = ET.SubElement(channel, "item")
    ET.SubElement(item, "title").text = f"微博热搜 Top {len(items)} · {display_time}"
    ET.SubElement(item, "link").text = "https://s.weibo.com/top/summary"
    ET.SubElement(item, "guid", isPermaLink="false").text = f"weibo-hot-{guid}"
    ET.SubElement(item, "pubDate").text = email.utils.format_datetime(
        snapshot_dt.astimezone(dt.timezone.utc), usegmt=True
    )
    ET.SubElement(item, "description").text = f"<ol>{rows}</ol>"

    ET.indent(rss, space="  ")
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def main() -> None:
    md_text = fetch_text(RAW_README_URL)
    raw_time, snapshot_dt, items = parse_snapshot(md_text)
    if not items:
        raise RuntimeError("README 中未解析到热搜条目，保留上一版 feed。")

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    xml_bytes = build_rss(raw_time, snapshot_dt, items)
    with open(OUT_PATH, "wb") as f:
        f.write(xml_bytes)
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        f.write("""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>微博热搜 RSS</title>
  <link rel="alternate" type="application/rss+xml" title="微博热搜榜" href="./feed.xml">
</head>
<body>
  <h1>微博热搜 RSS</h1>
  <p><a href="./feed.xml">feed.xml</a> · 在 Read You 的「订阅源或站点链接」里粘贴本页 URL 或 feed.xml 的完整 URL。</p>
</body>
</html>
""")
    print(f"OK: {len(items)} items, snapshot={raw_time}, pubDate={snapshot_dt.astimezone(dt.timezone.utc).isoformat()} -> {OUT_PATH}")


if __name__ == "__main__":
    main()
