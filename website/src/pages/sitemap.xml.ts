import type { APIRoute } from 'astro';
import { DOC_REGISTRY } from '../data/docs';
import { REPO_FACTS } from '../data/repoFacts';
import { SITE_URL } from '../data/site';

interface SitemapEntry {
  loc: string;
  priority: string;
}

export const GET: APIRoute = () => {
  const lastmod = REPO_FACTS.releaseDate;
  const entries: SitemapEntry[] = [
    { loc: SITE_URL, priority: '1.0' },
    { loc: `${SITE_URL}docs/`, priority: '0.9' },
    ...DOC_REGISTRY.map((d) => ({
      loc: `${SITE_URL}docs/${d.slug}/`,
      priority: '0.8',
    })),
    { loc: `${SITE_URL}llms.txt`, priority: '0.8' },
    { loc: `${SITE_URL}llms-full.txt`, priority: '0.7' },
  ];

  const xml = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...entries.map(
      (e) =>
        `  <url>\n    <loc>${e.loc}</loc>\n    <lastmod>${lastmod}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>${e.priority}</priority>\n  </url>`,
    ),
    '</urlset>',
    '',
  ].join('\n');

  return new Response(xml, {
    headers: { 'Content-Type': 'application/xml; charset=utf-8' },
  });
};
