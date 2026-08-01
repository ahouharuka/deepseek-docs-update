# Archive and report semantics

- `latest-report.md`: machine-generated exhaustive inventory and unified diff links.
- `latest-manifest.json`: paths, URLs, counts, failures, status, and baseline promotion decision.
- `snapshots/<timestamp>/pages/*.md`: normalized page text with source URL.
- `snapshots/<timestamp>/raw/*.html`: raw evidence.
- `snapshots/<timestamp>/diffs/*.diff`: full unified diffs.
- `state.json`: trusted previous snapshot pointer.

Statuses:

- `baseline`: first complete-enough crawl; stored as the trusted baseline.
- `compared`: safe comparison completed and the new snapshot became the baseline.
- `unsafe`: failures or suspicious coverage loss; evidence is stored, but the trusted baseline is unchanged.

The crawler flags a run unsafe if any requested page fails, if no pages are captured, or if page count falls below 95% of the trusted baseline. A page absent during an unsafe run is not a confirmed deletion.

