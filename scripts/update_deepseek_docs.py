#!/usr/bin/env python3
"""Version and diff the public DeepSeek API documentation using only stdlib."""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://api-docs.deepseek.com/"
UA = "deepseek-docs-update/1.0 (documentation archival)"


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.parts, self.title = [], [], ""
        self.skip = 0
        self.in_title = False
        self.in_main = 0
        self.seen_main = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style", "svg", "noscript"}:
            self.skip += 1
        if tag == "title": self.in_title = True
        if tag in {"main", "article"}:
            self.in_main += 1; self.seen_main = True
        if tag == "a" and attrs.get("href"): self.links.append(attrs["href"])
        if not self.skip and tag in {"h1", "h2", "h3", "h4", "p", "li", "pre", "code", "tr", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "svg", "noscript"} and self.skip: self.skip -= 1
        if tag == "title": self.in_title = False
        if tag in {"main", "article"} and self.in_main: self.in_main -= 1

    def handle_data(self, data):
        if self.in_title: self.title += data
        if not self.skip and (self.in_main or not self.seen_main): self.parts.append(data)

    def text(self):
        value = html.unescape("".join(self.parts)).replace("\r", "")
        lines = [re.sub(r"[ \t]+", " ", x).strip() for x in value.split("\n")]
        out = []
        for line in lines:
            if line and (not out or line != out[-1]): out.append(line)
        return "\n\n".join(out).strip() + "\n"


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en,zh-CN;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get_content_type()


def canonical(url):
    p = urllib.parse.urlsplit(url)
    path = re.sub(r"/+", "/", p.path or "/")
    return urllib.parse.urlunsplit(("https", "api-docs.deepseek.com", path.rstrip("/") or "/", "", ""))


def sitemap_urls():
    found = set()
    queue = [urllib.parse.urljoin(BASE, x) for x in ("sitemap.xml", "sitemap_index.xml")]
    for sm in queue:
        try:
            raw, _ = fetch(sm)
            root = ET.fromstring(raw)
            locs = [e.text.strip() for e in root.iter() if e.tag.endswith("loc") and e.text]
            for loc in locs:
                if loc.endswith(".xml") and loc not in queue: queue.append(loc)
                elif urllib.parse.urlsplit(loc).netloc == "api-docs.deepseek.com": found.add(canonical(loc))
        except Exception:
            continue
    return found


def slug(url):
    path = urllib.parse.urlsplit(url).path.strip("/") or "index"
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", path)[:150]
    return f"{clean}-{hashlib.sha1(url.encode()).hexdigest()[:10]}"


def load_pages(snapshot):
    result = {}
    if not snapshot: return result
    manifest = Path(snapshot) / "snapshot.json"
    if not manifest.exists(): return result
    for row in json.loads(manifest.read_text(encoding="utf-8"))["pages"]:
        result[row["url"]] = {**row, "text": (Path(snapshot) / row["file"]).read_text(encoding="utf-8")}
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default="deepseek-api-docs")
    ap.add_argument("--delay", type=float, default=0.05)
    ap.add_argument("--max-pages", type=int, default=0, help="Testing only; zero means unlimited")
    args = ap.parse_args()
    out = Path(args.output).resolve(); out.mkdir(parents=True, exist_ok=True)
    state_path = out / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    previous_dir = Path(state["trusted_snapshot"]) if state.get("trusted_snapshot") else None
    previous = load_pages(previous_dir)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snap = out / "snapshots" / stamp
    (snap / "pages").mkdir(parents=True); (snap / "raw").mkdir(); (snap / "diffs").mkdir()

    urls = sitemap_urls() or {BASE, urllib.parse.urljoin(BASE, "api/deepseek-api/"), urllib.parse.urljoin(BASE, "updates")}
    queue, seen, pages, failures = sorted(urls), set(), {}, []
    while queue and (not args.max_pages or len(seen) < args.max_pages):
        url = canonical(queue.pop(0))
        if url in seen: continue
        seen.add(url)
        try:
            raw, ctype = fetch(url)
            if "html" not in ctype: continue
            decoded = raw.decode("utf-8", errors="replace")
            parser = PageParser(); parser.feed(decoded)
            text = parser.text()
            if len(text) < 20: raise ValueError("normalized page is unexpectedly empty")
            name = slug(url)
            (snap / "raw" / f"{name}.html").write_bytes(raw)
            body = f"# {parser.title.strip() or url}\n\nSource: {url}\n\n{text}"
            rel = f"pages/{name}.md"; (snap / rel).write_text(body, encoding="utf-8")
            pages[url] = {"url": url, "title": parser.title.strip(), "file": rel, "sha256": hashlib.sha256(body.encode()).hexdigest(), "text": body}
            for href in parser.links:
                linked = canonical(urllib.parse.urljoin(url, href))
                if urllib.parse.urlsplit(linked).netloc == "api-docs.deepseek.com" and linked not in seen and linked not in queue:
                    queue.append(linked)
            time.sleep(args.delay)
        except Exception as exc:
            failures.append({"url": url, "error": f"{type(exc).__name__}: {exc}"})

    old_urls, new_urls = set(previous), set(pages)
    added, removed = sorted(new_urls-old_urls), sorted(old_urls-new_urls)
    changed = sorted(u for u in new_urls & old_urls if pages[u]["sha256"] != previous[u]["sha256"])
    unchanged = sorted(new_urls & old_urls - set(changed))
    for url in changed:
        name = slug(url)
        diff = difflib.unified_diff(previous[url]["text"].splitlines(True), pages[url]["text"].splitlines(True), fromfile=f"previous:{url}", tofile=f"current:{url}", n=5)
        (snap / "diffs" / f"{name}.diff").write_text("".join(diff), encoding="utf-8")

    prior_count = len(previous)
    unsafe = bool(failures) or not pages or (prior_count and len(pages) < prior_count * .95)
    status = "unsafe" if unsafe else ("compared" if previous else "baseline")
    rows = [{k:v for k,v in p.items() if k != "text"} for p in sorted(pages.values(), key=lambda x:x["url"])]
    write_json(snap / "snapshot.json", {"created_at": stamp, "source": BASE, "pages": rows, "failures": failures})
    manifest = {"status": status, "snapshot": str(snap), "previous_snapshot": str(previous_dir) if previous_dir else None,
                "counts": {"previous": prior_count, "current": len(pages), "added": len(added), "removed": len(removed), "changed": len(changed), "unchanged": len(unchanged), "failures": len(failures)},
                "added": added, "removed": removed, "changed": changed, "failures": failures, "baseline_promoted": not unsafe}
    write_json(out / "latest-manifest.json", manifest)
    report = ["# DeepSeek API 文档更新报告", "", f"- 状态：`{status}`", f"- 当前快照：`{snap}`", f"- 对比快照：`{previous_dir or '无（首次基线）'}`", f"- 页面：{prior_count} → {len(pages)}", f"- 新增 {len(added)}；删除 {len(removed)}；修改 {len(changed)}；不变 {len(unchanged)}；失败 {len(failures)}", ""]
    if unsafe: report += ["> 本次抓取不安全，未推进可信基线。缺失页面不得视为确认删除。", ""]
    for heading, items in (("新增页面", added), ("删除页面", removed), ("修改页面", changed)):
        report += [f"## {heading}", ""] + ([f"- {u}" + (f" — `snapshots/{stamp}/diffs/{slug(u)}.diff`" if heading == "修改页面" else "") for u in items] or ["- 无"]) + [""]
    report += ["## 抓取失败", ""] + ([f"- {x['url']}: {x['error']}" for x in failures] or ["- 无"]) + [""]
    (out / "latest-report.md").write_text("\n".join(report), encoding="utf-8")
    if not unsafe:
        write_json(state_path, {"trusted_snapshot": str(snap), "updated_at": stamp})
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
