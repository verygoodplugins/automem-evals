// Pinned client's serialization and rendering, with a pipe in place of HTTP.
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
const load = name => import(pathToFileURL(resolve('src', name)));
const { AutoMemClient } = await load('automem-client.ts');
const { buildRecallMemoryResponse } = await load('recall-memory.ts');
const input = createInterface({ input: process.stdin, crlfDelay: Infinity })[Symbol.asyncIterator]();
const send = packet => process.stdout.write(JSON.stringify(packet) + '\n');
globalThis.fetch = async (url, opts) => {
  const request = new URL(url);
  if (request.pathname !== '/recall' || opts.method !== 'GET') throw new Error('unexpected path');
  send({ path: request.pathname + request.search });
  const reply = JSON.parse((await input.next()).value);
  return Response.json(reply);
};
const client = new AutoMemClient({ endpoint: 'http://127.0.0.1:1', maxRetries: 0 });
send({ ready: true });
while (true) {
  const {done, value} = await input.next();
  if (done) break;
  try {
    send({ packet: await buildRecallMemoryResponse(client, JSON.parse(value)) });
  } catch {
    send({ error: true });
  }
}
