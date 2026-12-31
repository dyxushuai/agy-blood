import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const WEBSITE_ROOT = resolve(import.meta.dirname, '..');
const REPO_ROOT = resolve(WEBSITE_ROOT, '..');
const DIST = resolve(WEBSITE_ROOT, 'dist');
const SITE_URL = 'https://dyxushuai.github.io/agy-blood/';
const BASE = '/agy-blood';

const REQUIRED_BOTS = ['OAI-SearchBot', 'Claude-SearchBot', 'PerplexityBot', 'Googlebot'];
const DOC_SLUGS = ['architecture', 'cli-and-mcp', 'comparison', 'operations', 'faq'];
const SLOP_TERMS = [
  'seamless',
  'elevate',
  'reimagined',
  'delve',
  'showcase',
  'landscape',
  'vibrant',
  'boasts',
  'serves as',
  'stands as',
  'not just',
  'crucial',
  'additionally',
  'foster',
  'pivotal',
  'underscore',
  'testament',
  'utilize',
  'leverage',
];
const SLOP_RE = new RegExp(`\\b(${SLOP_TERMS.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})\\b`, 'i');

const errors = [];
const fail = (msg) => errors.push(msg);

function decodeEntities(str) {
  return str
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'");
}

function norm(str) {
  return decodeEntities(str.replace(/<[^>]+>/g, '')).replace(/\s+/g, ' ').trim();
}

function readPngSize(filePath) {
  const buf = readFileSync(filePath);
  if (buf.length < 24 || buf.toString('ascii', 1, 4) !== 'PNG' || buf.toString('ascii', 12, 16) !== 'IHDR') {
    return null;
  }
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
}

function walkFiles(dir) {
  const out = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = resolve(dir, entry.name);
    if (entry.isDirectory()) out.push(...walkFiles(full));
    else if (entry.isFile()) out.push(full);
  }
  return out;
}

function checkPageMeta(relPath, expectedUrl, requiredTypes) {
  const full = resolve(DIST, relPath);
  if (!existsSync(full)) {
    fail(`[missing] dist/${relPath}`);
    return null;
  }
  const html = readFileSync(full, 'utf8');
  const h1Count = (html.match(/<h1\b[^>]*>/gi) ?? []).length;
  if (h1Count !== 1) fail(`[h1] dist/${relPath}: expected 1 <h1>, got ${h1Count}`);

  const titleMatch = /<title>([\s\S]*?)<\/title>/i.exec(html);
  const title = titleMatch ? norm(titleMatch[1]) : '';
  if (title.length < 10 || title.length > 75) {
    fail(`[title] dist/${relPath}: length ${title.length} outside 10..75 (${title})`);
  }

  const descMatch = /<meta\s+name="description"\s+content="([^"]*)"/i.exec(html);
  const desc = descMatch ? decodeEntities(descMatch[1]) : '';
  if (desc.length < 55 || desc.length > 160) {
    fail(`[desc] dist/${relPath}: length ${desc.length} outside 55..160`);
  }

  const canonMatch = /<link\s+rel="canonical"\s+href="([^"]*)"/i.exec(html);
  if (!canonMatch || canonMatch[1] !== expectedUrl) {
    fail(`[canonical] dist/${relPath}: expected ${expectedUrl}, got ${canonMatch?.[1] ?? 'none'}`);
  }
  const ogUrlMatch = /<meta\s+property="og:url"\s+content="([^"]*)"/i.exec(html);
  if (!ogUrlMatch || ogUrlMatch[1] !== expectedUrl) {
    fail(`[og:url] dist/${relPath}: expected ${expectedUrl}, got ${ogUrlMatch?.[1] ?? 'none'}`);
  }
  if (!html.includes(`href="${BASE}/favicon.svg"`)) fail(`[icon] dist/${relPath}: missing favicon.svg`);
  if (!html.includes(`href="${BASE}/llms.txt"`)) fail(`[llms] dist/${relPath}: missing llms.txt alternate`);
  if (!html.includes(`href="${BASE}/llms-full.txt"`)) fail(`[llms] dist/${relPath}: missing llms-full.txt alternate`);
  if (!html.includes('name="theme-color"')) fail(`[theme] dist/${relPath}: missing theme-color`);

  // Check scripts: zero executable inline scripts
  for (const m of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
    const attrs = m[1] ?? '';
    const body = (m[2] ?? '').trim();
    const isJson = /type="application\/(?:ld\+)?json"/i.test(attrs);
    const hasSrc = /\bsrc="/i.test(attrs);
    if (!isJson && (!hasSrc || body.length > 0)) {
      fail(`[csp] dist/${relPath}: executable inline <script> forbidden`);
    }
  }

  // Check JSON-LD types
  const types = new Set();
  const ldFaqPairs = [];
  for (const m of html.matchAll(/<script\s+type="application\/ld\+json">([\s\S]*?)<\/script>/gi)) {
    try {
      const obj = JSON.parse(m[1]);
      const nodes = Array.isArray(obj['@graph']) ? obj['@graph'] : [obj];
      for (const node of nodes) {
        const t = node['@type'];
        if (Array.isArray(t)) t.forEach((x) => types.add(String(x)));
        else if (t) types.add(String(t));
        if (t === 'FAQPage') {
          for (const ent of node.mainEntity ?? []) {
            ldFaqPairs.push([
              String(ent.name ?? '').replace(/\s+/g, ' ').trim(),
              String(ent.acceptedAnswer?.text ?? '').replace(/\s+/g, ' ').trim(),
            ]);
          }
        }
      }
    } catch (err) {
      fail(`[json-ld] dist/${relPath}: invalid JSON-LD (${err.message})`);
    }
  }
  for (const req of requiredTypes) {
    if (!types.has(req)) fail(`[json-ld] dist/${relPath}: missing @type '${req}'`);
  }

  if (html.includes('\u2014') || html.includes('\u2013')) {
    fail(`[dash] dist/${relPath}: contains em or en dash`);
  }

  return { html, ldFaqPairs };
}

// 1. Static files and exact parity
for (const req of ['.nojekyll', 'favicon.svg', 'og-image.png', 'robots.txt', 'sitemap.xml', 'llms.txt', 'llms-full.txt']) {
  if (!existsSync(resolve(DIST, req))) fail(`[missing] dist/${req}`);
}
const ogPath = resolve(DIST, 'og-image.png');
if (existsSync(ogPath)) {
  const dims = readPngSize(ogPath);
  if (!dims || dims[0] !== 1280 || dims[1] !== 640) {
    fail(`[og-image] expected 1280x640, got ${JSON.stringify(dims)}`);
  }
}
if (existsSync(resolve(DIST, 'llms.txt'))) {
  if (readFileSync(resolve(DIST, 'llms.txt'), 'utf8') !== readFileSync(resolve(REPO_ROOT, 'llms.txt'), 'utf8')) {
    fail('[parity] dist/llms.txt != root llms.txt');
  }
}
if (existsSync(resolve(DIST, 'llms-full.txt'))) {
  if (readFileSync(resolve(DIST, 'llms-full.txt'), 'utf8') !== readFileSync(resolve(REPO_ROOT, 'llms-full.txt'), 'utf8')) {
    fail('[parity] dist/llms-full.txt != root llms-full.txt');
  }
}

// 2. robots.txt and sitemap.xml
if (existsSync(resolve(DIST, 'robots.txt'))) {
  const rt = readFileSync(resolve(DIST, 'robots.txt'), 'utf8');
  for (const bot of REQUIRED_BOTS) {
    if (!rt.includes(`User-agent: ${bot}`)) fail(`[robots] missing ${bot}`);
  }
  if (!rt.includes(`Sitemap: ${SITE_URL}sitemap.xml`)) fail('[robots] missing Sitemap directive');
}
if (existsSync(resolve(DIST, 'sitemap.xml'))) {
  const sm = readFileSync(resolve(DIST, 'sitemap.xml'), 'utf8');
  if (!sm.includes(`<loc>${SITE_URL}</loc>`)) fail('[sitemap] missing root URL');
  if (!sm.includes(`<loc>${SITE_URL}docs/</loc>`)) fail('[sitemap] missing /docs/ URL');
  for (const slug of DOC_SLUGS) {
    if (!sm.includes(`<loc>${SITE_URL}docs/${slug}/</loc>`)) fail(`[sitemap] missing /docs/${slug}/`);
  }
  if (sm.includes('404.html')) fail('[sitemap] must exclude 404.html');
}

// 3. Content pages
const home = checkPageMeta('index.html', SITE_URL, ['SoftwareApplication', 'SoftwareSourceCode', 'HowTo', 'FAQPage']);
if (home) {
  if (!home.html.includes('<noscript>')) fail('[a11y] dist/index.html missing <noscript>');
  const faqSection = /<section\s+id="faq"[\s\S]*?<\/section>/i.exec(home.html)?.[0] ?? '';
  const htmlFaqPairs = [];
  for (const m of faqSection.matchAll(/<details[^>]*>[\s\S]*?<summary>([\s\S]*?)<\/summary>[\s\S]*?<div\s+class="faq-body">([\s\S]*?)<\/div>[\s\S]*?<\/details>/gi)) {
    htmlFaqPairs.push([norm(m[1]), norm(m[2])]);
  }
  if (JSON.stringify(htmlFaqPairs) !== JSON.stringify(home.ldFaqPairs)) {
    fail(`[faq] dist/index.html FAQPage JSON-LD (${home.ldFaqPairs.length}) != visible HTML FAQ (${htmlFaqPairs.length})`);
  }
  const faqMdQs = readFileSync(resolve(REPO_ROOT, 'docs/faq.md'), 'utf8')
    .split(/\r?\n/)
    .filter((ln) => ln.startsWith('## '))
    .map((ln) => ln.slice(3).trim());
  const htmlQs = htmlFaqPairs.map(([q]) => q);
  if (JSON.stringify(faqMdQs) !== JSON.stringify(htmlQs)) {
    fail(`[faq] docs/faq.md headings (${faqMdQs.length}) != dist/index.html FAQ questions (${htmlQs.length})`);
  }

  // Landing prose checks (no commit hash, slop, or internal audit leaks)
  const noCode = home.html
    .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, ' ')
    .replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi, ' ')
    .replace(/<pre\b[^>]*>[\s\S]*?<\/pre>/gi, ' ')
    .replace(/<code\b[^>]*>[\s\S]*?<\/code>/gi, ' ')
    .replace(/<[^>]+>/g, ' ');
  const slopHit = SLOP_RE.exec(noCode);
  if (slopHit) fail(`[SLOP-01] dist/index.html contains banned term '${slopHit[0]}'`);
  if (/\bcommit\s+[0-9a-f]{7,}\b/i.test(noCode)) fail('[PLACE-01] dist/index.html contains commit hash');
  if (/\b(nproc=|load avg|EXIT=\d+|wal_autocheckpoint|everystate\s+\d|mutants?)\b/i.test(noCode)) {
    fail('[META-01] dist/index.html contains internal audit phrase');
  }
}

checkPageMeta('docs/index.html', `${SITE_URL}docs/`, ['CollectionPage', 'BreadcrumbList']);
for (const slug of DOC_SLUGS) {
  const req = slug === 'faq' ? ['TechArticle', 'BreadcrumbList', 'FAQPage'] : ['TechArticle', 'BreadcrumbList'];
  checkPageMeta(`docs/${slug}/index.html`, `${SITE_URL}docs/${slug}/`, req);
}

// 4. 404.html
const p404 = resolve(DIST, '404.html');
if (!existsSync(p404)) {
  fail('[missing] dist/404.html');
} else {
  const h404 = readFileSync(p404, 'utf8');
  if (!/name="robots"\s+content="noindex,\s*nofollow"/i.test(h404)) fail('[404] missing noindex, nofollow');
  if (/application\/ld\+json/i.test(h404)) fail('[404] must contain zero JSON-LD blocks');
  if ((h404.match(/<h1\b[^>]*>/gi) ?? []).length !== 1) fail('[404] must have exactly 1 <h1>');
  if (!h404.includes(`href="${BASE}/"`)) fail('[404] must use absolute /agy-blood/ links');
  if (h404.includes('\u2014') || h404.includes('\u2013')) fail('[404] contains em or en dash');
}

// 5. Built CSS transition hygiene
const astroDir = resolve(DIST, '_astro');
if (existsSync(astroDir)) {
  for (const file of walkFiles(astroDir)) {
    if (file.endsWith('.css')) {
      const css = readFileSync(file, 'utf8');
      if (/transition\s*:\s*all\b/i.test(css)) fail(`[css] transition: all found in ${file}`);
    }
  }
}

// 6. Source dash check
for (const file of walkFiles(resolve(WEBSITE_ROOT, 'src'))) {
  if (/\.(astro|ts|css|mjs)$/.test(file)) {
    const txt = readFileSync(file, 'utf8');
    if (txt.includes('\u2014') || txt.includes('\u2013')) fail(`[dash] ${file}: contains em or en dash`);
  }
}

if (errors.length > 0) {
  for (const e of errors) console.error(e);
  console.error(`FAIL: ${errors.length} website verification error(s)`);
  process.exit(1);
}
console.log('OK: all built Astro website SEO, GEO, LLMEO, CSP, and FAQ parity checks passed');
