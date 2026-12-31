import { REPO_FACTS } from './repoFacts';

export interface BenchRow {
  readonly label: string;
  readonly sub: string;
  readonly a: number;
  readonly aTag: string;
  readonly b: number;
  readonly bTag: string;
  readonly delta: string;
}

export interface BenchDataset {
  readonly tab: string;
  readonly note: string;
  readonly legend: readonly [string, string] | null;
  readonly rows: readonly BenchRow[];
}

export interface SimExample {
  readonly tab: string;
  readonly summary: string;
  readonly ratio: number;
  readonly rawSize: string;
  readonly outSize: string;
  readonly raw: string;
  readonly out: string;
}

export interface InstallClient {
  readonly tab: string;
  readonly note: string;
  readonly code: string;
}

export type PillarIconKey = 'daemon' | 'search' | 'compress' | 'lock' | 'shield';

export interface PillarItem {
  readonly icon: PillarIconKey;
  readonly title: string;
  readonly bodyHtml: string;
}

export interface FaqItem {
  readonly question: string;
  readonly answerHtml: string;
  readonly answerText: string;
}

function stripTags(rawHtml: string): string {
  return rawHtml
    .replace(/<[^>]+>/g, '')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/\s+/g, ' ')
    .trim();
}

export const HERO = {
  h1: 'One native daemon. Faster than ripgrep.',
  copy: 'A single Blood binary for coding agents that accelerates repo search, trims context noise, and coordinates concurrent edits without Node.js.',
  ctaLabel: 'Install agy-blood',
  ctaHref: '#install',
} as const;

export const BENCH_DATA = {
  search: {
    tab: 'Search vs rg & bgrep',
    note: 'Measured on the anomalyco/blood repository (7,461 source entries) with identical 24-file match parity across all tools. Lower is faster.',
    legend: ['agy-blood MCP', 'CLI baseline'],
    rows: [
      { label: 'Exact search (1q)', sub: 'batch_search vs rg / bgrep', a: 16.9, aTag: '16.9 ms', b: 18.4, bTag: '18.4 ms', delta: 'Faster than rg & bgrep' },
      { label: 'Case-insensitive (1q)', sub: 'AVX2 fast_icase vs rg -i', a: 17.1, aTag: '17.1 ms', b: 19.3, bTag: '19.3 ms', delta: 'Zero lowercase copy' },
      { label: '4-query batch', sub: '13.4 ms/q vs 4 serial rg', a: 53.4, aTag: '53.4 ms', b: 73.6, bTag: '73.6 ms', delta: 'Shared walk cache' },
      { label: 'Cold directory walk', sub: '16-core walk vs serial', a: 30.9, aTag: '30.9 ms', b: 174.1, bTag: '174.1 ms', delta: '5.6x faster cold walk' },
    ],
  },
  daemon: {
    tab: 'Daemon & hooks',
    note: 'Single-writer BoundServer daemon sustains 45,705 req/s on /health and 44,145 req/s on POST /rpc daemon.stats. Hook latencies compare cold spawns against Node.',
    legend: ['agy-blood', 'Node baseline'],
    rows: [
      { label: 'SessionStart hook', sub: 'Workspace snapshot', a: 1.2, aTag: '1.20 ms', b: 68.06, bTag: '68.06 ms', delta: '56.6x faster' },
      { label: 'PreToolUse hook', sub: 'Read guard evaluation', a: 1.22, aTag: '1.22 ms', b: 47.46, bTag: '47.46 ms', delta: '38.8x faster' },
      { label: 'Stop hook', sub: 'Clean exit & checkpoint', a: 1.25, aTag: '1.25 ms', b: 32.84, bTag: '32.84 ms', delta: '26.2x faster' },
      { label: 'Daemon RSS', sub: '1 shared daemon vs 8 Node sessions', a: 45.4, aTag: '45.4 MB', b: 318.4, bTag: '318.4 MB', delta: 'Shared across sessions' },
    ],
  },
  savings: {
    tab: 'Context savings',
    note: 'Real context reductions recorded in ~/.agy-blood/context.db across multi-repo coding sessions. Full payloads stay searchable in FTS5.',
    legend: ['Returned', 'Raw payload'],
    rows: [
      { label: 'git diff filter', sub: '483 KB compressed to 52 KB', a: 52, aTag: '52 KB', b: 483, bTag: '483 KB', delta: '89.2% smaller' },
      { label: 'blood lint filter', sub: '12.6 KB compressed to 1.8 KB', a: 1.8, aTag: '1.8 KB', b: 12.6, bTag: '12.6 KB', delta: '85.7% smaller' },
      { label: 'cargo test filter', sub: '177 KB compressed to 42 KB', a: 42, aTag: '42 KB', b: 177, bTag: '177 KB', delta: '76.5% smaller' },
      { label: 'Read Guard blocks', sub: '3.12 MB blind reads stopped', a: 1.4, aTag: 'Outline', b: 3120, bTag: '3.12 MB', delta: 'Zero full recalls' },
    ],
  },
  arch: {
    tab: 'Architecture',
    note: 'Select any node above to inspect its role and single-writer guarantee.',
    legend: null,
    rows: [],
  },
} satisfies Readonly<Record<string, BenchDataset>>;

export const ARCH_INFO: Readonly<Record<string, readonly [string, string]>> = {
  clients: [
    'Agent clients & hooks',
    'Antigravity, Claude Code, Codex CLI, and Pi share one local daemon instead of launching duplicate stdio runtimes.',
  ],
  http: [
    'Streamable HTTP & /rpc',
    'Serves 12 dual-era MCP tools across /mcp, /mcp/unified, /mcp/fast, and /mcp/context (2025-* sessions, 2026-07-28 stateless POST, SEP-2663 tasks, and live SSE progress), plus 5 lifecycle hooks over POST /rpc.',
  ],
  core: [
    'Single-writer core',
    'Owns SQLite WAL, shared LRU caches, hot_chunks, and keepalive in one BoundServer reactor loop with zero SQLITE_BUSY contention.',
  ],
  simd: [
    'slow_worker SIMD pool',
    'Runs parallel batch_search with per-worker reusable byte buffers, raw AVX2 fast_lit/fast_icase prefilters, and 16-core cold walks.',
  ],
  subproc: [
    'Async subprocess pool',
    'Executes run_checks, ctx_execute, and apply_edits verify off the main loop, redacts secrets, and indexes overflow into FTS5.',
  ],
};

export const PILLARS = {
  heading: 'Built for parallel agents on real repos.',
  lead: 'One persistent Blood binary replaces per-session stdio processes, brittle shell wrappers, and unverified tool hooks.',
  items: [
    {
      icon: 'daemon',
      title: 'One shared daemon across every session',
      bodyHtml:
        'Dozens of concurrent agent sessions connect to a single systemd-managed daemon over Streamable HTTP MCP. It stays under 50 MB RSS with automatic session rehydration across restarts.',
    },
    {
      icon: 'search',
      title: 'Multi-core SIMD search built into the binary',
      bodyHtml:
        '<code>batch_search</code> offloads to parallel workers with reusable byte buffers, raw AVX2 <code>fast_lit</code> and <code>fast_icase</code> scanning, and parallel cold directory walks. It matches ripgrep accuracy while beating it over HTTP MCP.',
    },
    {
      icon: 'compress',
      title: 'Automatic context compression with instant recall',
      bodyHtml:
        'Read Guard intercepts oversized blind reads and attaches symbol outlines. <code>cli_filter</code>, <code>run_checks</code>, and <code>ctx_execute</code> compress verbose logs, redact secrets, and spill full text into SQLite FTS5 plus in-memory <code>hot_chunks</code> for targeted <code>ctx_search</code> recall.',
    },
    {
      icon: 'lock',
      title: 'Safe concurrent edits and defense in depth',
      bodyHtml:
        'Single-writer serialization keeps parallel subagents isolated, paired with atomic <code>apply_edits</code> rollback, sensitive file guards, a read-only git allowlist, stripped execution environments, and SSRF filtering.',
    },
    {
      icon: 'shield',
      title: 'Verified with TLA+ models and seeded property tests',
      bodyHtml: `Read guards, compaction anchors, staged atomic installs, and cache coherence are checked against ${REPO_FACTS.specWord} TLA+ specifications and ${REPO_FACTS.seededCount} seeded property suites, with zero unwrap calls and zero unsafe blocks in production code.`,
    },
  ] satisfies readonly PillarItem[],
} as const;

export const SIM_DATA = {
  diff: {
    tab: 'git diff',
    summary: '483 KB -> 52 KB (89.2% smaller)',
    ratio: 0.108,
    rawSize: '483 KB',
    outSize: '52 KB + FTS5 handle',
    raw: [
      'diff --git a/fast_search.blood b/fast_search.blood',
      'index 49f0d2b..e19d740 100644',
      '--- a/fast_search.blood',
      '+++ b/fast_search.blood',
      '@@ -1,480 +1,512 @@',
      '... 11,400 lines of repeated hunk context',
      '... generated lockfile and snapshot churn',
      '... scrolling past model attention window',
    ].join('\n'),
    out: [
      '[filtered git-diff: 483,104B -> 52,079B]',
      'Changed: 6 files (+248 / -42)',
      '  agy/rt/fast_search.blood       +31 -16',
      '  agy/rt/fast_search_par.blood   +176 -26',
      '  agy/rt/daemon_tests.blood      +41 -0',
      '',
      '[indexed as src_8f1c0a92; query via ctx_search]',
    ].join('\n'),
  },
  cargo: {
    tab: 'cargo test',
    summary: '177 KB -> 42 KB (76.5% smaller)',
    ratio: 0.235,
    rawSize: '177 KB',
    outSize: '42 KB + failure anchors',
    raw: [
      '   Compiling serde v1.0.217',
      '   Compiling tokio v1.42.0',
      '   ... 1,920 passing test lines',
      'test net::retry::backoff_jitter ... ok',
      'test wal::checkpoint::idempotent ... ok',
      'test parser::utf8::boundary ... FAILED',
      '   ... 400 lines of trailing stack noise',
    ].join('\n'),
    out: [
      '[run_checks indexed check-1 as src_a057d160 (177KB -> 42KB)]',
      '### check-1 [FAIL exit=1]',
      'error: parser::utf8::boundary failed at line 142',
      '  expected valid boundary offset, got 19',
      '',
      'Query details with ctx_search(sourceId: "src_a057d160")',
    ].join('\n'),
  },
  read: {
    tab: 'read_file 208 KB',
    summary: '208 KB -> 1.4 KB outline (99.3% smaller)',
    ratio: 0.015,
    rawSize: '208 KB',
    outSize: '1.4 KB outline',
    raw: [
      'read_file({ Path: "concord/proxy/proxy_tests.blood" })',
      '',
      '// 4,820 lines dumped straight into prompt history',
      '// Consumes ~52,000 tokens before editing starts',
      '// Pushes prior decisions toward compaction',
    ].join('\n'),
    out: [
      'Read guard: file exceeds 46,080B (207,834B).',
      'Use ranged read_file (<=800 lines) or read_slices:',
      '  L1-L64     proxy test harness',
      '  L412-L498  test relay_reconnect_backoff',
      '  L1120-L1204 test splice_partial_flush',
      '  L2890-L2965 test tls_pin_rotation',
    ].join('\n'),
  },
} satisfies Readonly<Record<string, SimExample>>;

export const INSTALL_DATA = {
  antigravity: {
    tab: 'Antigravity',
    note: 'Installs prebuilt Linux x86_64 or macOS arm64 binary with SHA-256 verification and defaults to fast-eager (6 top-level tools: batch_search, read_slices, apply_edits, run_checks, ctx_execute, ctx_search). Also exposes /mcp and /mcp/unified.',
    code: [
      '# Prebuilt install (no Blood toolchain required)',
      'curl -fsSL https://raw.githubusercontent.com/dyxushuai/agy-blood/main/scripts/install.sh | sh',
      '',
      `# Or build from source with Blood ${REPO_FACTS.bloodVersion}`,
      'blood pkg fetch',
      'blood build --release --lto full agy_cli.main -o target/agy-blood',
      './target/agy-blood install --replace \\',
      '  --target ~/.gemini/config/plugins/agy-blood \\',
      '  --tool-loading fast-eager \\',
      '  --backup-dir ~/.agy-blood/backups/plugin-prev',
    ].join('\n'),
  },
  claude: {
    tab: 'Claude Code',
    note: 'Point ~/.claude.json at the shared local Streamable HTTP daemon so Claude Code shares LRU and hot_chunks caches with other agents.',
    code: [
      '{',
      '  "mcpServers": {',
      '    "agy-blood_fast": {',
      '      "url": "http://127.0.0.1:47891/mcp/fast"',
      '    },',
      '    "agy-blood_context": {',
      '      "url": "http://127.0.0.1:47891/mcp/context"',
      '    }',
      '  }',
      '}',
    ].join('\n'),
  },
  codex: {
    tab: 'Codex CLI',
    note: 'Add Streamable HTTP MCP endpoints in ~/.codex/config.toml to connect Codex CLI to the same daemon.',
    code: [
      '[mcp_servers.agy_blood_fast]',
      'url = "http://127.0.0.1:47891/mcp/fast"',
      '',
      '[mcp_servers.agy_blood_context]',
      'url = "http://127.0.0.1:47891/mcp/context"',
    ].join('\n'),
  },
  pi: {
    tab: 'Pi',
    note: 'Connect Pi in ~/.pi/agent/mcp.json using the shared Streamable HTTP endpoints.',
    code: [
      '{',
      '  "mcpServers": {',
      '    "agy-blood-fast": {',
      '      "url": "http://127.0.0.1:47891/mcp/fast"',
      '    },',
      '    "agy-blood-context": {',
      '      "url": "http://127.0.0.1:47891/mcp/context",',
      '      "timeout": 310',
      '    }',
      '  }',
      '}',
    ].join('\n'),
  },
  systemd: {
    tab: 'systemd',
    note: 'Run agy-blood as a persistent user service with automatic restart and instant health checks.',
    code: [
      'systemctl --user enable --now agy-blood.service',
      'systemctl --user status agy-blood',
      'curl -s http://127.0.0.1:47891/health',
      'agy-blood doctor',
    ].join('\n'),
  },
} satisfies Readonly<Record<string, InstallClient>>;

const RAW_FAQ = [
  {
    question: 'What makes agy-blood different from stdio MCP plugins?',
    answerHtml:
      'One persistent single-writer Blood daemon powered by <code>http.BoundServer</code> serves every concurrent agent session over dual-era Streamable HTTP MCP (<code>/mcp</code>, <code>/mcp/unified</code>, <code>/mcp/fast</code>, and <code>/mcp/context</code>, supporting <code>2025-*</code> sessions with <code>GET</code> SSE and <code>2026-07-28</code> stateless <code>POST</code> with SEP-2663 tasks and live SSE progress). It shares <code>walk_lru</code>, <code>outline_lru</code>, <code>hot_chunks</code>, and SQLite WAL across dozens of sessions with automatic rehydration after restarts.',
  },
  {
    question: 'How can batch_search over HTTP MCP be faster than ripgrep?',
    answerHtml:
      'The daemon offloads <code>batch_search</code> to parallel workers that reuse per-worker byte buffers, scan raw bytes directly with AVX2 <code>fast_lit</code> and <code>fast_icase</code> prefilters, skip UTF-8 conversion on non-matching files, and reuse validated directory walks across queries.',
  },
  {
    question: 'What is fast-eager tool loading?',
    answerHtml:
      '<code>fast-eager</code> exposes the 6 highest-frequency tools (<code>batch_search</code>, <code>read_slices</code>, <code>apply_edits</code>, <code>run_checks</code>, <code>ctx_execute</code>, and <code>ctx_search</code>) directly to the model while keeping the remaining 6 management tools lazy to conserve initial prompt tokens.',
  },
  {
    question: 'How does overflow indexing prevent losing details?',
    answerHtml:
      '<code>cli_filter</code>, <code>run_checks</code>, and <code>ctx_execute</code> redact secrets first, return a compact summary with failure anchors, and spill full text into SQLite FTS5 plus in-memory <code>hot_chunks</code> for CJK search. The agent retrieves exact passages on demand with <code>ctx_search</code>.',
  },
  {
    question: 'Does agy-blood require Node.js or custom C FFI?',
    answerHtml:
      'No. agy-blood ships as a single native Blood binary with zero Node.js dependency and zero custom C FFI. Production code has zero unwrap calls and zero unsafe blocks.',
  },
  {
    question: 'Where does agy-blood store state and configuration?',
    answerHtml:
      'Everything stays self-contained under <code>~/.agy-blood/</code>: database at <code>~/.agy-blood/context.db</code>, config at <code>~/.agy-blood/config.json</code>, and installer backups under <code>~/.agy-blood/backups/</code>. Set <code>AGY_BLOOD_CONFIG_PATH</code> or <code>AGY_BLOOD_DB_PATH</code> to override paths.',
  },
  {
    question: 'How do I roll back safely?',
    answerHtml:
      'Run <code>agy-blood uninstall --target ~/.gemini/config/plugins/agy-blood --restore-backup &lt;backup-dir&gt;</code>. Every install stages and validates all manifests before touching the live directory.',
  },
  {
    question: 'What is intentionally out of scope?',
    answerHtml:
      'agy-blood omits a Sidecar web dashboard GUI, macOS and Windows Dynamic Island popouts, Stall Watchdog, and Memory Bank distillation to keep the daemon minimal, fast, and auditable.',
  },
] as const;

export const FAQ_ITEMS: readonly FaqItem[] = RAW_FAQ.map((item) => ({
  question: item.question,
  answerHtml: item.answerHtml,
  answerText: stripTags(item.answerHtml),
}));

export const CLIENT_SITE_DATA = {
  benchmarks: Object.fromEntries(
    Object.entries(BENCH_DATA).map(([k, v]) => [k, { note: v.note, legend: v.legend, rows: v.rows }]),
  ),
  archInfo: ARCH_INFO,
  sim: Object.fromEntries(
    Object.entries(SIM_DATA).map(([k, v]) => [
      k,
      { summary: v.summary, ratio: v.ratio, rawSize: v.rawSize, outSize: v.outSize, raw: v.raw, out: v.out },
    ]),
  ),
  install: Object.fromEntries(
    Object.entries(INSTALL_DATA).map(([k, v]) => [k, { note: v.note, code: v.code }]),
  ),
} as const;
