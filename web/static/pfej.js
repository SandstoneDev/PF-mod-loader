/* Pursuit Force: Extreme Justice editors (web/pfej_api.py). Loaded by app.js applyCapabilities()
   when the open project is a PFEJ image; adds three toolbar buttons that open one modal:
   1. 🔤 Text      — .datpsp string tables (UTF-16), id × language grid; characters the game fonts
                     cannot draw are marked. The string count of a file is locked (ids stay aligned).
   2. 🛣 Surfaces  — Surfaces.INP as a table; saving writes the data PAK copy in the PFEJ byte layout
                     and then every mission STF copy with the same content.
   3. 🎬 Subtitles — movie .sub files: times, style and text; SubRip export / import. */
(function () {
  const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const el = id => document.getElementById(id);
  const BTNS = [['pfejBtnText', '🔤 Text', 'text', 'String tables (.datpsp), every language side by side'],
                ['pfejBtnSurf', '🛣 Surfaces', 'surfaces', 'Surfaces.INP: friction, effects and sounds per surface, written to every copy'],
                ['pfejBtnSub', '🎬 Subtitles', 'sub', 'Movie subtitles and credits (.sub), SubRip export/import']];
  let grid = null, dirty = new Set(), surf = null, sub = null, subMovies = [];

  function note(msg, kind) {
    const t = document.createElement('div'); t.className = 'toast' + (kind ? ' ' + kind : ''); t.textContent = msg;
    document.body.appendChild(t); setTimeout(() => t.remove(), 4500);
  }
  async function getJson(u) {
    const r = await fetch(u); const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || r.status); return j;
  }
  async function postJson(u, b) {
    const r = await fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b || {})});
    const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || r.status); return j;
  }

  function ensureButtons() {
    const anchor = el('edTextAnchor') || el('btnPfmod'); if (!anchor || el(BTNS[0][0])) return;
    BTNS.forEach(([id, label, view, title]) => {
      const b = document.createElement('button'); b.id = id; b.textContent = label; b.title = title;
      b.style.display = 'none'; b.onclick = () => window.pfejOpen(view);
      anchor.parentNode.insertBefore(b, anchor);
    });
  }

  function ensureModal() {
    if (el('pfejModal')) return;
    const m = document.createElement('div'); m.id = 'pfejModal'; m.className = 'modal hidden';
    m.innerHTML = `<style>
#pfejModal table.pg{border-collapse:collapse;font-size:12.5px;width:100%}
#pfejModal table.pg th{position:sticky;top:0;background:var(--panel,#1b1e24);text-align:left;padding:3px 4px;z-index:1}
#pfejModal table.pg td{padding:1px 3px;border-top:1px solid var(--border)}
#pfejModal table.pg input{width:100%;box-sizing:border-box;min-width:70px}
#pfejModal input.miss{outline:2px solid #e57}
#pfejModal input.untr{opacity:.7}
#pfejModal .pfejTabs button.on{background:var(--accent,#3b6);color:#fff}
#pfejModal .ri{color:var(--faint);font-size:11px;width:34px}
</style>
<div class="modal-card" style="max-width:1200px;width:95vw;max-height:92vh;overflow:auto">
  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
    <h3 style="margin:0 12px 0 0">Extreme Justice</h3>
    <div class="pfejTabs" style="display:flex;gap:6px">
      <button data-v="text" onclick="pfejOpen('text')">🔤 Text</button>
      <button data-v="surfaces" onclick="pfejOpen('surfaces')">🛣 Surfaces</button>
      <button data-v="sub" onclick="pfejOpen('sub')">🎬 Subtitles</button></div>
    <div style="flex:1"></div><button onclick="pfejClose()">Close</button></div>
  <div id="pfejBody" style="margin-top:10px"></div>
</div>`;
    document.body.appendChild(m);
  }

  window.pfejOpen = (view) => {
    ensureModal(); el('pfejModal').classList.remove('hidden');
    document.querySelectorAll('#pfejModal .pfejTabs button').forEach(b => b.classList.toggle('on', b.dataset.v === view));
    if (view === 'surfaces') return surfView();
    if (view === 'sub') return subView();
    return textView();
  };
  window.pfejClose = () => { const m = el('pfejModal'); if (m) m.classList.add('hidden'); };

  /* ── text ───────────────────────────────────────────── */
  async function textView() {
    const body = el('pfejBody'); body.innerHTML = '<div class="readout">Loading…</div>';
    let j; try { j = await getJson('/text/groups'); } catch (e) { body.innerHTML = '<div class="readout">Error: ' + esc(e.message) + '</div>'; return; }
    const gs = j.groups || [];
    if (!gs.length) { body.innerHTML = '<div class="readout">No string tables in this project.</div>'; return; }
    const cats = {}; gs.forEach(g => (cats[g.category] = cats[g.category] || []).push(g));
    let opts = '';
    Object.keys(cats).forEach(c => {
      opts += `<optgroup label="${esc(c)}">` + cats[c].map(g =>
        `<option value="${esc(g.key)}">${esc(g.name)} — ${(+g.count) || 0} strings · ${esc(g.langs.join('/'))}</option>`).join('') + '</optgroup>';
    });
    body.innerHTML = `<div class="readout">${gs.length} tables. A string id is the same line in every language; the count per file is fixed.
      Cells with characters the game fonts cannot draw are outlined in red (the fonts have Latin-1 and a few extras, no Cyrillic or CJK).
      USA images use <b>AM</b> for English.</div>
      <div class="kv" style="gap:10px;flex-wrap:wrap;align-items:center">
        <select id="pfejGroup" onchange="pfejLoadGrid(this.value)">${opts}</select>
        <input id="pfejSearch" placeholder="🔍 filter strings…" oninput="pfejFilter()" style="flex:1;min-width:200px">
        <label style="display:flex;align-items:center;gap:4px;color:var(--muted)"><input type="checkbox" id="pfejUntr" onchange="pfejFilter()"> same as English only</label>
        <button class="primary" onclick="pfejSaveText()">Save all changed</button></div>
      <div id="pfejMissing" style="color:#e57;font-size:12px;margin-top:6px"></div>
      <div id="pfejGrid" style="margin-top:8px;max-height:62vh;overflow:auto;border:1px solid var(--border);border-radius:8px"></div>`;
    const sel = el('pfejGroup'); if (sel.value) window.pfejLoadGrid(sel.value);
  }

  function missOf(s) {
    if (!grid || !grid.charset || !s) return '';
    let out = ''; for (const c of s) if (!grid.charset.includes(c) && !'\n\r\t'.includes(c) && !out.includes(c)) out += c;
    return out;
  }

  window.pfejLoadGrid = async (key) => {
    dirty = new Set(); const wrap = el('pfejGrid'); wrap.innerHTML = '<div class="readout">Loading…</div>';
    try { grid = await getJson('/text/grid?key=' + encodeURIComponent(key)); }
    catch (e) { wrap.innerHTML = '<div class="readout">Error: ' + esc(e.message) + '</div>'; return; }
    const langs = grid.langs, ref = Math.max(langs.indexOf('EN'), langs.indexOf('AM'));
    let h = `<table class="pg"><thead><tr><th>#</th>${langs.map(l => `<th>${esc(l)}</th>`).join('')}</tr></thead><tbody>`;
    grid.rows.forEach((row, i) => {
      h += `<tr><td class="ri">${i}</td>`;
      row.forEach((v, c) => {
        if (v === null) { h += '<td><input disabled style="opacity:.3"></td>'; return; }
        const miss = missOf(v), untr = c !== ref && ref >= 0 && v === row[ref] && v !== '';
        h += `<td><input data-r="${i}" data-l="${esc(langs[c])}" class="${miss ? 'miss' : ''}${untr ? ' untr' : ''}"
          ${miss ? `title="Not in the game fonts: ${esc(miss)}"` : ''} value="${esc(v)}" oninput="pfejTouch(this)"></td>`;
      });
      h += '</tr>';
    });
    wrap.innerHTML = h + '</tbody></table>';
    const miss = Object.entries(grid.missing || {}).filter(([, m]) => m.length);
    el('pfejMissing').textContent = miss.length ? '⚠ Already in the files, not in the fonts: ' + miss.map(([l, m]) => l + ' ' + m.join('')).join(' · ') : '';
    window.pfejFilter();
  };

  window.pfejTouch = (inp) => {
    dirty.add(inp.dataset.l); const miss = missOf(inp.value);
    inp.classList.toggle('miss', !!miss); inp.title = miss ? 'Not in the game fonts: ' + miss : '';
  };

  window.pfejFilter = () => {
    const q = ((el('pfejSearch') || {}).value || '').toLowerCase(), untrOnly = (el('pfejUntr') || {}).checked;
    document.querySelectorAll('#pfejGrid tbody tr').forEach(tr => {
      const txt = [...tr.querySelectorAll('input')].map(i => i.value.toLowerCase()).join(' ');
      tr.style.display = ((!q || txt.includes(q)) && (!untrOnly || tr.querySelector('input.untr'))) ? '' : 'none';
    });
  };

  window.pfejSaveText = async () => {
    if (!grid) return; const ls = [...dirty];
    if (!ls.length) { note('No changes'); return; }
    const saved = [], warn = [];
    for (const l of ls) {
      const li = grid.langs.indexOf(l), n = grid.counts[l], strings = [];
      for (let i = 0; i < n; i++) {
        const inp = document.querySelector(`#pfejGrid input[data-r="${i}"][data-l="${l}"]`);
        strings.push(inp ? inp.value : grid.rows[i][li]);
      }
      try { const r = await postJson('/text/save', {key: grid.key, lang: l, strings}); saved.push(l); if (r.missing && r.missing.length) warn.push(l + ': ' + r.missing.join('')); }
      catch (e) { note('Save ' + l + ' failed: ' + e.message, 'err'); }
    }
    if (saved.length) { dirty = new Set(); note('Saved ' + saved.join(', ') + ' ✓' + (warn.length ? ' — not in the fonts: ' + warn.join(' · ') : ''), warn.length ? 'err' : 'ok'); }
  };

  /* ── surfaces ───────────────────────────────────────── */
  async function surfView() {
    const body = el('pfejBody'); body.innerHTML = '<div class="readout">Loading… (the first run indexes all STF, up to a minute)</div>';
    try { surf = await getJson('/surfaces'); } catch (e) { body.innerHTML = '<div class="readout">Error: ' + esc(e.message) + '</div>'; return; }
    const keys = surf.keys;
    let h = `<div class="readout">${esc(surf.rel)} — ${surf.surfaces.length} surfaces, ${surf.copies == null ? '?' : surf.copies} copies
      (data PAK + mission STF), ${surf.edited == null ? '?' : surf.edited} edited. A mission takes the copy from its own STF first,
      so saving writes every copy with the same content. Values are text as in the file (floats end in <code>f</code>).
      An empty cell keeps the key with an empty value; a key a surface does not have is shown as —.</div>
      <div style="max-height:58vh;overflow:auto;border:1px solid var(--border);border-radius:8px;margin-top:8px">
      <table class="pg"><thead><tr>${keys.map(k => `<th>${esc(k)}</th>`).join('')}</tr></thead><tbody>`;
    surf.surfaces.forEach((s, i) => {
      const has = {}; s.pairs.forEach(([k, v], j) => { if (!(k in has)) has[k] = j; });
      h += '<tr>' + keys.map(k => k in has
        ? `<td><input data-s="${i}" data-p="${has[k]}" value="${esc(s.pairs[has[k]][1])}"${k === 'Name' ? ' readonly' : ''}></td>`
        : '<td style="color:var(--faint);text-align:center">—</td>').join('') + '</tr>';
    });
    h += `</tbody></table></div>
      <div class="modal-actions" style="justify-content:flex-start">
        <label style="display:flex;align-items:center;gap:4px"><input type="checkbox" id="pfejSurfSync" checked> write to every copy</label>
        <button class="primary" onclick="pfejSaveSurf()">Save</button></div>
      <div id="pfejSurfRes"></div>`;
    body.innerHTML = h;
  }

  window.pfejSaveSurf = async () => {
    if (!surf) return;
    const rows = surf.surfaces.map(s => ({name: s.name, pairs: s.pairs.map(p => [p[0], p[1]])}));
    document.querySelectorAll('#pfejBody input[data-s]').forEach(inp => { rows[+inp.dataset.s].pairs[+inp.dataset.p][1] = inp.value; });
    const sync = el('pfejSurfSync').checked, res = el('pfejSurfRes');
    let r; try { r = await postJson('/surfaces/save', {surfaces: rows, sync}); } catch (e) { note('Error: ' + e.message, 'err'); return; }
    if (!r.started) { note(r.changed ? 'Saved (data PAK copy only)' : 'No changes', 'ok'); return; }
    for (;;) {
      await new Promise(ok => setTimeout(ok, 400));
      const p = await getJson('/progress');
      res.innerHTML = '<div class="readout">' + esc(p.msg) + ' ' + esc(p.pct) + '%</div>';
      if (p.error) { res.innerHTML = '<div class="readout" style="color:#e57">Error: ' + esc(p.error) + '</div>'; return; }
      if (!p.busy) {
        const out = p.result || [], count = k => out.filter(x => x.result.startsWith(k)).length;
        note(`Surfaces.INP: ${count('written')} written, ${count('already')} already, ${count('skipped')} skipped`, 'ok');
        await surfView();
        const skipped = out.filter(x => x.result.startsWith('skipped'));
        if (skipped.length) el('pfejSurfRes').innerHTML = '<div class="readout">Skipped (other content): ' + skipped.map(x => esc(x.scope)).join(', ') + '</div>';
        return;
      }
    }
  };

  /* ── subtitles ──────────────────────────────────────── */
  async function subView() {
    const body = el('pfejBody'); body.innerHTML = '<div class="readout">Loading…</div>';
    try { subMovies = (await getJson('/sub/list')).movies || []; } catch (e) { body.innerHTML = '<div class="readout">Error: ' + esc(e.message) + '</div>'; return; }
    if (!subMovies.length) { body.innerHTML = '<div class="readout">No .sub files in this project.</div>'; return; }
    body.innerHTML = `<div class="readout">Times are seconds from the movie start. Style: 0 subtitle; credits 2 heading, 1 line, 3 gap.</div>
      <div class="kv" style="gap:10px;flex-wrap:wrap;align-items:center">
        <select id="pfejMovie" onchange="pfejSubLangs()">${subMovies.map((m, i) => `<option value="${i}">${esc(m.movie)}</option>`).join('')}</select>
        <select id="pfejSubLang" onchange="pfejLoadSub()"></select>
        <button class="primary" onclick="pfejSaveSub()">Save</button>
        <button onclick="pfejSrtOut()">Export .srt</button>
        <button onclick="pfejSrtIn()">Import .srt…</button></div>
      <div id="pfejSub" style="margin-top:8px;max-height:62vh;overflow:auto;border:1px solid var(--border);border-radius:8px"></div>`;
    window.pfejSubLangs();
  }

  window.pfejSubLangs = () => {
    const m = subMovies[+el('pfejMovie').value];
    el('pfejSubLang').innerHTML = m.langs.map(l => `<option value="${esc(m.rels[l])}">${esc(l || '—')}</option>`).join('');
    window.pfejLoadSub();
  };

  window.pfejLoadSub = async () => {
    const rel = el('pfejSubLang').value, wrap = el('pfejSub');
    try { sub = await getJson('/sub?rel=' + encodeURIComponent(rel)); } catch (e) { wrap.innerHTML = '<div class="readout">Error: ' + esc(e.message) + '</div>'; return; }
    wrap.innerHTML = '<table class="pg"><thead><tr><th>#</th><th>start</th><th>end</th><th>style</th><th>text</th></tr></thead><tbody>' +
      sub.records.map((r, i) => `<tr><td class="ri">${i}</td>
        <td style="width:90px"><input data-i="${i}" data-f="start" value="${esc(+r.start.toFixed(3))}"></td>
        <td style="width:90px"><input data-i="${i}" data-f="end" value="${esc(+r.end.toFixed(3))}"></td>
        <td style="width:50px"><input data-i="${i}" data-f="style" value="${esc(r.style)}"></td>
        <td><input data-i="${i}" data-f="text" value="${esc(r.text)}"></td></tr>`).join('') + '</tbody></table>';
  };

  window.pfejSaveSub = async () => {
    if (!sub) return;
    const recs = sub.records.map(r => Object.assign({}, r));
    document.querySelectorAll('#pfejSub input[data-i]').forEach(inp => {
      const r = recs[+inp.dataset.i], f = inp.dataset.f, v = inp.value;
      if (f === 'text') r.text = v;
      else if (f === 'style') r.style = parseInt(v, 10) || 0;
      else { const x = parseFloat(v); if (Math.abs(x - r[f]) > 0.0005) r[f] = x; }   // keep the exact f32 when untouched
    });
    try { const r = await postJson('/sub/save', {rel: sub.rel, records: recs}); note(r.changed ? 'Saved ✓' : 'No changes', 'ok'); await window.pfejLoadSub(); }
    catch (e) { note('Error: ' + e.message, 'err'); }
  };

  window.pfejSrtOut = () => { if (sub) window.open('/sub/srt?rel=' + encodeURIComponent(sub.rel), '_blank'); };

  window.pfejSrtIn = () => {
    if (!sub) return;
    const f = document.createElement('input'); f.type = 'file'; f.accept = '.srt,text/plain';
    f.onchange = async () => {
      const text = await f.files[0].text();
      try { const r = await postJson('/sub/srt', {rel: sub.rel, srt: text}); note('Imported ' + r.records + ' records ✓', 'ok'); await window.pfejLoadSub(); }
      catch (e) { note('Error: ' + e.message, 'err'); }
    };
    f.click();
  };

  /* ── capabilities hook (called by app.js applyCapabilities) ── */
  window.pfejUi = {
    apply(caps) {
      ensureButtons();
      const on = !!(caps && caps.open && caps.game === 'pfej');
      BTNS.forEach(([id]) => { const b = el(id); if (b) b.style.display = on ? '' : 'none'; });
      if (!on) window.pfejClose();
    }
  };
  if (window._pfejCaps) window.pfejUi.apply(window._pfejCaps);
})();
