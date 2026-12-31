import { defineConfig } from 'astro/config';

const DOC_SLUG_MAP = new Map([
  ['architecture.md', '/agy-blood/docs/architecture/'],
  ['cli-and-mcp.md', '/agy-blood/docs/cli-and-mcp/'],
  ['comparison.md', '/agy-blood/docs/comparison/'],
  ['operations.md', '/agy-blood/docs/operations/'],
  ['faq.md', '/agy-blood/docs/faq/'],
]);

const REPO_LINK_MAP = new Map([
  ['../README.md', 'https://github.com/dyxushuai/agy-blood#readme'],
  ['../SECURITY.md', 'https://github.com/dyxushuai/agy-blood/blob/main/SECURITY.md'],
  ['../llms.txt', '/agy-blood/llms.txt'],
  ['../llms-full.txt', '/agy-blood/llms-full.txt'],
]);

function remarkRewriteDocLinks() {
  return (tree) => {
    const visit = (node) => {
      if (!node || typeof node !== 'object') return;
      if (node.type === 'link' && typeof node.url === 'string') {
        const hashIdx = node.url.indexOf('#');
        const pathPart = hashIdx === -1 ? node.url : node.url.slice(0, hashIdx);
        const hashPart = hashIdx === -1 ? '' : node.url.slice(hashIdx);
        const docTarget = DOC_SLUG_MAP.get(pathPart);
        if (docTarget) {
          node.url = `${docTarget}${hashPart}`;
        } else {
          const repoTarget = REPO_LINK_MAP.get(pathPart);
          if (repoTarget) node.url = hashPart ? `${repoTarget.split('#')[0]}${hashPart}` : repoTarget;
        }
      }
      if (Array.isArray(node.children)) {
        for (const child of node.children) visit(child);
      }
    };
    visit(tree);
  };
}

export default defineConfig({
  site: 'https://dyxushuai.github.io',
  base: '/agy-blood',
  output: 'static',
  trailingSlash: 'always',
  build: {
    inlineStylesheets: 'never',
  },
  vite: {
    build: {
      assetsInlineLimit: 0,
    },
  },
  markdown: {
    shikiConfig: {
      theme: 'github-dark-default',
    },
    remarkPlugins: [remarkRewriteDocLinks],
  },
});
