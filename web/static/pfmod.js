/* 📦 Mod package panel (web/pfmod_api.py).
   1. Lists the game files you edited in this project, with their copies: the game loads a file from
      the mission STF first and from ALL.PAK only when the mission has no own copy, so an edit of the
      ALL.PAK copy alone does not reach those missions.
   2. "Write to copies" puts the edited bytes into the other copies of the same original variant
      (mission STF are re-packed; mounted STF get the file in their folder).
   3. "Export package" writes a PFMOD 1 data package (mod.ini + files) for the PF runtime: one
      override by logical path works in every mission, no ISO rebuild. */
(function () {
  const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const el = id => document.getElementById(id);
  let files = [];

  function note(msg, kind) {
    const t = document.createElement('div'); t.className = 'toast' + (kind ? ' ' + kind : ''); t.textContent = msg;
    document.body.appendChild(t); setTimeout(() => t.remove(), 4000);
  }
  async function getJson(u) {
    const r = await fetch(u); const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || r.status); return j;
  }
  async function postJson(u, b) {
    const r = await fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b || {})});
    const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || r.status); return j;
  }

  function ensureModal() {
    if (el('pfmodModal')) return;
    const m = document.createElement('div'); m.id = 'pfmodModal'; m.className = 'modal hidden';
    m.innerHTML = `<style>#pfmodModal .field input{width:100%;box-sizing:border-box}</style>
<div class="modal-card" style="max-width:920px;width:92vw;max-height:88vh;overflow:auto">
  <h3>📦 Mod package</h3>
  <div style="color:var(--muted);font-size:12.5px;line-height:1.5">
    A mission loads data files from <b>its own STF first</b>, then from ALL.PAK. Weapons.inp, Surfaces.inp,
    CameraEditor.inp and AttackPattern.inp have 79 copies; Pursuit.psppve has 19. An edit of one copy does not
    reach missions that carry their own. Either <b>write the edit to the copies</b> (for an ISO build) or
    <b>export a PFMOD 1 package</b>: one override by path works in every mission, no ISO rebuild
    (PF runtime with the data provider, canonical 61+).
  </div>
  <h4 style="margin:14px 0 6px">Edited files</h4>
  <div id="pfmodFiles" class="readout" style="white-space:normal">Loading… (the first run indexes all STF, up to a minute)</div>
  <div id="pfmodCopies"></div>
  <h4 style="margin:14px 0 6px">Export as PFMOD 1 package</h4>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:0 14px">
    <div class="field"><label>id (folder name: a-z 0-9 - _)</label><input id="pfmodId" placeholder="my-mod"></div>
    <div class="field"><label>Name</label><input id="pfmodName" placeholder="My mod"></div>
    <div class="field"><label>Author</label><input id="pfmodAuthor" placeholder="me"></div>
    <div class="field"><label>Version · priority (0..999, higher wins a shared path)</label>
      <div class="row2"><input id="pfmodVer" value="1.0.0"><input id="pfmodPrio" value="10" style="max-width:90px"></div></div>
  </div>
  <div class="field"><label>Description (printable ASCII)</label><input id="pfmodDesc" placeholder="What the mod changes"></div>
  <div class="field"><label>Output folder (the package folder is created inside)</label><input id="pfmodOut"></div>
  <div style="color:var(--faint);font-size:11.5px">At most 4 files per package; the runtime accepts INP, vehicle .psppve, .pspptx textures and the HUD palette.
    The package holds game files edited by you: keep it on your machine, do not publish it.</div>
  <div id="pfmodResult"></div>
  <div class="modal-actions"><button onclick="closePfmod()">Close</button>
    <button onclick="pfmodReload()">Refresh</button>
    <button class="primary" onclick="pfmodExport()">Export package</button></div>
</div>`;
    document.body.appendChild(m);
  }

  function renderFiles(j) {
    files = j.files || [];
    if (!el('pfmodOut').value) el('pfmodOut').value = j.default_out || '';
    if (!files.length) { el('pfmodFiles').innerHTML = 'No edited game files yet. Edit something in a hub or editor, then come back.'; return; }
    let h = '<table style="width:100%;border-collapse:collapse;font-size:12.5px">' +
      '<tr style="text-align:left;color:var(--muted)"><th></th><th>File (logical path)</th><th>Kind</th><th>Runtime check</th><th>Copies</th><th></th></tr>';
    files.forEach((f, i) => {
      const ok = f.kind && f.valid;
      const left = f.copies - f.copies_edited;
      const warn = f.copies > 1 && left > 0;
      h += `<tr style="border-top:1px solid var(--border)">
        <td><input type="checkbox" id="pfmodSel${i}" ${ok ? 'checked' : 'disabled'}></td>
        <td title="${esc(f.rel)}">${esc(f.target || f.rel)}<div style="color:var(--faint);font-size:11px">${esc(f.bytes)} bytes</div></td>
        <td>${esc(f.kind || '—')}</td>
        <td>${ok ? '✓ accepted' : '<span style="color:#e57">✗ ' + esc(f.why) + '</span>'}</td>
        <td>${esc(f.copies_edited)} of ${esc(f.copies)} edited${f.variants > 1 ? ' · ' + f.variants + ' contents' : ''}
          ${warn ? '<div style="color:#e9a23b;font-size:11px">⚠ ' + left + ' copies still original: missions using them keep the old file</div>' : ''}</td>
        <td><button onclick="pfmodShowCopies(${i})">Copies…</button></td></tr>`;
    });
    el('pfmodFiles').innerHTML = h + '</table>';
  }

  window.pfmodReload = async () => {
    el('pfmodFiles').textContent = 'Loading… (the first run indexes all STF, up to a minute)';
    el('pfmodCopies').innerHTML = '';
    try { renderFiles(await getJson('/pfmod/edited')); }
    catch (e) { el('pfmodFiles').textContent = 'Error: ' + e.message; }
  };

  window.openPfmod = () => { ensureModal(); el('pfmodModal').classList.remove('hidden'); pfmodReload(); };
  window.closePfmod = () => el('pfmodModal').classList.add('hidden');

  window.pfmodShowCopies = async (i) => {
    const f = files[i]; const box = el('pfmodCopies');
    box.innerHTML = '<div class="readout">Reading copies…</div>';
    let j;
    try { j = await getJson('/pfmod/copies?rel=' + encodeURIComponent(f.rel)); }
    catch (e) { box.innerHTML = '<div class="readout">Error: ' + esc(e.message) + '</div>'; return; }
    const names = {}, layouts = {}; let n = 0, m = 0;
    Object.keys(j.variants).forEach(k => { names[k] = String.fromCharCode(65 + n++); });
    Object.keys(j.byte_variants || {}).forEach(k => { layouts[k] = String(++m); });
    let h = `<h4 style="margin:14px 0 6px">Copies of ${esc(j.target)}</h4>
      <table style="width:100%;border-collapse:collapse;font-size:12px"><tr style="text-align:left;color:var(--muted)">
      <th>Where the game takes it</th><th title="Original content (INP: parsed tree)">Original content</th>
      <th title="Original byte layout: the same INP content can be stored in different layouts">Byte layout</th><th>Now</th></tr>`;
    j.copies.forEach(c => {
      const now = c.same_as_this ? '✓ same as your edit' : (c.edited ? 'edited (other bytes)' : 'original');
      h += `<tr style="border-top:1px solid var(--border)"><td>${esc(c.scope)}${c.mounted ? ' <i>(mounted)</i>' : ''}</td>
        <td>${esc(names[c.orig_content] || '?')}</td><td>${esc(layouts[c.orig_sha] || '?')}</td>
        <td style="color:${c.same_as_this ? 'var(--ok,#4c9)' : 'var(--muted)'}">${now}</td></tr>`;
    });
    h += `</table>
      <div class="modal-actions" style="justify-content:flex-start">
        <button class="primary" onclick="pfmodSync(${i},false)">Write to copies with the same original content</button>
        ${Object.keys(j.variants).length > 1 ? `<button onclick="pfmodSync(${i},true)">Write to all copies (also other content)</button>` : ''}
      </div>
      <div style="color:var(--faint);font-size:11.5px">INP copies are compared by content, so a different byte layout of the same values is updated too.
        Copies with other original content have their own values: overwriting them replaces those values.</div>`;
    box.innerHTML = h;
  };

  window.pfmodSync = async (i, all) => {
    const f = files[i];
    try { await postJson('/pfmod/sync', {rel: f.rel, include_variants: !!all}); }
    catch (e) { note('Error: ' + e.message, 'err'); return; }
    const box = el('pfmodCopies');
    for (;;) {
      await new Promise(r => setTimeout(r, 400));
      const p = await getJson('/progress');
      box.innerHTML = '<div class="readout">' + esc(p.msg) + ' ' + esc(p.pct) + '%</div>';
      if (p.error) { box.innerHTML = '<div class="readout">Error: ' + esc(p.error) + '</div>'; return; }
      if (!p.busy) {
        const res = p.result || [];
        const count = k => res.filter(r => r.result.startsWith(k)).length;
        note(`Copies: ${count('written')} written, ${count('already')} already, ${count('skipped')} skipped`, 'ok');
        await pfmodReload(); pfmodShowCopies(i); return;
      }
    }
  };

  window.pfmodExport = async () => {
    const rels = files.filter((f, i) => el('pfmodSel' + i) && el('pfmodSel' + i).checked).map(f => f.rel);
    if (!rels.length) { note('Select at least one accepted file', 'err'); return; }
    const body = {id: el('pfmodId').value.trim(), name: el('pfmodName').value.trim(), author: el('pfmodAuthor').value.trim() || 'me',
      version: el('pfmodVer').value.trim() || '1.0.0', priority: parseInt(el('pfmodPrio').value, 10) || 0,
      description: el('pfmodDesc').value.trim(), out: el('pfmodOut').value.trim(), rels};
    try {
      const r = await postJson('/pfmod/export', body);
      el('pfmodResult').innerHTML = `<div class="readout" style="white-space:pre-wrap;margin-top:10px">Written: ${esc(r.dir)}\n\n${esc(r.manifest)}\n${(r.warnings || []).map(w => '⚠ ' + esc(w)).join('\n')}\n\nCopy the folder to ms0:/PSP/MODS/UCUS98640/ and enable it in MODS.</div>`;
      note('Package exported', 'ok');
    } catch (e) {
      el('pfmodResult').innerHTML = '<div class="readout" style="margin-top:10px;color:#e57">✗ ' + esc(e.message) + '</div>';
    }
  };
})();
