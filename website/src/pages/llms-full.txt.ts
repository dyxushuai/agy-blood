import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { APIRoute } from 'astro';
import { getRepoRoot } from '../data/repoFacts';

export const GET: APIRoute = () => {
  const body = readFileSync(resolve(getRepoRoot(), 'llms-full.txt'), 'utf8');
  return new Response(body, {
    headers: { 'Content-Type': 'text/plain; charset=utf-8' },
  });
};
