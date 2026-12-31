import { REPO_FACTS } from './repoFacts';

export interface NavItem {
  readonly label: string;
  readonly href: string;
  readonly matchPrefix?: string;
}

export const SITE_URL = 'https://dyxushuai.github.io/agy-blood/' as const;
export const BASE = '/agy-blood' as const;
export const SITE_NAME = 'agy-blood' as const;
export const REPO_URL = 'https://github.com/dyxushuai/agy-blood' as const;
export const AUTHOR = {
  name: 'dyxushuai',
  url: 'https://github.com/dyxushuai',
} as const;

export const LANDING_META = {
  title: 'agy-blood | Native Daemon & SIMD Search for Coding Agents',
  description:
    'Native Blood MCP daemon for coding agents: 16-core SIMD search faster than ripgrep, context compression, shared caches, and TLA+ verified state machines.',
  ogTitle: 'agy-blood: One native daemon. Faster than ripgrep.',
  ogDescription:
    'Single Blood binary for coding agents: Streamable HTTP MCP, 16-core SIMD search, context compression with FTS5/CJK recall, shared caches, and zero Node.js.',
  ogImageAlt:
    'agy-blood benchmarks showing sub-2 ms hooks, SIMD search faster than ripgrep, and context compression',
  twitterTitle: 'agy-blood: One native daemon. Faster than ripgrep.',
  twitterDescription:
    'Native Blood C/S MCP daemon with built-in SIMD search, automatic context compression, and zero runtime dependencies.',
} as const;

export const KEYWORDS = [
  'mcp',
  'mcp-server',
  'streamable-http',
  'sse',
  'simd',
  'blood-lang',
  'coding-agent',
  'context-compression',
  'sqlite-fts5',
  'tla-plus',
] as const;

export const SOFTWARE_DESCRIPTION =
  'Self-contained native Blood C/S MCP daemon (http.BoundServer C10K reactor) and lifecycle-hook runtime for coding agents: dual-era Streamable HTTP MCP with 12 tools (/mcp, /mcp/unified, /mcp/fast, /mcp/context), SEP-2663 tasks, live SSE progress, built-in 16-core SIMD repo search, automatic context compression with SQLite WAL FTS5 and CJK hot_chunks recall, shared LRU caches, opt-in KV-cache TTL keepalive, zero Node.js, seeded property tests, and TLA+ models.';

export const SOFTWARE_FEATURES = [
  'Single native Blood C/S daemon on http.BoundServer serving 12 dual-era Streamable HTTP MCP tools over /mcp, /mcp/unified, /mcp/fast, and /mcp/context with 2025-* sessions, 2026-07-28 stateless POST, SEP-2663 tasks, and live SSE progress',
  'Built-in multi-core SIMD batch_search with parallel cold walk and zero-allocation raw byte scanning',
  'Read Guard, Read Dedup, cli_filter, run_checks overflow indexing, and ctx_execute backed by SQLite WAL FTS5 and hot_chunks CJK RRF',
  'Single-writer serialization, atomic apply_edits rollback, sensitive file guard, read-only git allowlist, and SSRF protection',
  `${REPO_FACTS.specWordCap} TLA+ state-machine specifications and ${REPO_FACTS.seededCount} seeded property test suites`,
] as const;

export const HOWTO_STEPS = [
  {
    name: 'Install prebuilt release with SHA-256 verification',
    text: 'Run curl -fsSL https://raw.githubusercontent.com/dyxushuai/agy-blood/main/scripts/install.sh | sh on Linux x86_64 or macOS arm64.',
  },
  {
    name: 'Enable fast-eager Streamable HTTP MCP',
    text: 'Install with --tool-loading fast-eager to expose batch_search, read_slices, apply_edits, run_checks, ctx_execute, and ctx_search as top-level tools over HTTP.',
  },
  {
    name: 'Run daemon and verify health',
    text: 'Run systemctl --user enable --now agy-blood.service (or agy-blood daemon start) and agy-blood doctor to confirm /health, SQLite WAL state, and manifest integrity.',
  },
] as const;

export const NAV_ITEMS = [
  { label: 'Benchmarks', href: `${BASE}/#benchmarks` },
  { label: 'Architecture', href: `${BASE}/#architecture` },
  { label: 'Docs', href: `${BASE}/docs/`, matchPrefix: `${BASE}/docs/` },
  { label: 'Install', href: `${BASE}/#install` },
  { label: 'FAQ', href: `${BASE}/#faq` },
  { label: 'GitHub', href: REPO_URL },
] satisfies readonly NavItem[];

export const FOOTER_LINKS = [
  { label: 'GitHub', href: REPO_URL },
  { label: 'CLI and MCP reference', href: `${BASE}/docs/cli-and-mcp/` },
  { label: 'Architecture guide', href: `${BASE}/docs/architecture/` },
  { label: 'Benchmark comparison', href: `${BASE}/docs/comparison/` },
  { label: 'Operations guide', href: `${BASE}/docs/operations/` },
  { label: 'Security policy', href: `${REPO_URL}/blob/main/SECURITY.md` },
  { label: 'llms.txt', href: `${BASE}/llms.txt` },
  { label: 'llms-full.txt', href: `${BASE}/llms-full.txt` },
  { label: 'CITATION.cff', href: `${REPO_URL}/blob/main/CITATION.cff` },
  { label: 'codemeta.json', href: `${REPO_URL}/blob/main/codemeta.json` },
] as const;
