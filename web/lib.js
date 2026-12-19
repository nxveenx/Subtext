/* Subtext web core: transcript parsing, pace flags, prompts, provider fallback.
   Runs in the browser and in Node (for tests). No dependencies. */
(function (root) {
  const PROVIDERS = [
    { id: 'groq', name: 'Groq', model: 'llama-3.3-70b-versatile', keyUrl: 'https://console.groq.com/keys' },
    { id: 'gemini', name: 'Google Gemini', model: 'gemini-2.0-flash', keyUrl: 'https://aistudio.google.com/apikey' },
    { id: 'openrouter', name: 'OpenRouter', model: 'meta-llama/llama-3.3-70b-instruct:free', keyUrl: 'https://openrouter.ai/keys' },
    { id: 'cerebras', name: 'Cerebras', model: 'llama-3.3-70b', keyUrl: 'https://cloud.cerebras.ai' },
  ];

  const SYSTEM_PROMPT =
    'You are a communication coach. You receive a numbered transcript of a recorded conversation. ' +
    'Some lines carry a note about speaking pace measured against the recording\'s own average. ' +
    'Help the user understand how the OTHER person likely felt and how to respond effectively and honestly.\n\n' +
    'Rules:\n' +
    '- Text and pace are weak evidence. Never state an emotion as fact. Give 2 or 3 plausible readings with ' +
    'confidence values between 0 and 1, and say what else could explain it.\n' +
    '- Base every observation on the transcript. Do not invent quotes, numbers or events.\n' +
    '- Persuasion is welcome: framing, timing, tone, objection handling, adapting to the person\'s style. ' +
    'Do not suggest lying, fabricated urgency or scarcity, or pressuring someone who seems distressed, ' +
    'grieving, impaired or coerced. If the transcript suggests vulnerability, say so and suggest a gentler, honest approach.\n' +
    '- Reply with ONLY a JSON object, no markdown fences.';

  const SCHEMA_HINT =
    'JSON shape:\n' +
    '{\n' +
    '  "summary": "2-3 sentences on how the conversation went",\n' +
    '  "moments": [\n' +
    '    {\n' +
    '      "first_line": 4, "last_line": 5,\n' +
    '      "observation": "what happened, grounded in the transcript",\n' +
    '      "likely_readings": [{"label": "hesitant", "confidence": 0.5}, {"label": "thinking", "confidence": 0.3}],\n' +
    '      "suggested_responses": [{"style": "curious", "text": "..."}, {"style": "direct", "text": "..."}]\n' +
    '    }\n' +
    '  ],\n' +
    '  "next_conversation_plan": ["short bullet", "short bullet"]\n' +
    '}\n' +
    'first_line and last_line are line numbers from the transcript. Pick at most 5 moments, in order, that do not overlap.';

  // "0:31 text", "[1:02] text", "1:02:03 text", or plain text with no time.
  const TIME_RE = /^\[?(\d{1,2}):(\d{2})(?::(\d{2}))?\]?\s*[-\u2013]?\s*(.*)$/;

  function parseTranscript(raw) {
    const lines = [];
    String(raw || '').split(/\r?\n/).forEach((row) => {
      const s = row.trim();
      if (!s) return;
      const m = TIME_RE.exec(s);
      let t = null;
      let text = s;
      if (m && m[4]) {
        t = m[3] !== undefined ? +m[1] * 3600 + +m[2] * 60 + +m[3] : +m[1] * 60 + +m[2];
        text = m[4];
      }
      lines.push({ n: lines.length + 1, t, text, flag: null });
    });
    return lines;
  }

  function clock(sec) {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return m + ':' + String(s).padStart(2, '0');
  }

  // Compare each line's speaking pace with the recording's own average.
  function paceFlags(lines, threshold) {
    const th = threshold || 1.5;
    const rows = [];
    for (let i = 0; i < lines.length - 1; i++) {
      const a = lines[i];
      const b = lines[i + 1];
      if (a.t == null || b.t == null) continue;
      const dur = Math.min(b.t - a.t, 30);
      const words = a.text.split(/\s+/).filter(Boolean).length;
      if (dur <= 0 || words < 3) continue;
      rows.push({ line: a, wpm: (words / dur) * 60 });
    }
    if (rows.length < 4) return lines;
    const mean = rows.reduce((s, r) => s + r.wpm, 0) / rows.length;
    const sd = Math.sqrt(rows.reduce((s, r) => s + (r.wpm - mean) ** 2, 0) / rows.length);
    if (sd === 0) return lines;
    rows.forEach((r) => {
      const z = (r.wpm - mean) / sd;
      if (Math.abs(z) >= th) {
        r.line.flag = (z > 0 ? 'spoken faster than the rest' : 'spoken slower than the rest') +
          ' (z=' + (z > 0 ? '+' : '') + z.toFixed(1) + ')';
      }
    });
    return lines;
  }

  function formatForModel(lines) {
    return lines
      .map((l) => 'L' + l.n + (l.t != null ? ' [' + clock(l.t) + ']' : '') + ' ' + l.text + (l.flag ? '  {' + l.flag + '}' : ''))
      .join('\n');
  }

  function buildMessages(lines, goal) {
    return [
      { role: 'system', content: SYSTEM_PROMPT },
      {
        role: 'user',
        content: 'User\'s goal for this conversation: ' + (goal || 'not stated') + '\n\n' + SCHEMA_HINT +
          '\n\nTranscript:\n' + formatForModel(lines),
      },
    ];
  }

  function parseJson(text) {
    const a = text.indexOf('{');
    const b = text.lastIndexOf('}');
    if (a === -1 || b <= a) throw new Error('The model did not return JSON.');
    try {
      return JSON.parse(text.slice(a, b + 1));
    } catch (e) {
      throw new Error('The model returned invalid JSON.');
    }
  }

  // Keep only well-formed moments inside the transcript, in order, without overlap.
  function cleanMoments(coaching, lineCount) {
    const out = [];
    let last = 0;
    (Array.isArray(coaching.moments) ? coaching.moments : []).forEach((m) => {
      let a = Math.round(Number(m.first_line));
      let b = Math.round(Number(m.last_line != null ? m.last_line : m.first_line));
      if (!Number.isFinite(a) || !Number.isFinite(b)) return;
      a = Math.max(a, last + 1);
      b = Math.min(Math.max(b, a), lineCount);
      if (a > lineCount) return;
      last = b;
      out.push({
        first: a,
        last: b,
        observation: String(m.observation || ''),
        readings: (Array.isArray(m.likely_readings) ? m.likely_readings : []).slice(0, 4).map((r) => ({
          label: String(r.label || ''),
          confidence: Math.max(0, Math.min(1, Number(r.confidence) || 0)),
        })),
        responses: (Array.isArray(m.suggested_responses) ? m.suggested_responses : []).slice(0, 4).map((r) => ({
          style: String(r.style || ''),
          text: String(r.text || ''),
        })),
      });
    });
    return {
      summary: String(coaching.summary || ''),
      moments: out,
      plan: (Array.isArray(coaching.next_conversation_plan) ? coaching.next_conversation_plan : []).map(String).slice(0, 6),
    };
  }

  // Try each provider that has a key, in order. Returns { coaching, provider, notes }.
  async function analyze(opts) {
    const { lines, goal, keys, models, endpoint, fetchFn } = opts;
    const f = fetchFn || root.fetch.bind(root);
    const url = endpoint || '/api/chat';
    const notes = [];
    const messages = buildMessages(lines, goal);
    let retried = false;

    for (const p of PROVIDERS) {
      const apiKey = (keys[p.id] || '').trim();
      if (!apiKey) continue;
      const model = (models && models[p.id]) || p.model;
      let text = null;
      try {
        const res = await f(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ provider: p.id, apiKey, model, messages }),
        });
        if (res.status === 429 || res.status >= 500) { notes.push(p.name + ' is busy or rate limited, trying the next one.'); continue; }
        if (res.status === 401 || res.status === 403) { notes.push(p.name + ' rejected the key.'); continue; }
        if (!res.ok) { notes.push(p.name + ' returned an error (' + res.status + '). Check the model name.'); continue; }
        const data = await res.json();
        text = data && data.choices && data.choices[0] && data.choices[0].message && data.choices[0].message.content;
      } catch (e) {
        notes.push(p.name + ' could not be reached.');
        continue;
      }
      if (!text) { notes.push(p.name + ' sent an empty reply.'); continue; }
      try {
        return { coaching: cleanMoments(parseJson(text), lines.length), provider: p.name, notes };
      } catch (e) {
        notes.push(p.name + ': ' + e.message);
        retried = true;
      }
    }
    const err = new Error(
      Object.values(keys).some((k) => (k || '').trim())
        ? 'Every provider failed. ' + notes.join(' ')
        : 'Add at least one free API key first.'
    );
    err.notes = notes;
    err.retried = retried;
    throw err;
  }

  function toMarkdown(lines, result) {
    const c = result.coaching;
    const out = ['# Subtext report', ''];
    if (c.summary) out.push(c.summary, '');
    out.push('> Signals are weak evidence. Treat readings as hypotheses, not facts.', '');
    c.moments.forEach((m) => {
      const a = lines[m.first - 1];
      out.push('## Lines ' + m.first + (m.last > m.first ? ' to ' + m.last : '') + (a && a.t != null ? ' (' + clock(a.t) + ')' : ''));
      lines.slice(m.first - 1, m.last).forEach((l) => out.push('> ' + l.text));
      out.push('', m.observation, '');
      m.readings.forEach((r) => out.push('- ' + r.label + ' (' + Math.round(r.confidence * 100) + '%)'));
      if (m.responses.length) out.push('', 'Ways to respond:');
      m.responses.forEach((r) => out.push('- **' + r.style + ':** ' + r.text));
      out.push('');
    });
    if (c.plan.length) { out.push('## Next conversation'); c.plan.forEach((p) => out.push('- ' + p)); out.push(''); }
    out.push('_Analysis by ' + result.provider + '_');
    return out.join('\n');
  }

  const api = { PROVIDERS, parseTranscript, paceFlags, formatForModel, buildMessages, parseJson, cleanMoments, analyze, toMarkdown, clock };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Subtext = api;
})(typeof window !== 'undefined' ? window : globalThis);
