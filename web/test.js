// Run with: node web/test.js
const assert = require('assert');
const S = require('./lib.js');

// parsing
const lines = S.parseTranscript('0:00 Hello there friend\n\n[0:10] Second line here\nno time here\n1:02:03 Late line');
assert.strictEqual(lines.length, 4);
assert.strictEqual(lines[0].t, 0);
assert.strictEqual(lines[1].t, 10);
assert.strictEqual(lines[2].t, null);
assert.strictEqual(lines[3].t, 3723);
assert.strictEqual(lines[3].text, 'Late line');

// pace flags: one very slow line among steady ones
const steady = [];
for (let i = 0; i < 8; i++) steady.push(S.clock(i * 10) + ' one two three four five six seven eight nine ten');
steady[4] = S.clock(40) + ' one two three';
const pl = S.paceFlags(S.parseTranscript(steady.join('\n')));
assert.ok(pl[4].flag && /slower/.test(pl[4].flag), 'slow line flagged');
assert.ok(!pl[0].flag, 'normal line not flagged');
assert.strictEqual(S.paceFlags(S.parseTranscript('0:00 a b c d\n0:05 e f g h')).every((l) => !l.flag), true);

// json parsing and cleaning
assert.strictEqual(S.parseJson('ok {"a":1} bye').a, 1);
assert.throws(() => S.parseJson('nothing'));
const cleaned = S.cleanMoments({
  summary: 's',
  moments: [
    { first_line: 2, last_line: 3, observation: 'o', likely_readings: [{ label: 'x', confidence: 5 }], suggested_responses: [{ style: 'a', text: 't' }] },
    { first_line: 3, last_line: 4, observation: 'overlap' },
    { first_line: 99, observation: 'out of range' },
  ],
}, 6);
assert.strictEqual(cleaned.moments.length, 2);
assert.strictEqual(cleaned.moments[0].readings[0].confidence, 1);
assert.strictEqual(cleaned.moments[1].first, 4);

// provider fallback
const good = { choices: [{ message: { content: 'Here {"summary":"ok","moments":[{"first_line":1,"last_line":1,"observation":"x"}]}' } }] };
const mkRes = (status, json) => ({ status, ok: status >= 200 && status < 300, json: async () => json });
(async () => {
  const calls = [];
  const fetchFn = async (url, init) => {
    const b = JSON.parse(init.body);
    calls.push(b.provider);
    if (b.provider === 'groq') return mkRes(429, {});
    if (b.provider === 'gemini') return mkRes(401, {});
    return mkRes(200, good);
  };
  const keys = { groq: 'k1k1k1k1', gemini: 'k2k2k2k2', openrouter: 'k3k3k3k3' };
  const r = await S.analyze({ lines: S.parseTranscript('0:00 hello there my friend'), goal: '', keys, fetchFn });
  assert.deepStrictEqual(calls, ['groq', 'gemini', 'openrouter']);
  assert.strictEqual(r.provider, 'OpenRouter');
  assert.strictEqual(r.notes.length, 2);
  assert.strictEqual(r.coaching.moments[0].observation, 'x');

  await assert.rejects(() => S.analyze({ lines: lines, keys: {}, fetchFn }), /at least one/);
  await assert.rejects(() => S.analyze({ lines: lines, keys: { groq: 'k1k1k1k1' }, fetchFn: async () => mkRes(500, {}) }), /Every provider failed/);

  const md = S.toMarkdown(S.parseTranscript('0:00 hello there my friend'), r);
  assert.ok(md.includes('# Subtext report'));
  console.log('web tests passed');
})().catch((e) => { console.error(e); process.exit(1); });
