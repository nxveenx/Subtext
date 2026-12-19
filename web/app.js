(function () {
  const S = window.Subtext;
  const $ = (sel) => document.querySelector(sel);

  const SAMPLE_TEXT = [
    '0:00 Thanks for making time today. I wanted to walk you through the pilot we discussed.',
    '0:10 Sure, sounds good. We have been looking for something like this for a while.',
    '0:20 Great. The team plan is 40 dollars per seat each month, with a free setup.',
    '0:31 Hm. Okay. That is a bit more than we expected.',
    '0:40 Let me check with my manager. I am not sure about the budget.',
    '0:50 We could start with five seats and see how the first month goes, no commitment.',
    '1:00 That could work actually. Can you send me the details by email?',
    '1:10 Of course. I will send it today along with a short case study.',
  ].join('\n');

  const SAMPLE_RESULT = {
    provider: 'sample',
    notes: [],
    coaching: {
      summary: 'The buyer was warm until the price came up, then became guarded and handed the decision to a manager. A low-commitment offer brought the interest back.',
      moments: [
        {
          first: 3, last: 5,
          observation: 'After the price, the reply shrinks to short, hedged phrases, and the decision moves to someone who is not on the call.',
          readings: [
            { label: 'Hesitant about the price', confidence: 0.55 },
            { label: 'Needs sign-off from their manager', confidence: 0.3 },
            { label: 'Politely stalling', confidence: 0.15 },
          ],
          responses: [
            { style: 'Curious', text: 'What were you expecting to pay per seat?' },
            { style: 'Direct', text: 'If budget is the sticking point, I can shape a smaller start. Want to hear one?' },
          ],
        },
        {
          first: 6, last: 7,
          observation: 'The no-commitment offer changes the tone. The buyer asks for details in writing, which usually means they want something to take to the decision-maker.',
          readings: [
            { label: 'Relieved and interested', confidence: 0.5 },
            { label: 'Preparing to pitch it internally', confidence: 0.35 },
            { label: 'Wants to end the call politely', confidence: 0.15 },
          ],
          responses: [
            { style: 'Direct', text: 'I will send it today. Shall we book 15 minutes on Thursday to go through it with your manager?' },
          ],
        },
      ],
      plan: [
        'Ask about budget before naming a price.',
        'Lead with the five-seat start, then show the full plan.',
        'Offer to join a short call with the decision-maker.',
      ],
    },
  };

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    Object.entries(props || {}).forEach(([k, v]) => {
      if (v == null || v === false) return;
      if (k === 'class') el.className = v;
      else if (k === 'text') el.textContent = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    });
    kids.flat().forEach((c) => { if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(c)); });
    return el;
  }

  // ---- keys -------------------------------------------------------------
  const STORE = 'subtext.keys.v1';
  function loadSaved() { try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch (e) { return {}; } }
  function save(data) { try { localStorage.setItem(STORE, JSON.stringify(data)); } catch (e) { /* storage blocked */ } }
  function forget() { try { localStorage.removeItem(STORE); } catch (e) { /* ignore */ } }

  const saved = loadSaved();
  const keyBox = $('#keys');
  S.PROVIDERS.forEach((p) => {
    keyBox.append(
      h('div', { class: 'keyrow' },
        h('div', {}, h('span', { text: p.name }), h('a', { href: p.keyUrl, target: '_blank', rel: 'noopener', text: 'Get a free key' })),
        h('input', { type: 'password', id: 'key-' + p.id, autocomplete: 'off', spellcheck: 'false', 'aria-label': p.name + ' API key', value: (saved.keys && saved.keys[p.id]) || '' }),
        h('details', {},
          h('summary', { text: 'Model name' }),
          h('input', { type: 'text', id: 'model-' + p.id, 'aria-label': p.name + ' model', value: (saved.models && saved.models[p.id]) || p.model })
        )
      )
    );
  });
  if (saved.keys) $('#remember').checked = true;

  function readKeys() {
    const keys = {}; const models = {};
    S.PROVIDERS.forEach((p) => { keys[p.id] = $('#key-' + p.id).value.trim(); models[p.id] = $('#model-' + p.id).value.trim() || p.model; });
    return { keys, models };
  }

  // ---- status -----------------------------------------------------------
  function setStatus(msg, isError) { const el = $('#status'); el.textContent = msg || ''; el.className = isError ? 'error' : ''; }

  // ---- rendering --------------------------------------------------------
  function copyButton(getText, label) {
    const b = h('button', { type: 'button', class: 'small', text: label || 'Copy' });
    b.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(getText()); b.textContent = 'Copied'; } catch (e) { b.textContent = 'Copy failed'; }
      setTimeout(() => { b.textContent = label || 'Copy'; }, 1600);
    });
    return b;
  }

  function render(lines, result, isSample) {
    const c = result.coaching;
    const byLine = {};
    c.moments.forEach((m, mi) => { for (let n = m.first; n <= m.last; n++) byLine[n] = mi; });

    const source = isSample
      ? h('p', { class: 'source' }, h('strong', { text: 'Sample conversation.' }), ' This is a prepared example, not a live reading. Paste your own below.')
      : h('p', { class: 'source' }, h('strong', { text: 'Read by ' + result.provider + '.' }), result.notes.length ? ' ' + result.notes.join(' ') : '');

    const annot = h('div', { class: 'annot' });
    lines.forEach((l, i) => {
      const mi = byLine[l.n];
      const text = mi != null
        ? h('span', { class: 'hl-text', style: '--i:' + (mi * 3 + (l.n - c.moments[mi].first)) , text: l.text })
        : l.text;
      annot.append(
        h('div', { class: 'line', style: 'grid-row:' + l.n },
          h('span', { class: 'time', text: l.t != null ? S.clock(l.t) : '' }),
          h('p', {}, text, l.flag ? h('span', { class: 'pace', text: 'Pace: ' + l.flag }) : null)
        )
      );
      const m = mi != null ? c.moments[mi] : null;
      if (m && l.n === m.last) annot.append(note(m));
    });

    const plan = c.plan.length
      ? h('div', { class: 'plan' }, h('h3', { text: 'For the next conversation' }), h('ul', {}, c.plan.map((p) => h('li', { text: p }))))
      : null;

    const paper = h('div', { class: 'paper' },
      source,
      c.summary ? h('p', { class: 'summary', text: c.summary }) : null,
      annot,
      plan,
      h('div', { class: 'actions', style: 'margin-top:1.25rem' }, copyButton(() => S.toMarkdown(lines, result), 'Copy report'))
    );

    const box = $('#result');
    box.replaceChildren(paper);
    requestAnimationFrame(() => requestAnimationFrame(() => paper.classList.add('drawn')));
  }

  function note(m) {
    return h('article', { class: 'note', style: 'grid-row:' + m.first + ' / span ' + (m.last - m.first + 1) },
      h('p', { text: m.observation }),
      m.readings.length ? h('ul', { class: 'readings', 'aria-label': 'Likely readings' }, m.readings.map((r) => {
        const pct = Math.round(r.confidence * 100);
        return h('li', {}, h('span', { text: r.label }), h('span', { class: 'pct', text: pct + '%' }),
          h('span', { class: 'bar', 'aria-hidden': 'true' }, h('i', { style: 'width:' + pct + '%' })));
      })) : null,
      m.responses.length ? h('ul', { class: 'respond', 'aria-label': 'Ways to respond' }, m.responses.map((r) =>
        h('li', {}, h('span', {}, h('b', { text: r.style + ': ' }), r.text), copyButton(() => r.text, 'Copy'))
      )) : null
    );
  }

  // ---- actions ----------------------------------------------------------
  async function run() {
    const lines = S.paceFlags(S.parseTranscript($('#transcript').value));
    if (lines.length < 3) return setStatus('Paste a conversation with at least three lines.', true);
    if (!$('#consent').checked) return setStatus('Confirm that everyone in the conversation agrees before reading it.', true);
    const { keys, models } = readKeys();
    if (!Object.values(keys).some(Boolean)) return setStatus('Add at least one free API key first. Each provider has a link beside its field.', true);

    if ($('#remember').checked) save({ keys, models }); else forget();

    const btn = $('#run');
    btn.disabled = true;
    setStatus('Reading. Free models can take 10 to 30 seconds.');
    try {
      const result = await S.analyze({ lines, goal: $('#goal').value.trim(), keys, models });
      render(lines, result, false);
      setStatus('Done.');
      $('#result').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
    } catch (e) {
      setStatus(e.message, true);
    } finally {
      btn.disabled = false;
    }
  }

  function loadSample(scroll) {
    $('#transcript').value = SAMPLE_TEXT;
    $('#goal').value = 'Close the pilot';
    render(S.paceFlags(S.parseTranscript(SAMPLE_TEXT)), SAMPLE_RESULT, true);
    setStatus('');
    if (scroll) $('#result').scrollIntoView({ block: 'start' });
  }

  $('#run').addEventListener('click', run);
  $('#sample').addEventListener('click', () => loadSample(true));
  $('#remember').addEventListener('change', (e) => { if (!e.target.checked) forget(); });

  loadSample(false);
  $('#transcript').value = '';
  $('#goal').value = '';
})();
