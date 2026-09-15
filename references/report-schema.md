# Archive and report semantics

- `latest-report.md`: aggregate inventory for all selected documentation sources and unified diff links.
- `latest-manifest.json`: aggregate status with an entry per selected source.
- `<source>/latest-manifest.json`: status and comparison details for `api` or `harness`.
- `<source>/objects/pages/<sha256>.md`: content-addressed normalized page text. A new object is written only for an added or changed page.
- `<source>/objects/raw/<sha256>.html`: content-addressed raw evidence, likewise written only for an added or changed page.
- `<source>/snapshots/<timestamp>/snapshot.json`: complete URL inventory whose `file`/`raw_file` pointers reuse existing objects for unchanged pages.
- `<source>/snapshots/<timestamp>/diffs/*.diff`: full unified diffs.
- `<source>/state.json`: that source's trusted previous snapshot pointer.

Page rows may include `etag` and `last_modified`; the next run sends them as HTTP validators so a supporting official server can return `304 Not Modified` without retransmitting the page body. Older archive layouts remain readable and are migrated lazily into the object store on their next trusted comparison.

Statuses:

- `baseline`: first complete-enough crawl; stored as the trusted baseline.
- `compared`: safe comparison completed and the new snapshot became the baseline.
- `unsafe`: failures or suspicious coverage loss; evidence is stored, but the trusted baseline is unchanged.

Safety is evaluated separately for API and Harness. A source is unsafe if any requested page fails, no pages are captured, or its page count falls below 95% of its trusted baseline. A page absent during an unsafe source run is not a confirmed deletion. A safe source may advance even when the other source is unsafe.

Newly discovered internal links returning HTTP 404 are stored as `broken_links` warnings because the Harness site may publish navigation before content. Every URL in the previous trusted snapshot is always requested again; if such a prior URL returns 404, it appears under `removed` and is treated as a confirmed deletion. Other HTTP errors, timeouts, and network failures remain unsafe.
