#!/usr/bin/env python3
"""Version and diff official DeepSeek API and Harness documentation."""
from __future__ import annotations
import argparse, datetime as dt, difflib, hashlib, html, json, os, re, time
import urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

UA = "deepseek-docs-update/2.0 (documentation archival)"

@dataclass(frozen=True)
class Source:
    key: str; label: str; base: str; allowed_host: str; allowed_prefix: str
    seeds: tuple[str, ...]; sitemaps: tuple[str, ...] = ()

SOURCES = {
    "api": Source("api", "DeepSeek API", "https://api-docs.deepseek.com/", "api-docs.deepseek.com", "/", ("https://api-docs.deepseek.com/", "https://api-docs.deepseek.com/updates"), ("https://api-docs.deepseek.com/sitemap.xml", "https://api-docs.deepseek.com/sitemap_index.xml")),
    "harness": Source("harness", "DeepSeek Harness 开发者", "https://deepseek-harness.github.io/deepseek-harness/en/", "deepseek-harness.github.io", "/deepseek-harness/en/", ("https://deepseek-harness.github.io/deepseek-harness/en/guide/quickstart",)),
}

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.links, self.parts, self.title = [], [], ""; self.skip = 0; self.in_title = False; self.in_main = 0; self.seen_main = False
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style", "svg", "noscript"}: self.skip += 1
        if tag == "title": self.in_title = True
        if tag in {"main", "article"}: self.in_main += 1; self.seen_main = True
        if tag == "a" and attrs.get("href"): self.links.append(attrs["href"])
        if not self.skip and tag in {"h1", "h2", "h3", "h4", "h5", "p", "li", "pre", "code", "tr", "br", "dt", "dd"}: self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in {"script", "style", "svg", "noscript"} and self.skip: self.skip -= 1
        if tag == "title": self.in_title = False
        if tag in {"main", "article"} and self.in_main: self.in_main -= 1
    def handle_data(self, data):
        if self.in_title: self.title += data
        if not self.skip and (self.in_main or not self.seen_main): self.parts.append(data)
    def text(self):
        lines = [re.sub(r"[ \t]+", " ", x).strip() for x in html.unescape("".join(self.parts)).replace("\r", "").split("\n")]; out = []
        for line in lines:
            if line and (not out or line != out[-1]): out.append(line)
        return "\n\n".join(out).strip() + "\n"

def fetch(url, timeout=30, validators=None):
    headers = {"User-Agent": UA, "Accept-Language": "en,zh-CN;q=0.8"}
    if validators:
        if validators.get("etag"): headers["If-None-Match"] = validators["etag"]
        if validators.get("last_modified"): headers["If-Modified-Since"] = validators["last_modified"]
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(), response.headers.get_content_type(), {
            "etag": response.headers.get("ETag"),
            "last_modified": response.headers.get("Last-Modified"),
        }

def canonical(url):
    parsed = urllib.parse.urlsplit(url); path = re.sub(r"/+", "/", parsed.path or "/")
    return urllib.parse.urlunsplit(("https", parsed.netloc.lower(), path.rstrip("/") or "/", "", ""))

def allowed(url, source):
    parsed = urllib.parse.urlsplit(url); path = parsed.path.rstrip("/") + "/"; prefix = source.allowed_prefix.rstrip("/") + "/"
    return parsed.netloc.lower() == source.allowed_host and path.startswith(prefix)

def sitemap_urls(source):
    found, queue = set(), list(source.sitemaps)
    for sitemap in queue:
        try:
            raw, _, _ = fetch(sitemap); root = ET.fromstring(raw)
            for location in [e.text.strip() for e in root.iter() if e.tag.endswith("loc") and e.text]:
                if location.endswith(".xml") and location not in queue: queue.append(location)
                elif allowed(location, source): found.add(canonical(location))
        except Exception: continue
    return found

def slug(url):
    path = urllib.parse.urlsplit(url).path.strip("/") or "index"; clean = re.sub(r"[^A-Za-z0-9._-]+", "_", path)[:150]
    return f"{clean}-{hashlib.sha1(url.encode()).hexdigest()[:10]}"

def load_pages(snapshot):
    result = {}
    if not snapshot: return result
    snapshot = Path(snapshot); manifest = snapshot / "snapshot.json"
    if not manifest.exists(): return result
    for row in json.loads(manifest.read_text(encoding="utf-8"))["pages"]:
        result[row["url"]] = {**row, "text": (snapshot / row["file"]).read_text(encoding="utf-8")}
    return result

def write_json(path, value): path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def crawl_source(source, root, stamp, delay, max_pages):
    source_root = root / source.key; source_root.mkdir(parents=True, exist_ok=True); state_path = source_root / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}; previous_dir = Path(state["trusted_snapshot"]) if state.get("trusted_snapshot") else None; previous = load_pages(previous_dir)
    snapshot = source_root / "snapshots" / stamp
    (snapshot / "diffs").mkdir(parents=True, exist_ok=True)
    queue = sorted(sitemap_urls(source) | {canonical(url) for url in source.seeds} | set(previous)); seen, pages, failures, broken_links = set(), {}, [], []
    while queue and (not max_pages or len(seen) < max_pages):
        url = canonical(queue.pop(0))
        if source.key == "harness" and urllib.parse.urlsplit(url).path.rstrip("/") == source.allowed_prefix.rstrip("/"): continue
        if url in seen or not allowed(url, source): continue
        seen.add(url)
        try:
            raw, content_type, validators = fetch(url, validators=previous.get(url))
            if "html" not in content_type: continue
            parser = PageParser(); parser.feed(raw.decode("utf-8", errors="replace")); text = parser.text()
            if len(text) < 20: raise ValueError("normalized page is unexpectedly empty")
            body = f"# {parser.title.strip() or url}\n\nSource: {url}\nDocumentation set: {source.label}\n\n{text}"
            pages[url] = {"url": url, "title": parser.title.strip(), "sha256": hashlib.sha256(body.encode()).hexdigest(), "text": body, "raw": raw, **{k:v for k,v in validators.items() if v}}
            for href in parser.links:
                linked = canonical(urllib.parse.urljoin(url, href))
                if allowed(linked, source) and linked not in seen and linked not in queue: queue.append(linked)
            time.sleep(delay)
        except urllib.error.HTTPError as exc:
            if exc.code == 304 and url in previous:
                pages[url] = {**previous[url], "text": previous[url]["text"], "raw": None}
            elif exc.code == 404:
                if url not in previous: broken_links.append({"url": url, "error": "HTTP 404: linked but not published"})
            else: failures.append({"url": url, "error": f"HTTPError: {exc}"})
        except Exception as exc: failures.append({"url": url, "error": f"{type(exc).__name__}: {exc}"})
    old_urls, new_urls = set(previous), set(pages); added, removed = sorted(new_urls-old_urls), sorted(old_urls-new_urls); changed = sorted(url for url in new_urls & old_urls if pages[url]["sha256"] != previous[url]["sha256"]); unchanged = sorted(new_urls & old_urls - set(changed))
    # Compare before writing. New/changed bodies enter a content-addressed object
    # store; unchanged pages reuse their prior object paths and consume no new space.
    objects = source_root / "objects"
    for url in sorted(new_urls):
        page = pages[url]
        if url in previous and page["sha256"] == previous[url]["sha256"] and str(previous[url].get("file", "")).replace("\\", "/").startswith("../../objects/"):
            page["file"] = previous[url]["file"]
            if previous[url].get("raw_file"): page["raw_file"] = previous[url]["raw_file"]
            continue
        page_file = objects / "pages" / f"{page['sha256']}.md"
        raw = page["raw"]
        raw_hash = hashlib.sha256(raw).hexdigest() if raw is not None else None
        raw_file = objects / "raw" / f"{raw_hash}.html" if raw_hash else None
        page_file.parent.mkdir(parents=True, exist_ok=True)
        if not page_file.exists(): page_file.write_text(page["text"], encoding="utf-8")
        if raw_file:
            raw_file.parent.mkdir(parents=True, exist_ok=True)
            if not raw_file.exists(): raw_file.write_bytes(raw)
        page["file"] = str(Path("..") / ".." / "objects" / "pages" / page_file.name)
        if raw_file: page["raw_file"] = str(Path("..") / ".." / "objects" / "raw" / raw_file.name)
    for url in changed:
        diff = difflib.unified_diff(previous[url]["text"].splitlines(True), pages[url]["text"].splitlines(True), fromfile=f"previous:{url}", tofile=f"current:{url}", n=5); (snapshot / "diffs" / f"{slug(url)}.diff").write_text("".join(diff), encoding="utf-8")
    prior_count = len(previous); unsafe = bool(failures) or not pages or bool(prior_count and len(pages) < prior_count * .95); status = "unsafe" if unsafe else ("compared" if previous else "baseline")
    rows = [{k:v for k,v in page.items() if k not in {"text", "raw"}} for page in sorted(pages.values(), key=lambda x:x["url"])]; write_json(snapshot / "snapshot.json", {"created_at": stamp, "source_key": source.key, "source": source.base, "storage": "content-addressed-delta", "pages": rows, "failures": failures, "broken_links": broken_links})
    result = {"source_key": source.key, "label": source.label, "base_url": source.base, "status": status, "snapshot": str(snapshot), "previous_snapshot": str(previous_dir) if previous_dir else None, "counts": {"previous": prior_count, "current": len(pages), "added": len(added), "removed": len(removed), "changed": len(changed), "unchanged": len(unchanged), "failures": len(failures), "broken_links": len(broken_links)}, "added": added, "removed": removed, "changed": changed, "failures": failures, "broken_links": broken_links, "baseline_promoted": not unsafe}
    write_json(source_root / "latest-manifest.json", result)
    if not unsafe: write_json(state_path, {"trusted_snapshot": str(snapshot), "updated_at": stamp})
    return result

def report_for_source(result, stamp):
    counts = result["counts"]; lines = [f"## {result['label']} 文档", "", f"- 状态：`{result['status']}`", f"- 官方入口：{result['base_url']}", f"- 当前快照：`{result['snapshot']}`", f"- 对比快照：`{result['previous_snapshot'] or '无（首次基线）'}`", f"- 页面：{counts['previous']} → {counts['current']}", f"- 新增 {counts['added']}；删除 {counts['removed']}；修改 {counts['changed']}；不变 {counts['unchanged']}；失败 {counts['failures']}", ""]
    if result["status"] == "unsafe": lines += ["> 本来源抓取不安全，未推进其可信基线。缺失页面不得视为确认删除。", ""]
    for heading, items in (("新增页面", result["added"]), ("删除页面", result["removed"]), ("修改页面", result["changed"])): lines += [f"### {heading}", ""] + ([f"- {url}" + (f" — `{result['source_key']}/snapshots/{stamp}/diffs/{slug(url)}.diff`" if heading == "修改页面" else "") for url in items] or ["- 无"]) + [""]
    lines += ["### 抓取失败", ""] + ([f"- {x['url']}: {x['error']}" for x in result["failures"]] or ["- 无"]) + [""]
    return lines + ["### 官方站内断链警告", ""] + ([f"- {x['url']}: {x['error']}" for x in result["broken_links"]] or ["- 无"]) + [""]

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--output", help="Archive directory (default: <CODEX_HOME>/data/deepseek-docs or ~/.codex/data/deepseek-docs)"); parser.add_argument("--source", choices=("all", "api", "harness"), default="all"); parser.add_argument("--delay", type=float, default=0.05); parser.add_argument("--max-pages", type=int, default=0, help="Testing only; per source; zero means unlimited"); args = parser.parse_args()
    codex_root = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
    root = Path(args.output).expanduser().resolve() if args.output else (codex_root / "data" / "deepseek-docs").resolve(); root.mkdir(parents=True, exist_ok=True); stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"); selected = list(SOURCES.values()) if args.source == "all" else [SOURCES[args.source]]; results = [crawl_source(source, root, stamp, args.delay, args.max_pages) for source in selected]
    aggregate = {"created_at": stamp, "status": "unsafe" if any(r["status"] == "unsafe" for r in results) else ("baseline" if any(r["status"] == "baseline" for r in results) else "compared"), "sources": {r["source_key"]: r for r in results}}; write_json(root / "latest-manifest.json", aggregate)
    report = ["# DeepSeek 官方文档更新报告", "", f"- 总体状态：`{aggregate['status']}`", "- 各文档源维护独立可信基线；某一来源失败不会阻止另一来源安全推进。", ""]
    for result in results: report += report_for_source(result, stamp)
    (root / "latest-report.md").write_text("\n".join(report), encoding="utf-8"); print(json.dumps(aggregate, ensure_ascii=False, indent=2))

if __name__ == "__main__": main()
