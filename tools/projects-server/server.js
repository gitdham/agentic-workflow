#!/usr/bin/env node
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { readWorkspace, VERSION } from '../projects-reader/lib/reader.js';

/**
 * Read-only data server for PROJECTS.md. Binds 127.0.0.1 only.
 * Usage: node tools/projects-server/server.js [--port <n>] [--root <dir>]
 * Env: PROJECTS_SERVER_PORT, PROJECTS_SERVER_ORIGINS (comma list of exact origins).
 */

export const DEFAULT_PORT = 4620;
const HOST = '127.0.0.1';
const DEFAULT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

export function parseOrigins(text) {
  return new Set(
    String(text ?? '')
      .split(',')
      .map((item) => item.trim())
      .filter((item) => item !== '' && item !== '*'),
  );
}

function sendJson(res, status, body, headers = {}) {
  const payload = `${JSON.stringify(body, null, 2)}\n`;
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'Content-Length': Buffer.byteLength(payload),
    ...headers,
  });
  res.end(payload);
}

/** Build the request handler. Nothing is cached: every request reads the files again. */
export function createServer({ root = DEFAULT_ROOT, port, origins = new Set(), now } = {}) {
  const allowedHosts = new Set([`127.0.0.1:${port}`, `localhost:${port}`]);
  const server = http.createServer(async (req, res) => {
    const cors = {};
    const origin = req.headers.origin;
    if (origin !== undefined && origins.has(origin)) {
      cors['Access-Control-Allow-Origin'] = origin;
      cors.Vary = 'Origin';
    }

    if (!allowedHosts.has(String(req.headers.host ?? '').toLowerCase())) {
      sendJson(res, 421, { error: 'Host not allowed' });
      return;
    }

    let pathname;
    try {
      pathname = new URL(req.url, 'http://x').pathname;
    } catch {
      sendJson(res, 400, { error: 'Bad request' }, cors);
      return;
    }

    if (pathname !== '/api/v1/board' && pathname !== '/api/v1/health') {
      sendJson(res, 404, { error: 'Not found' }, cors);
      return;
    }
    if (req.method !== 'GET') {
      sendJson(res, 405, { error: 'Method not allowed' }, { ...cors, Allow: 'GET' });
      return;
    }

    if (pathname === '/api/v1/health') {
      sendJson(res, 200, { ok: true, version: VERSION }, cors);
      return;
    }
    try {
      const doc = await readWorkspace(root, { now: now ? now() : new Date() });
      sendJson(res, 200, doc, cors);
    } catch (error) {
      sendJson(res, 500, { error: `Could not read the board: ${error.message}` }, cors);
    }
  });
  return server;
}

export function resolvePort(argv, env) {
  const index = argv.indexOf('--port');
  const raw = index >= 0 ? argv[index + 1] : env.PROJECTS_SERVER_PORT;
  if (raw === undefined || raw === '') return DEFAULT_PORT;
  const port = Number(raw);
  if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error(`Invalid port: ${raw}`);
  return port;
}

function resolveRoot(argv) {
  const index = argv.indexOf('--root');
  if (index < 0) return DEFAULT_ROOT;
  if (argv[index + 1] === undefined) throw new Error('Missing value for --root');
  return path.resolve(argv[index + 1]);
}

async function main() {
  const argv = process.argv.slice(2);
  const port = resolvePort(argv, process.env);
  const root = resolveRoot(argv);
  const origins = parseOrigins(process.env.PROJECTS_SERVER_ORIGINS);
  // The Host check needs a fixed port, so port 0 ("any free port") is not allowed.
  if (port === 0) throw new Error('Port 0 is not supported; choose a fixed port.');
  const server = createServer({ root, port, origins });
  server.on('error', (error) => {
    console.error(`projects-server failed: ${error.message}`);
    process.exitCode = 1;
  });
  server.listen(port, HOST, () => {
    console.log(`projects-server listening on http://${HOST}:${port} (reading ${root})`);
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((error) => {
    console.error(`projects-server failed: ${error.message}`);
    process.exitCode = 1;
  });
}
