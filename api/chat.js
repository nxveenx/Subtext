// Forwards one chat request to an allow-listed AI provider using the key the
// visitor supplies. Keys are used for this request only: nothing is stored or
// logged here. Browsers cannot call most providers directly (CORS), which is
// why this small proxy exists.

const HOSTS = {
  groq: 'https://api.groq.com/openai/v1',
  gemini: 'https://generativelanguage.googleapis.com/v1beta/openai',
  openrouter: 'https://openrouter.ai/api/v1',
  cerebras: 'https://api.cerebras.ai/v1',
};

const MAX_CHARS = 60000;

module.exports = async (req, res) => {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return res.status(405).json({ error: 'Use POST.' });
  }

  const body = req.body && typeof req.body === 'object' ? req.body : {};
  const { provider, apiKey, model, messages } = body;
  const base = Object.prototype.hasOwnProperty.call(HOSTS, provider) ? HOSTS[provider] : null;

  if (!base) return res.status(400).json({ error: 'Unknown provider.' });
  if (typeof apiKey !== 'string' || apiKey.length < 8 || apiKey.length > 400) {
    return res.status(400).json({ error: 'Missing or invalid API key.' });
  }
  if (typeof model !== 'string' || !/^[\w.\-:/]{1,100}$/.test(model)) {
    return res.status(400).json({ error: 'Invalid model name.' });
  }
  if (!Array.isArray(messages) || messages.length < 1 || messages.length > 6) {
    return res.status(400).json({ error: 'Invalid messages.' });
  }
  let size = 0;
  for (const m of messages) {
    if (!m || typeof m.content !== 'string' || !['system', 'user', 'assistant'].includes(m.role)) {
      return res.status(400).json({ error: 'Invalid messages.' });
    }
    size += m.content.length;
  }
  if (size > MAX_CHARS) return res.status(413).json({ error: 'Transcript is too long. Try a shorter excerpt.' });

  try {
    const upstream = await fetch(base + '/chat/completions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + apiKey },
      body: JSON.stringify({ model, messages, temperature: 0.3, max_tokens: 2000 }),
      signal: AbortSignal.timeout(55000),
    });
    const retry = upstream.headers.get('retry-after');
    if (retry) res.setHeader('Retry-After', retry);
    const text = await upstream.text();
    res.status(upstream.status).setHeader('Content-Type', 'application/json');
    try {
      JSON.parse(text);
      return res.send(text);
    } catch (e) {
      return res.send(JSON.stringify({ error: 'Provider sent a non-JSON reply.' }));
    }
  } catch (e) {
    return res.status(502).json({ error: 'Could not reach the provider.' });
  }
};
