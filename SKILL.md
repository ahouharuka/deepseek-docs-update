---
name: deepseek-docs-update
description: Synchronize the official DeepSeek API and DeepSeek Harness developer documentation to local versioned archives, compare each source with its last successful snapshot, and produce an exhaustive Chinese change report. Use when asked to update, mirror, audit, diff, monitor, or summarize changes to DeepSeek API docs or Harness developer docs.
---

# DeepSeek API and Harness documentation update

Run the bundled deterministic crawler before interpreting changes:

```powershell
python scripts/update_deepseek_docs.py --source all
```

By default, store the archive globally at `<CODEX_HOME>/data/deepseek-docs`, or `~/.codex/data/deepseek-docs` when `CODEX_HOME` is unset, so every project shares the same trusted history. Pass `--output <directory>` only when the user explicitly requests another destination. Treat `https://api-docs.deepseek.com/` as authoritative for the API and `https://deepseek-harness.github.io/deepseek-harness/en/` as authoritative for Harness developer documentation. The latter is linked from DeepSeek's official Harness page and sourced from the official `deepseek-ai/deepseek-harness` repository. Internet access is required. Default to both sources; use `--source api` or `--source harness` only when the user explicitly narrows scope.

## Workflow

1. Run the updater. It sends HTTP validators from the trusted snapshot when available, compares returned official content in memory, and only persists added or changed page bodies/raw evidence. HTTP `304` pages and content-identical pages reuse content-addressed objects. The first run after upgrading an older archive may migrate its trusted pages into the object store once. Never overwrite or delete older snapshots or objects.
2. Read aggregate `latest-report.md` and `latest-manifest.json`, then each source manifest and the current/previous snapshot files named there.
3. If the run is `baseline`, explain that the local archive was initialized and no historical comparison exists yet.
4. Treat API and Harness safety independently. If a source is `unsafe`, report its failures and coverage gaps first. Do not describe its missing pages as deletions or advance that source's trusted baseline.
   Report newly discovered official-site 404 links separately as broken-link warnings. They do not block a baseline; a previously archived page that later returns 404 is a confirmed removal because every prior URL is rechecked.
5. If the run is `compared`, inspect every changed page and the complete unified diffs under the new snapshot's `diffs/` directory. Do not rely only on the site's changelog.
6. Produce a Chinese answer that errs on the side of inclusion. Separate:
   - breaking/deprecation/authentication or endpoint changes;
   - models, pricing, limits, context/output lengths, availability, and dates;
   - request/response fields, types, defaults, enums, required/nullable status, and error codes;
   - behavioral notes, compatibility, beta status, examples, SDK snippets, and wording changes;
   - Harness architecture, plugin/service/event contracts, configuration, CLI/Web UI, SDKs, runtime modes, permissions, sessions, tools, packages, extension points, contributor requirements, migrations, and breaking changes;
   - added, removed, moved/renamed, and possibly related pages;
   - crawl uncertainty and cosmetic/noise-only changes.
7. For each substantive item, cite the local page path and official URL, quote the old and new values when practical, and label inferences as inferences.
8. State “未发现变化” only when the comparison completed safely and every changed page was examined.

## Completeness rules

- Keep API and Harness findings in separate sections, then call out cross-source implications.
- Treat additions and removals symmetrically; enumerate both.
- Search diffs for numbers, currency, dates, model identifiers, URLs, HTTP methods, JSON keys, `required`, `nullable`, defaults, enums, limits, warnings, beta/deprecated language, and code samples.
- Pair likely renames/moves by similar titles or content, but retain the original add/remove entries.
- Do not silently discard navigation, table, or code-block changes: classify them as cosmetic only after inspection.
- Preserve raw evidence. Never manually edit files inside `snapshots/`.

See [report-schema.md](references/report-schema.md) for the generated archive layout and status semantics.
