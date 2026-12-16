#!/usr/bin/env node
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { readWorkspace } from './lib/reader.js';

/**
 * Usage: node tools/projects-reader/cli.js [--root <dir>] [--now <ISO time>]
 * Prints one JSON document (see README.md). Read-only; exit 0 on success.
 */

const DEFAULT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

function parseArgs(argv) {
  const options = {};
  for (let index = 0; index < argv.length; index += 1) {
    const flag = argv[index];
    if (flag !== '--root' && flag !== '--now') throw new Error(`Unknown option: ${flag}`);
    const value = argv[index + 1];
    if (value === undefined) throw new Error(`Missing value for ${flag}`);
    options[flag.slice(2)] = value;
    index += 1;
  }
  return options;
}

async function main() {
  const options = parseArgs(process.argv.slice(2));
  const now = options.now ? new Date(options.now) : new Date();
  if (Number.isNaN(now.getTime())) throw new Error(`Invalid --now: ${options.now}`);

  const doc = await readWorkspace(options.root ?? DEFAULT_ROOT, { now });
  process.stdout.write(`${JSON.stringify(doc, null, 2)}\n`);
}

main().catch((error) => {
  console.error(`projects-reader failed: ${error.message}`);
  process.exitCode = 1;
});
