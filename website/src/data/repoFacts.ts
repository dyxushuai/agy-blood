import { readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

export interface RepoFacts {
  readonly version: string;
  readonly bloodVersion: string;
  readonly releaseDate: string;
  readonly specCount: number;
  readonly mutantCount: number;
  readonly seededCount: number;
  readonly specWord: string;
  readonly specWordCap: string;
}

const COUNT_WORDS: Readonly<Record<number, string>> = {
  1: 'one',
  2: 'two',
  3: 'three',
  4: 'four',
  5: 'five',
  6: 'six',
  7: 'seven',
  8: 'eight',
  9: 'nine',
  10: 'ten',
};

function requireMatch(text: string, pattern: RegExp, label: string): string {
  const match = pattern.exec(text);
  if (!match?.[1]) {
    throw new Error(`[repoFacts] missing ${label}`);
  }
  return match[1];
}

function countSeededTests(dir: string): number {
  let count = 0;
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = resolve(dir, entry.name);
    if (entry.isDirectory()) {
      count += countSeededTests(full);
    } else if (entry.isFile() && entry.name.endsWith('.blood')) {
      const text = readFileSync(full, 'utf8');
      const matches = text.match(/^test "seeded /gm);
      if (matches) count += matches.length;
    }
  }
  return count;
}

export function getRepoRoot(): string {
  return resolve(process.cwd(), '..');
}

function loadRepoFacts(): RepoFacts {
  const root = getRepoRoot();
  const utilBlood = readFileSync(resolve(root, 'agy/core/util.blood'), 'utf8');
  const toolchainEnv = readFileSync(resolve(root, 'scripts/blood-toolchain.env'), 'utf8');
  const citation = readFileSync(resolve(root, 'CITATION.cff'), 'utf8');

  const version = requireMatch(utilBlood, /pub const VERSION: str = "([^"]+)"/, 'pub const VERSION');
  const bloodVersion = requireMatch(toolchainEnv, /^BLOOD_VERSION=(\S+)$/m, 'BLOOD_VERSION');
  const releaseDate = requireMatch(citation, /^date-released:\s*(\d{4}-\d{2}-\d{2})$/m, 'date-released');

  const specCount = readdirSync(resolve(root, 'formal')).filter((f) => f.endsWith('.tla')).length;
  const mutantCount = readdirSync(resolve(root, 'formal/mutants')).filter((f) => f.endsWith('.tla')).length;
  const seededCount = countSeededTests(resolve(root, 'agy')) + countSeededTests(resolve(root, 'app'));

  const specWord = COUNT_WORDS[specCount] ?? String(specCount);
  const specWordCap = specWord.charAt(0).toUpperCase() + specWord.slice(1);

  return {
    version,
    bloodVersion,
    releaseDate,
    specCount,
    mutantCount,
    seededCount,
    specWord,
    specWordCap,
  };
}

export const REPO_FACTS: RepoFacts = loadRepoFacts();
