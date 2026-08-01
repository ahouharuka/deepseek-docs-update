---
name: deepseek-docs-update
description: Synchronize the official DeepSeek API documentation to a local versioned archive, compare it with the last successful snapshot, and produce an exhaustive Chinese change report. Use when asked to update, mirror, audit, diff, monitor, or summarize changes to DeepSeek API docs, including models, pricing, endpoints, parameters, schemas, examples, limits, error codes, guides, FAQs, and changelogs.
---

# DeepSeek documentation update

Run the bundled deterministic crawler before interpreting changes:

```powershell
python scripts/update_deepseek_docs.py --output <local-directory>
```

Use `<current-workspace>/deepseek-api-docs` when the user does not specify a destination. Treat only `https://api-docs.deepseek.com/` as authoritative. Internet access is required.

## Workflow

1. Run the updater. Never overwrite or delete older snapshots.
2. Read `latest-report.md`, `latest-manifest.json`, and the current/previous snapshot files named by the manifest.
3. If the run is `baseline`, explain that the local archive was initialized and no historical comparison exists yet.
4. If the run is `unsafe`, report crawl failures and coverage gaps first. Do not describe missing pages as documentation deletions and do not advance the trusted baseline.
5. If the run is `compared`, inspect every changed page and the complete unified diffs under the new snapshot's `diffs/` directory. Do not rely only on the site's changelog.
6. Produce a Chinese answer that errs on the side of inclusion. Separate:
   - breaking/deprecation/authentication or endpoint changes;
   - models, pricing, limits, context/output lengths, availability, and dates;
   - request/response fields, types, defaults, enums, required/nullable status, and error codes;
   - behavioral notes, compatibility, beta status, examples, SDK snippets, and wording changes;
   - added, removed, moved/renamed, and possibly related pages;
   - crawl uncertainty and cosmetic/noise-only changes.
7. For each substantive item, cite the local page path and official URL, quote the old and new values when practical, and label inferences as inferences.
8. State “未发现变化” only when the comparison completed safely and every changed page was examined.

## Completeness rules

- Treat additions and removals symmetrically; enumerate both.
- Search diffs for numbers, currency, dates, model identifiers, URLs, HTTP methods, JSON keys, `required`, `nullable`, defaults, enums, limits, warnings, beta/deprecated language, and code samples.
- Pair likely renames/moves by similar titles or content, but retain the original add/remove entries.
- Do not silently discard navigation, table, or code-block changes: classify them as cosmetic only after inspection.
- Preserve raw evidence. Never manually edit files inside `snapshots/`.

See [report-schema.md](references/report-schema.md) for the generated archive layout and status semantics.

