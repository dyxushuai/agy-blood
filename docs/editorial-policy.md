# Editorial Policy and Content Gates

This document defines the surface-tiered editorial contract, deterministic CI gates, and reusable author/reviewer prompts for `agy-blood`.

## 1. Surface-tier contract

| Surface | Paths | Reader goal | Required | Excluded (move to Reference) |
| --- | --- | --- | --- | --- |
| **Landing** | `website/src/pages/index.astro` | What does it do for me? | Outcome, one credible number, next action | Commit hashes, `nproc=`/`load avg`, `EXIT=` codes, WAL pragmas, mutant counts |
| **Overview** | `README.md` | Should I adopt it and how? | Runtime surfaces, quickstart, headline benchmarks, links | Commit hashes, multi-condition benchmark paragraphs, LOC inventories |
| **Reference** | `docs/comparison.md`, `docs/architecture.md`, `docs/operations.md` | How do I verify or reproduce? | Full methodology, tradeoffs, flags, rollback procedures | Marketing slogans |
| **Machine** | `llms.txt`, `llms-full.txt`, `/llms*.txt` | What are the canonical facts? | Generated via `scripts/build_llms_txt.py --write` and `website/` | Hand-edited duplicate prose |

## 2. Deterministic CI gates

`scripts/verify_content.py` runs inside `python3 scripts/build_llms_txt.py --check` and is regression-tested by `scripts/test_verify_content.py`.

| Rule ID | Scope | Blocks when |
| --- | --- | --- |
| `CMD-01` | `README.md` | An `install.sh` command fails `--dry-run` or contradicts its follow-up `.../agy-blood` binary path |
| `PLACE-01` | `site/index.html`, `site/site.js`, `llms.txt`, `README.md` | A commit hash (`commit <hex>`) appears outside `## Methodology` or URLs |
| `PLACE-02` | `site/index.html`, `site/site.js` (1+), `llms.txt`, `README.md` (3+) | Prose mixes benchmark-condition categories (CPU, governor, sampling, warmup, threads, build flags outside `<code>`) |
| `META-01` | `site/index.html`, `site/site.js` | Landing page or `site.js` contains `nproc=`, `load avg`, `EXIT=`, `wal_autocheckpoint`, `everystate`, `wave`, `clamped`, `mutants`, or `non-test` |
| `SLOP-01` | `site/index.html`, `site/site.js`, `llms.txt`, `README.md` | Prose outside code spans/blocks contains banned AI-slop filler terms |
| `INV-01` | `README.md` | A single line mixes 2+ repository inventory counts outside `## Methodology` |

`website/scripts/verify-site.mjs` (`bun run verify` inside `website/`) verifies the built Astro output (`website/dist/`): exact `1` `<h1>`, `<title>`/`description` bounds, `favicon.svg`, `.nojekyll`, `1280x640` `og-image.png`, zero executable inline `<script>`, zero `transition: all`, `<noscript>` fallback, `404.html` (`noindex, nofollow`, zero JSON-LD, excluded from `sitemap.xml`), `SLOP-01`/`PLACE-01`/`META-01` checks on landing output, and 1:1 FAQ parity across `docs/faq.md`, landing HTML FAQ, and `FAQPage` JSON-LD.

Exempt a legitimate sentence with a reasoned comment on the line immediately above it:

```markdown
<!-- content-allow PLACE-02: governor is the subject of this note -->
```

## 3. Reusable prompts

### Authoring prompt

```text
Before drafting, state: SURFACE (landing|overview|reference|machine), READER,
and THESIS (one sentence).

- Lead with consequence, then mechanism, then evidence.
- Every number must support the sentence it sits in; otherwise link to it.
- Summarize test setup in one sentence and link to docs/comparison.md.
- Keep commit hashes, nproc/load avg, EXIT codes, LOC/file inventories, and
  mutant counts out of landing pages and overview prose.
- Verify commands against install.sh --dry-run and current CLI behavior.
```

### Editorial review prompt

```text
Review changed copy as a skeptical senior engineer.

BLOCK if:
1. A command, path, version, or number contradicts the source of truth.
2. A comparison mixes incompatible units, versions, or counting methods.
3. A claim exceeds its evidence ("prove", "all", "zero").

Deletion test: "If I delete this, does the reader lose understanding or only
reassurance?" Only reassurance -> move to docs/comparison.md or docs/architecture.md.

Output: file:line | BLOCK/FIX/MOVE/CUT/KEEP | reason | replacement
```
