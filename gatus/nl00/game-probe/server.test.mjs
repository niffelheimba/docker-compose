import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from './server.mjs';

test('protocol success, failure and fixed-target routing', async () => {
  let fail = false;
  const server = createServer(async options => {
    assert.equal(options.type, 'minecraft');
    assert.equal(options.givenPortOnly, false);
    if (fail) throw new Error('offline');
    return {name: 'fixture', players: [], maxplayers: 20};
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    let r = await fetch(base + '/minecraft');
    assert.equal(r.status, 200); assert.equal((await r.json()).healthy, true);
    fail = true; r = await fetch(base + '/minecraft');
    assert.equal(r.status, 503); assert.equal((await r.json()).healthy, false);
    assert.equal((await fetch(base + '/?host=elsewhere')).status, 404);
  } finally { await new Promise(resolve => server.close(resolve)); }
});

test('RDAP expiration and missing expiration fail closed', async () => {
  for (const valid of [true, false]) {
    const server = createServer(undefined, async () => ({events: valid ? [
      {eventAction: 'expiration', eventDate: new Date(Date.now() + 24*3600000).toISOString()}
    ] : []}));
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    try {
      const r = await fetch(`http://127.0.0.1:${server.address().port}/domain`);
      assert.equal(r.status, valid ? 200 : 503);
      if (valid) assert.ok((await r.json()).remaining_hours > 23);
    } finally { await new Promise(resolve => server.close(resolve)); }
  }
});
