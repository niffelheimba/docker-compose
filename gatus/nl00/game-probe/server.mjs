import http from 'node:http';
import { pathToFileURL } from 'node:url';
import { GameDig } from 'gamedig';

// Fixed target only: never accept arbitrary destinations from HTTP callers.
export function createServer(query = options => GameDig.query(options),
  rdap = async () => {
    const r = await fetch('https://pubapi.registry.google/rdap/domain/northlake.dev',
      {signal: AbortSignal.timeout(15000)});
    if (!r.ok) throw new Error('RDAP unavailable');
    return r.json();
  }) {
  let pending;
  let registration;
  return http.createServer(async (req, res) => {
    res.setHeader('Content-Type', 'application/json');
    if (req.method === 'GET' && req.url === '/domain') {
      try {
        if (!registration || Date.now() - registration.checked > 6 * 3600000) {
          const body = await rdap();
          const expires = Date.parse(body.events?.find(e => e.eventAction === 'expiration')?.eventDate);
          if (!Number.isFinite(expires)) throw new Error('Missing expiration');
          registration = {expires, checked: Date.now()};
        }
        res.writeHead(200).end(JSON.stringify({remaining_hours:
          (registration.expires - Date.now()) / 3600000}));
      } catch { res.writeHead(503).end(JSON.stringify({error: 'RDAP unavailable'})); }
      return;
    }
    if (req.method !== 'GET' || req.url !== '/minecraft') {
      res.writeHead(404).end(JSON.stringify({error: 'not found'}));
      return;
    }
    try {
      pending ??= query({type: 'minecraft', host: process.env.GAME_HOST,
        port: Number(process.env.GAME_PORT || 25565), givenPortOnly: false,
        maxRetries: 1, socketTimeout: 2000, attemptTimeout: 10000});
      const state = await pending;
      res.writeHead(200).end(JSON.stringify({healthy: true,
        name: state.name, players: state.players?.length ?? 0, maxplayers: state.maxplayers}));
    } catch {
      // Do not expose query internals or addresses on the public status page.
      res.writeHead(503).end(JSON.stringify({healthy: false}));
    } finally { pending = undefined; }
  });
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  if (!process.env.GAME_HOST) throw new Error('GAME_HOST required');
  createServer().listen(8080, '0.0.0.0');
}
