# Archive and report semantics

- `latest-report.md`: aggregate inventory for all selected documentation sources and unified diff links.
- `latest-manifest.json`: aggregate status with an entry per selected source.
- `<source>/latest-manifest.json`: status and comparison details for `api` or `harness`.
- `<source>/snapshots/<timestamp>/pages/*.md`: normalized page text with source URL and documentation-set label.
- `<source>/snapshots/<timestamp>/raw/*.html`: raw evidence.
- `<source>/snapshots/<timestamp>/diffs/*.diff`: full unified diffs.
- `<source>/state.json`: that source's trusted previous snapshot pointer.

Statuses:

- `baseline`: first complete-enough crawl; stored as the trusted baseline.
- `compared`: safe comparison completed and the new snapshot became the baseline.
- `unsafe`: failures or suspicious coverage loss; evidence is stored, but the trusted baseline is unchanged.

Safety is evaluated separately for API and Harness. A source is unsafe if any requested page fails, no pages are captured, or its page count falls below 95% of its trusted baseline. A page absent during an unsafe source run is not a confirmed deletion. A safe source may advance even when the other source is unsafe.

Newly discovered internal links returning HTTP 404 are stored as `broken_links` warnings because the Harness site may publish navigation before content. Every URL in the previous trusted snapshot is always requested again; if such a prior URL returns 404, it appears under `removed` and is treated as a confirmed deletion. Other HTTP errors, timeouts, and network failures remain unsafe.
