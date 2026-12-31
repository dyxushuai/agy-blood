export type DocSlug = 'architecture' | 'cli-and-mcp' | 'comparison' | 'operations' | 'faq';

export interface DocMeta {
  readonly slug: DocSlug;
  readonly title: string;
  readonly shortTitle: string;
  readonly description: string;
  readonly order: number;
  readonly category: 'Reference' | 'Architecture' | 'Operations';
  readonly sourcePath: string;
}

export const DOC_REGISTRY = [
  {
    slug: 'architecture',
    title: 'agy-blood Architecture',
    shortTitle: 'Architecture',
    description:
      'Three-package DAG, BoundServer C10K reactor, hot_chunks search, KV-cache keepalive, and TLA+ invariants.',
    order: 1,
    category: 'Architecture',
    sourcePath: 'docs/architecture.md',
  },
  {
    slug: 'cli-and-mcp',
    title: 'CLI, MCP, and configuration reference',
    shortTitle: 'CLI & MCP',
    description:
      'Every Streamable HTTP MCP endpoint, daemon RPC method, tool schema, CLI subcommand, and env variable.',
    order: 2,
    category: 'Reference',
    sourcePath: 'docs/cli-and-mcp.md',
  },
  {
    slug: 'comparison',
    title: 'How agy-blood compares',
    shortTitle: 'Comparison',
    description:
      'Side-by-side comparison against Node agy-dart and raw Antigravity, full benchmark methodology, and limits.',
    order: 3,
    category: 'Architecture',
    sourcePath: 'docs/comparison.md',
  },
  {
    slug: 'operations',
    title: 'Operations guide',
    shortTitle: 'Operations',
    description:
      'Staged installs, tool-loading modes, safe rollbacks, cache and safety audits, WAL checks, and test suites.',
    order: 4,
    category: 'Operations',
    sourcePath: 'docs/operations.md',
  },
  {
    slug: 'faq',
    title: 'Frequently asked questions',
    shortTitle: 'FAQ',
    description:
      'Direct answers on dependencies, state isolation, overflow indexing, rollback, and intentional omissions.',
    order: 5,
    category: 'Reference',
    sourcePath: 'docs/faq.md',
  },
] as const satisfies readonly DocMeta[];

const DOC_MAP: ReadonlyMap<string, DocMeta> = new Map(DOC_REGISTRY.map((d) => [d.slug, d]));

export function getDocMeta(slug: string): DocMeta {
  const found = DOC_MAP.get(slug);
  if (!found) {
    throw new Error(`[docs] unknown doc slug: ${slug}`);
  }
  return found;
}
