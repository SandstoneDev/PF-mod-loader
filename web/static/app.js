import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js?v=33';

let cur=null, renderer, scene, camera, controls, _resizeObs=null;
const MOUNT_SUFFIX_JS='__unpacked';
let _files=[], _projectOpen=false;
let _hist=[], _histI=-1, _navLock=false;   // file back/forward history
let _docs=[], _activeDoc=null;             // open document tabs (files + hubs)

const $=id=>document.getElementById(id);
async function jget(u){ const r=await fetch(u); if(!r.ok){toast('Error: '+await r.text(),'err'); throw new Error(r.status);} return r; }
async function jpost(u,b){ const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:b?JSON.stringify(b):'{}'}); if(!r.ok) toast('Error: '+await r.text(),'err'); return r; }
function base(p){ return (p||'').split(/[\\/]/).pop(); }

/* ── toast ─────────────────────────────────────────── */
function toast(msg,kind){ const t=document.createElement('div'); t.className='toast'+(kind?' '+kind:''); t.textContent=msg;
  $('toasts').appendChild(t); setTimeout(()=>{t.style.opacity='0';t.style.transition='opacity .4s';setTimeout(()=>t.remove(),400);},3200); }

/* ── progress overlay ──────────────────────────────── */
function showOverlay(title){ $('ovTitle').textContent=title; $('ovPct').textContent=''; $('ovMsg').textContent='Starting…';
  $('ovErr').style.display='none'; $('ovErr').textContent=''; $('ovActions').classList.remove('show'); $('ovCancelRow').classList.remove('show');
  $('ovSpin').style.display=''; const f=$('ovFill'); f.classList.add('indet'); f.style.width=''; $('overlay').classList.remove('hidden'); }
function setOverlay(pct,msg){ const f=$('ovFill');
  if(pct>0){ f.classList.remove('indet'); f.style.width=pct+'%'; $('ovPct').textContent=pct+'%'; }
  if(msg) $('ovMsg').textContent=msg; }
function overlayError(err){ $('ovSpin').style.display='none'; $('ovFill').classList.remove('indet'); $('ovCancelRow').classList.remove('show');
  $('ovTitle').textContent='Error'; $('ovErr').style.display='block'; $('ovErr').textContent=err||'Unknown error';
  $('ovActions').classList.add('show'); }
window.hideOverlay=()=>$('overlay').classList.add('hidden');

// poll /progress until !busy; onDone(progress) on success, overlay shows error otherwise
function pollProgress(onDone){
  const id=setInterval(async()=>{
    let j; try{ j=await(await fetch('/progress')).json(); }catch(e){ return; }
    setOverlay(j.pct||0, j.msg);
    $('ovCancelRow').classList.toggle('show', !!(j.busy&&j.cancellable));   // Export data can be cancelled
    if(!j.busy){ clearInterval(id); $('ovCancelRow').classList.remove('show');
      if(j.error) overlayError(j.error);
      else onDone(j); }
  },300);
}

/* ── Open flow: modal (Browse native dialog OR paste path) → /open + progress ── */
window.openImg=()=>{ $('openHint').textContent=''; $('openModal').classList.remove('hidden'); $('openImgPath').focus(); };
window.closeOpen=()=>$('openModal').classList.add('hidden');

/* ── Editors menu (task editors grouped; the bar keeps the image actions) ── */
window.toggleEditors=(ev)=>{ ev.stopPropagation(); const m=$('edMenu'); m.classList.toggle('hidden');
  if(m.classList.contains('hidden')) return;
  m.querySelectorAll('.ed-group').forEach(g=>{   // a group the open game has no editor for stays out
    g.style.display=[...g.querySelectorAll('button')].some(b=>b.style.display!=='none')?'':'none'; });
  // open towards the side with room (the bar wraps on a narrow window)
  const b=$('btnEditors').getBoundingClientRect(); m.style.left=''; m.style.right='';
  if(b.right-m.offsetWidth<0){ m.style.left='0'; m.style.right='auto'; } };
window.edMenuClick=(ev)=>{ if(ev.target.closest('button')) $('edMenu').classList.add('hidden'); ev.stopPropagation(); };
document.addEventListener('click',()=>{ const m=$('edMenu'); if(m) m.classList.add('hidden'); });

// Browse buttons call the server-side native dialog. Works when the server is
// launched from a normal terminal (interactive desktop). If it returns nothing
// (cancelled, or no desktop), the user just pastes the path into the field.
async function _browse(endpoint, targetId, what){
  const hint=$('openHint');
  hint.textContent='Opening the Windows '+what+' picker… (look behind this window if you don’t see it)';
  try{
    const j=await(await fetch(endpoint)).json();
    if(j.path){ if(targetId) $(targetId).value=j.path; hint.textContent=''; return j.path; }
    hint.textContent='No '+what+' selected — you can also paste the path into the field above.';
  }catch(e){ hint.textContent='Picker unavailable here — paste the path manually above.'; }
  return '';
}
window.browseImg=()=>_browse('/pick-file','openImgPath','file');
window.browseFolder=()=>_browse('/pick-folder','openProjDir','folder');

// Attach to an already-unpacked project folder — no re-extraction.
window.openExisting=async()=>{
  let dir=$('openProjDir').value.trim();
  if(!dir){ dir=(await _browse('/pick-folder','openProjDir','folder')||'').trim(); }  // open native picker like Browse
  if(!dir){ $('openHint').textContent='Pick (or paste) the existing project folder.'; return; }
  closeOpen(); showOverlay('Loading project');
  let r; try{ r=await fetch('/open-folder',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({projdir:dir})}); }
  catch(e){ overlayError('Server unreachable — is the PF server still running?'); return; }
  if(!r.ok){ overlayError(await r.text()); return; }
  const j=await r.json();
  setProject(j.image||dir, dir);
  await loadTree();
  hideOverlay();
  toast('Project loaded (no re-unpack) ✓','ok');
};

window.startOpen=async()=>{
  const image=$('openImgPath').value.trim(), projdir=$('openProjDir').value.trim();
  if(!image){ $('openHint').textContent='Enter or Browse for a game image first.'; return; }
  closeOpen();
  showOverlay('Opening '+base(image));
  let r; try{ r=await fetch('/open',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({image,projdir})}); }
  catch(e){ overlayError('Server unreachable — is the PF server still running?'); return; }
  if(r.status===409){ overlayError('Another operation is already running.'); return; }
  if(!r.ok){ overlayError(await r.text()); return; }
  pollProgress(async(j)=>{
    setProject(image, j.projdir||projdir||image);
    await loadTree();
    hideOverlay();
    toast('Image opened ✓ files are extracted when you open them','ok');
  });
};

// Export data: extract every file of the image into the project folder (/export), cancellable.
window.exportData=async()=>{
  showOverlay('Exporting data');
  let r; try{ r=await fetch('/export',{method:'POST'}); }
  catch(e){ overlayError('Server unreachable — is the PF server still running?'); return; }
  if(r.status===409){ overlayError('Another operation is already running.'); return; }
  if(!r.ok){ overlayError(await r.text()); return; }
  const s=await r.json();
  if(!s.started){ hideOverlay(); toast(s.note||'Nothing to export','ok'); updateExportBtn(); return; }
  pollProgress((j)=>{ hideOverlay(); updateExportBtn();
    if(j.cancelled) toast('Export cancelled. Export data again continues where it stopped.','err');
    else toast((j.msg||'Exported')+' ✓','ok'); });
};
window.cancelJob=async()=>{ $('ovCancel').disabled=true; try{ await fetch('/export/cancel',{method:'POST'}); }catch(e){} $('ovCancel').disabled=false; };
async function updateExportBtn(){ const b=$('btnExport'); if(!b) return;
  let j; try{ j=await(await fetch('/project/info')).json(); }catch(e){ return; }
  if(!j.open){ b.disabled=true; return; }
  const ex=j.export; b.disabled=!j.lazy;
  b.title=!j.lazy?'This project folder already holds every file.'
    :('Extract every file of the image into the project folder: '+ex.on_disk+' of '+ex.files+' files there now ('
      +(ex.on_disk_bytes/1048576).toFixed(0)+' of '+(ex.bytes/1048576).toFixed(0)+' MB).'); }

// Mod patch: install the mod runtime and the bundled mods on the memory stick.
window.openModPatch=async()=>{
  openPatch();
};

function setProject(img,dir){
  _projectOpen=true;
  $('projChip').classList.remove('empty');
  $('pcImg').textContent=base(img)||img;
  $('pcDir').textContent=dir||'';
  $('pcImg').title=img; $('pcDir').title=dir||'';
  ['btnBuild','btnRestore','btnTweaks','btnVeh','btnWpn','btnChar','btnDlg','btnMis','btnText'].forEach(b=>{const el=$(b);if(el)el.disabled=false;});
  applyCapabilities(); updateExportBtn();
}
// Game profile (PF1 / PFEJ): hide the PF1 hubs the open game does not support (GET /capabilities).
const HUB_CAPS={btnTweaks:'tweaks',btnVeh:'vehicles',btnWpn:'weapons',btnChar:'characters',btnMis:'missions.edit',btnDlg:'dialogue',btnText:'uitext'};
let _capSeq=0;   // only the newest /capabilities answer applies
async function applyCapabilities(){ const seq=++_capSeq;
  for(const id of Object.keys(HUB_CAPS)){ const el=$(id); if(el) el.style.display=''; }   // visible unless the game lacks it
  let j; try{ j=await(await fetch('/capabilities')).json(); }catch(e){ return; }
  if(seq!==_capSeq||!j) return; pfejHook(j); if(typeof msaeHook==='function') msaeHook(j); if(!j.open) return; const caps=new Set(j.capabilities||[]);
  for(const [id,cap] of Object.entries(HUB_CAPS)){ const el=$(id); if(el) el.style.display=caps.has(cap)?'':'none'; } }
// PFEJ editors (pfej.js: text, Surfaces, subtitles): loaded with the first PFEJ project, told every profile change.
function pfejHook(j){ window._pfejCaps=j; if(window.pfejUi){ window.pfejUi.apply(j); return; }
  if(j.open&&j.game==='pfej'&&!$('pfejJs')){ const s=document.createElement('script'); s.id='pfejJs'; s.src='pfej.js?v=1'; document.body.appendChild(s); } }

/* ── file tree (collapsible) ───────────────────────── */
async function loadTree(){ const t=await(await jget('/tree')).json(); _files=t.files||[]; renderTree(_files); }
function ext(f){ return f.toLowerCase().split('.').pop(); }
function dotClass(name){ const e=ext(name);
  if(['chpsp','pspp3d','psppve','pspl3d','ps2l3d','pob','pspchunk'].includes(e))return'model';
  if(['pspptx','png','jpg','jpeg'].includes(e))return'tex';
  if(['inp','txt'].includes(e))return'script';
  if(['vag','at3','vib','vdb','vbf','eva'].includes(e))return'audio';
  if(e==='pspprt'||e==='pspglo')return'fx';
  if(e==='pspfnt')return'font';
  if(['datpsp','sub','msdpsp','weppsp','chnpsp','respsp','var','atkpat','vpd'].includes(e))return'data';
  if(e==='pspppprt')return'fx';
  if(e==='dat')return'data';
  if(e==='msp')return'data';
  if(e==='stf')return'archive';
  if(e==='fnt')return'font';
  if(e==='pspptb')return'tex';
  if(e==='pph')return'model';
  return'other'; }

function buildNested(files){
  const root={dirs:{},files:[]};
  for(const f of files){ const parts=f.split('/'); let node=root;
    for(let i=0;i<parts.length-1;i++){ const p=parts[i]; node.dirs[p]=node.dirs[p]||{dirs:{},files:[]}; node=node.dirs[p]; }
    node.files.push({name:parts[parts.length-1],path:f}); }
  return root;
}
function renderNode(node,parent,depth,expandAll){
  const names=Object.keys(node.dirs).sort((a,b)=>a.localeCompare(b));
  for(const name of names){
    const row=document.createElement('div'); row.className='row dir';
    row.style.paddingLeft=(6+depth*13)+'px';
    const tw=document.createElement('span'); tw.className='tw'; tw.textContent=expandAll?'▾':'▸';
    const nm=document.createElement('span'); nm.className='nm'; nm.textContent=name;
    row.append(tw,nm); parent.appendChild(row);
    const kids=document.createElement('div'); kids.className='kids'+(expandAll?'':' collapsed'); parent.appendChild(kids);
    row.onclick=()=>{ const c=kids.classList.toggle('collapsed'); tw.textContent=c?'▸':'▾'; };
    renderNode(node.dirs[name],kids,depth+1,expandAll);
  }
  for(const f of node.files.sort((a,b)=>a.name.localeCompare(b.name))){
    const row=document.createElement('div'); row.className='row file'; row.dataset.path=f.path;
    row.style.paddingLeft=(6+depth*13+12)+'px';
    const dot=document.createElement('span'); dot.className='dot '+dotClass(f.name);
    const nm=document.createElement('span'); nm.className='nm'; nm.textContent=f.name;
    row.append(dot,nm); row.title=f.path; row.onclick=()=>select(f.path,row); parent.appendChild(row);
  }
}
function renderTree(files){
  const t=$('tree'); t.innerHTML='';
  if(!files.length){ t.innerHTML='<div id="treeEmpty">No files.</div>'; return; }
  const expandAll = files.length<_files.length;   // filtering → expand to reveal matches
  renderNode(buildNested(files),t,0,expandAll);
}
let _typeFilter='';   // '' = all, else a dotClass: model/tex/script/audio/fx/data/font/archive
function _treeFilterApply(){
  const q=($('filter')?.value||'').trim().toLowerCase();
  let fs=_files;
  if(_typeFilter) fs=fs.filter(f=>dotClass(f)===_typeFilter);
  if(q) fs=fs.filter(f=>f.toLowerCase().includes(q));
  renderTree(fs);   // filtered subset -> renderTree auto-expands folders to reveal matches
}
window.applyFilter=()=>_treeFilterApply();
window.applyTypeFilter=(t)=>{ _typeFilter=(t===_typeFilter?'':t);   // click active chip again = clear
  document.querySelectorAll('#typeChips .tchip').forEach(b=>b.classList.toggle('active',b.dataset.t===_typeFilter));
  _treeFilterApply(); };

function _defaultView(rel){ const e=ext(rel);
  const audio=['vag','at3','vib','vdb','eva','vbf'].includes(e);
  const img=['pspptx','png','jpg','jpeg'].includes(e);
  const model3d=['pspp3d','psppve','chpsp','pspl3d','ps2l3d','pob','pspchunk'].includes(e);
  return e==='pob'?'pob':e==='pph'?'pph':e==='pspptb'?'texbundle':img?'tex':e==='inp'?'inp':e==='txt'?'text':model3d?'3d':audio?'audio':e==='pspppprt'?'fx':e==='dat'?'data':e==='msp'?'msp':e==='stf'?'stf':e==='fnt'?'font':'hex'; }
function select(rel,row){
  if(!_navLock && rel && rel!==_hist[_histI]){           // record in back/forward history
    _hist=_hist.slice(0,_histI+1); _hist.push(rel); _histI=_hist.length-1; _histUpd();
  }
  document.querySelectorAll('#tree .row.sel').forEach(r=>r.classList.remove('sel'));
  if(row) row.classList.add('sel');
  openDoc({kind:'file', rel});                            // open/activate this file's document tab
}

/* ── tabs ──────────────────────────────────────────── */
const _paneLoading=(rel)=>`<div class="paneload"><div>⏳ Processing <b>${base(rel)}</b>…</div><div class="ldbar"><i></i></div></div>`;
// Global top progress bar — stays visible while ANY file decode is in-flight, even
// for loaders (load3d/loadPph) that immediately overwrite the pane with an empty
// canvas before their fetch resolves. Counter-based so overlapping loads behave.
let _busyN=0;
window._setBusy=(on)=>{ _busyN=Math.max(0,_busyN+(on?1:-1));
  const el=$('topload'); if(el) el.classList.toggle('on',_busyN>0); };
const _LOADERS={tex:loadTex,inp:loadInp,text:loadText,'3d':load3d,audio:loadAudio,
  fx:loadFx,data:loadData,stf:loadStf,font:loadFont,texbundle:loadTexBundle,
  pob:loadPob,msp:loadMsp,pph:loadPph};
window.tab=(w)=>{ const p=$('pane');
  const _d=_curDoc(); if(_d&&_d.kind==='file') _d.view=w;   // remember per-document view mode
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.toggle('active',b.dataset.tab===w));
  if(w==='trainer'){ showTrainer(p); return; }
  if(!cur){ p.innerHTML='<div class="placeholder"><div class="big">📄</div><div>Select a file from the tree.</div></div>'; return; }
  p.innerHTML=_paneLoading(cur);   // immediate feedback while the file decodes (loader overwrites on done)
  const fn=_LOADERS[w]||loadHex;
  _setBusy(true);                  // top bar runs until the (async) loader settles
  Promise.resolve().then(()=>fn(p))
    .catch(e=>{ p.innerHTML=`<div class="paneload">⚠ Failed to open <b>${base(cur)}</b>: ${(e&&e.message)||e}</div>`; })
    .finally(()=>_setBusy(false)); };

/* ── .msp spawn editor (edit positions → repacks into .stf on Build) ── */
async function loadMsp(p){
  let j; try{ j=await(await jget('/msp?rel='+encodeURIComponent(cur))).json(); }catch(e){ return; }
  if(j.error){ p.innerHTML=`<h3>${base(cur)}</h3><div class="placeholder"><div>${j.error}</div></div>`; return; }
  const ents=j.entities||[]; window._mspEnts=ents;
  let h=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${ents.length} entities</span></h3>
    <div class="readout">World-space spawns (same coords as terrain). Edit X/Y/Z (+ heading for vehicles) → Save → on <b>Build</b> it re-packs into the parent .stf.</div>
    <table class="dt"><thead><tr><th>#</th><th>kind</th><th>type</th><th>X</th><th>Y</th><th>Z</th><th>heading°</th></tr></thead><tbody>`;
  ents.forEach((e,gi)=>{ const tag=e.is_player?' ⭐':e.is_cop?' 🚓':'';
    h+=`<tr><td class="ri">${e.index}</td><td>${e.kind}${tag}</td><td>${e.type_id}</td>
      <td><input type="number" step="0.5" data-g="${gi}" data-f="x" value="${e.position[0]}"></td>
      <td><input type="number" step="0.5" data-g="${gi}" data-f="y" value="${e.position[1]}"></td>
      <td><input type="number" step="0.5" data-g="${gi}" data-f="z" value="${e.position[2]}"></td>
      <td>${e.kind==='vehicle'?`<input type="number" step="1" data-g="${gi}" data-f="h" value="${e.heading}">`:''}</td></tr>`; });
  h+=`</tbody></table><button class="primary" style="margin-top:12px" onclick="saveMsp()">Save spawns</button>`;
  p.innerHTML=h;
}
window.saveMsp=async()=>{
  const g=(gi,f)=>{ const el=document.querySelector(`#pane input[data-g="${gi}"][data-f="${f}"]`); return el?+el.value:undefined; };
  const edits=(window._mspEnts||[]).map((e,gi)=>{
    const o={kind:e.kind,index:e.index,position:[g(gi,'x'),g(gi,'y'),g(gi,'z')]};
    if(e.kind==='vehicle'){ const hh=g(gi,'h'); if(hh!==undefined) o.heading=hh; }
    return o;
  });
  const r=await jpost('/msp/save',{rel:cur,edits}); if(r.ok) toast('Spawns saved ✓ — Build to repack into .stf','ok');
};

/* ── .pob prop: embedded model + physics editor ─────── */
async function loadPob(p){
  let j; try{ j=await(await jget('/pob?rel='+encodeURIComponent(cur))).json(); }catch(e){ return; }
  if(j.error){ p.innerHTML=`<h3>${base(cur)}</h3><div class="placeholder"><div>${j.error}</div></div>`; return; }
  p.innerHTML=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">destructible prop · type ${j.type_id}</span></h3>
    <div style="display:flex;gap:18px;flex-wrap:wrap">
      <div style="flex:1;min-width:320px"><div id="pobView" style="height:320px"></div></div>
      <div style="flex:1;min-width:280px">
        <h4>Physics</h4>
        <div class="kv"><label>Mass (kg)</label><input type="number" step="0.5" id="pob_mass" value="${j.mass}"></div>
        <div class="kv"><label>Friction</label><input type="number" step="0.05" id="pob_friction" value="${j.friction}"></div>
        <div class="kv"><label>Restitution</label><input type="number" step="0.05" id="pob_restitution" value="${j.restitution}"></div>
        <div class="kv"><label>BBox X/Y/Z</label>
          <input type="number" step="0.01" id="pob_bx" value="${j.bbox[0]}" style="width:74px">
          <input type="number" step="0.01" id="pob_by" value="${j.bbox[1]}" style="width:74px">
          <input type="number" step="0.01" id="pob_bz" value="${j.bbox[2]}" style="width:74px"></div>
        <button class="primary" onclick="savePob()">Save physics</button>
        <p style="color:var(--muted);font-size:12px;margin-top:8px">Mass auto-syncs inverse-mass. In-place edit — Restore reverts.</p>
      </div></div>`;
  load3d($('pobView'));   // embedded .pspp3d model (model.decode on the .pob)
}
window.savePob=async()=>{
  const fields={mass:+$('pob_mass').value,friction:+$('pob_friction').value,restitution:+$('pob_restitution').value,
    bbox:[+$('pob_bx').value,+$('pob_by').value,+$('pob_bz').value]};
  const r=await jpost('/pob/save',{rel:cur,fields}); if(r.ok) toast('Prop physics saved ✓','ok');
};

/* ── .pph collision hull: invisible walls + box/terrain wireframe ─────── */
async function loadPph(p){
  p.innerHTML=`<div class="gl-wrap"><canvas id="gl"></canvas><div class="gl-badge">${base(cur)}</div></div>`;
  const wrap=p.querySelector('.gl-wrap'), cv=$('gl');
  let j; try{ j=await(await jget('/pph?rel='+encodeURIComponent(cur))).json(); }catch(e){ return; }
  if(j.error){ p.innerHTML=`<h3>${base(cur)}</h3><div class="readout">${j.error}</div>`; return; }
  const segs=j.segments||[], meshes=j.meshes||[], info=j.info||{};
  if(!segs.length && !meshes.length){ p.innerHTML=`<h3>${base(cur)}</h3><div class="readout">No collision geometry decoded.</div>`; return; }
  const W=wrap.clientWidth||700, H=wrap.clientHeight||440;
  _disposeV3d();   // free the previous viewer's WebGL context
  renderer=new THREE.WebGLRenderer({canvas:cv,antialias:true}); renderer.setSize(W,H,false);
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  scene=new THREE.Scene(); scene.background=new THREE.Color(0x10121a);
  camera=new THREE.PerspectiveCamera(50,W/H,0.01,100000);
  controls=new OrbitControls(camera,cv);
  const box=new THREE.Box3();
  if(segs.length){                                   // walls + box edges (exact)
    const pos=new Float32Array(segs.length*6);
    segs.forEach((s,i)=>{ const o=i*6; pos[o]=s[0][0];pos[o+1]=s[0][1];pos[o+2]=s[0][2];
      pos[o+3]=s[1][0];pos[o+4]=s[1][1];pos[o+5]=s[1][2]; });
    const g=new THREE.BufferGeometry(); g.setAttribute('position',new THREE.BufferAttribute(pos,3));
    scene.add(new THREE.LineSegments(g,new THREE.LineBasicMaterial({color:0x35d1c4})));
    g.computeBoundingBox(); if(g.boundingBox) box.union(g.boundingBox);
  }
  meshes.forEach(m=>{                                 // terrain (approx AABB) wireframe
    if(!m.verts||!m.verts.length) return;
    const g=new THREE.BufferGeometry();
    g.setAttribute('position',new THREE.Float32BufferAttribute(m.verts.flat(),3));
    g.setIndex(m.faces.flat());
    scene.add(new THREE.Mesh(g,new THREE.MeshBasicMaterial({
      color:m.approx?0x556070:0x35d1c4,wireframe:true,transparent:true,opacity:m.approx?0.3:0.7})));
    g.computeBoundingBox(); if(g.boundingBox) box.union(g.boundingBox);
  });
  const center=box.getCenter(new THREE.Vector3()), size=box.getSize(new THREE.Vector3());
  const md=Math.max(size.x,size.y,size.z)||1;
  camera.near=Math.max(md/2000,0.01); camera.far=md*80; camera.updateProjectionMatrix();
  camera.position.set(center.x+md*0.7,center.y+md*0.6,center.z+md*1.1);
  controls.target.copy(center); controls.update();
  const byType=Object.entries(info.by_type||{}).map(([k,v])=>`${v} ${k}`).join(', ');
  wrap.querySelector('.gl-badge').innerHTML=`${base(cur)} <span style="opacity:.65">· ${byType||segs.length+' seg'} · collision</span>`;
  if(_resizeObs) _resizeObs.disconnect();
  _resizeObs=new ResizeObserver(()=>{ const w=wrap.clientWidth,h=wrap.clientHeight; if(w&&h){ renderer.setSize(w,h,false); camera.aspect=w/h; camera.updateProjectionMatrix(); }});
  _resizeObs.observe(wrap);
  _v3d={renderer,resizeObs:_resizeObs,raf:0};
  (function loop(){ if(!document.body.contains(cv)){ if(_resizeObs)_resizeObs.disconnect(); return; }
    _v3d.raf=requestAnimationFrame(loop); controls.update(); renderer.render(scene,camera); })();
}

/* ── .pspptb texture-bundle gallery ──────────────────── */
async function loadTexBundle(p){
  let j; try{ j=await(await jget('/pspptb?rel='+encodeURIComponent(cur))).json(); }catch(e){ return; }
  if(j.error){ p.innerHTML=`<h3>${base(cur)}</h3><div class="placeholder"><div>${j.error}</div></div>`; return; }
  let h=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${j.textures.length} textures</span></h3>
    <p style="color:var(--muted);font-size:12px">Replace keeps the original size + format (auto-resized).</p>
    <input type="file" id="tbf" accept="image/png,image/*" style="display:none"><div class="tb-grid">`;
  j.textures.forEach(t=>{ h+=`<div class="tb-cell"><img src="${t.png}"><div class="tb-cap">#${t.index} · ${t.width}×${t.height} · ${t.format}</div><button style="margin-top:4px;font-size:11px;padding:3px 8px" onclick="replaceTb(${t.index})">Replace</button></div>`; });
  h+=`</div>`;
  p.innerHTML=h;
}
window.replaceTb=(i)=>{ const inp=$('tbf'); if(!inp) return; window._tbIdx=i;
  inp.onchange=async()=>{ const f=inp.files[0]; if(!f) return; const fd=new FormData(); fd.append('file',f);
    const r=await fetch('/pspptb/replace?rel='+encodeURIComponent(cur)+'&index='+window._tbIdx,{method:'POST',body:fd});
    if(r.ok){ _modelCache={}; toast('Texture #'+window._tbIdx+' replaced ✓','ok'); loadTexBundle($('pane')); } else toast('Error: '+await r.text(),'err');
    inp.value=''; };
  inp.click();
};

/* ── Vehicle hub (pick car → model + textures + stats + config) ── */
window.openVehicles=async()=>{
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.remove('active'));
  let j; try{ j=await(await jget('/vehicles')).json(); }catch(e){ return; }
  const opts=(j.vehicles||[]).map(v=>`<option value="${v.id}">${v.id} · ${v.name} (${v.class})</option>`).join('');
  $('pane').innerHTML=`<h3>🚗 Vehicle hub <span style="color:var(--muted);font-size:12px">${(j.vehicles||[]).length} vehicles</span></h3>
    <div class="kv"><label>Vehicle</label><select id="vehSel" onchange="loadVehicle(this.value)" style="min-width:260px"><option value="">— pick a vehicle —</option>${opts}</select></div>
    ${j.source==='data'?`<div style="font-size:11.5px;color:var(--faint);margin-top:4px">Read from the model files: number, model and kind. Class, engine sound and table names are not in the data files: they come only from a <code>vehicles_registry.json</code> in the user data folder.</div>`:''}
    <div id="vehBody" style="margin-top:10px"></div>`;
};
// reveal a file in the tree: clear filter, expand its ancestor dirs, return its row.
// (querySelector matches hidden rows too, so we must expand even when the row exists.)
function _revealRow(rel){
  const fi=$('filter'); if(fi&&fi.value){ fi.value=''; applyFilter(''); }
  const row=document.querySelector(`#tree .row.file[data-path="${(rel||'').replace(/"/g,'\\"')}"]`);
  if(!row) return null;
  let el=row.parentElement;                       // walk up, un-collapse each .kids ancestor
  while(el && el.id!=='tree'){
    if(el.classList && el.classList.contains('kids')){
      el.classList.remove('collapsed');
      const dirRow=el.previousElementSibling;     // the dir header sits just before its .kids
      if(dirRow && dirRow.classList.contains('dir')){ const tw=dirRow.querySelector('.tw'); if(tw) tw.textContent='▾'; }
    }
    el=el.parentElement;
  }
  return row;
}
// open a file in the inspector (used by hubs: Surfaces.inp etc.) — also highlights+scrolls the tree row
window.gotoRel=(rel)=>{ if(!rel) return; const row=_revealRow(rel);
  select(rel,row); if(row) row.scrollIntoView({block:'center',behavior:'smooth'}); };
// back/forward through visited files
function _histUpd(){ const b=$('navBack'),f=$('navFwd');
  if(b) b.disabled=_histI<=0; if(f) f.disabled=_histI>=_hist.length-1; }
window.navHist=(d)=>{ const ni=_histI+d; if(ni<0||ni>=_hist.length) return;
  _histI=ni; const rel=_hist[ni]; const row=_revealRow(rel);
  _navLock=true; select(rel,row); _navLock=false; _histUpd();
  if(row) row.scrollIntoView({block:'center',behavior:'smooth'}); };

/* ── document tabs: open hubs + files as switchable tabs ──────────── */
const HUBS={
  vehicles:  {icon:'🚗', title:'Vehicles',   render:()=>window.openVehicles()},
  weapons:   {icon:'🔫', title:'Weapons',    render:()=>window.openWeapons()},
  characters:{icon:'🧍', title:'Characters', render:()=>window.openCharacters()},
  dialogue:  {icon:'💬', title:'Dialogue',   render:()=>window.openDialogue()},
  missions:  {icon:'🗺', title:'Missions',   render:()=>window.openMissions()},
  tweaks:    {icon:'⚙',  title:'Tweaks',     render:()=>window.showTweaks()},
  uitext:    {icon:'🔤', title:'UI Text',     render:()=>window.openUiText()},
  guides:    {icon:'📖', title:'Guides',     render:()=>window.openGuides()},
};

/* ── 📖 Guides hub: bundled modding/structure docs (markdown), RU/EN ── */
function _mdEsc(s){ return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function _mdInline(s){ return s
  .replace(/`([^`]+)`/g,'<code>$1</code>')
  .replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>')
  .replace(/\[([^\]]+)\]\(([^)]+)\)/g,'<a href="$2" target="_blank" rel="noopener">$1</a>'); }
function mdToHtml(md){
  const L=(md||'').replace(/\r/g,'').split('\n'); const out=[]; let inCode=false, code=[], lt=null, li=[];
  const closeL=()=>{ if(lt){ out.push('<'+lt+'>'+li.join('')+'</'+lt+'>'); lt=null; li=[]; } };
  const cells=r=>r.replace(/^\s*\|/,'').replace(/\|\s*$/,'').split('|').map(c=>c.trim());
  for(let i=0;i<L.length;i++){ let ln=L[i];
    if(ln.trim().startsWith('```')){ if(inCode){ out.push('<pre class="md-pre">'+_mdEsc(code.join('\n'))+'</pre>'); code=[]; inCode=false; } else { closeL(); inCode=true; } continue; }
    if(inCode){ code.push(ln); continue; }
    if(/^\s*\|/.test(ln) && i+1<L.length && /-/.test(L[i+1]) && /^\s*\|?[\s:|-]+$/.test(L[i+1])){
      closeL(); let t='<table class="md-tbl"><thead><tr>'+cells(ln).map(c=>'<th>'+_mdInline(_mdEsc(c))+'</th>').join('')+'</tr></thead><tbody>';
      let j=i+2; while(j<L.length && /^\s*\|/.test(L[j])){ t+='<tr>'+cells(L[j]).map(c=>'<td>'+_mdInline(_mdEsc(c))+'</td>').join('')+'</tr>'; j++; }
      t+='</tbody></table>'; out.push(t); i=j-1; continue; }
    const h=ln.match(/^(#{1,4})\s+(.*)$/); if(h){ closeL(); out.push('<h'+h[1].length+'>'+_mdInline(_mdEsc(h[2]))+'</h'+h[1].length+'>'); continue; }
    if(/^\s*---+\s*$/.test(ln)){ closeL(); out.push('<hr>'); continue; }
    const ul=ln.match(/^\s*[-*]\s+(.*)$/), ol=ln.match(/^\s*\d+\.\s+(.*)$/);
    if(ul){ if(lt!=='ul'){ closeL(); lt='ul'; } li.push('<li>'+_mdInline(_mdEsc(ul[1]))+'</li>'); continue; }
    if(ol){ if(lt!=='ol'){ closeL(); lt='ol'; } li.push('<li>'+_mdInline(_mdEsc(ol[1]))+'</li>'); continue; }
    if(ln.trim()===''){ closeL(); continue; }
    closeL(); out.push('<p>'+_mdInline(_mdEsc(ln))+'</p>'); }
  if(inCode) out.push('<pre class="md-pre">'+_mdEsc(code.join('\n'))+'</pre>'); closeL();
  return out.join('\n');
}
window.openGuides=async()=>{
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.remove('active'));
  let toc=[]; try{ toc=((await(await fetch('/guides')).json()).topics)||[]; }catch(e){}
  window._guideToc=toc;
  if(window._guideLang==null){ try{ window._guideLang=localStorage.getItem('pf_guideLang')||'en'; }catch(e){ window._guideLang='en'; } }
  const lang=window._guideLang;
  const items=toc.map(t=>`<button class="gd-item" data-id="${t.id}" onclick="guideShow('${t.id}')">${t.icon||'•'} ${(t.title&&(t.title[lang]||t.title.en))||t.id}</button>`).join('');
  $('pane').innerHTML=`<div class="gd-wrap">
    <div class="gd-side">
      <div class="gd-langs"><button class="gd-lang ${lang==='en'?'active':''}" onclick="guideLang('en')">EN</button><button class="gd-lang ${lang==='ru'?'active':''}" onclick="guideLang('ru')">RU</button></div>
      <div class="gd-list">${items||'<div class="readout">No guides found.</div>'}</div>
    </div>
    <div class="gd-body" id="gdBody"><div class="placeholder"><div class="big">📖</div><div>Pick a guide on the left.</div></div></div>
  </div>`;
  const first=(window._guideCur && toc.some(t=>t.id===window._guideCur))?window._guideCur:(toc[0]&&toc[0].id);
  if(first) guideShow(first);
};
window.guideLang=(l)=>{ window._guideLang=l; try{localStorage.setItem('pf_guideLang',l);}catch(e){} openGuides(); };
window.guideShow=async(id)=>{ window._guideCur=id;
  document.querySelectorAll('.gd-item').forEach(b=>b.classList.toggle('active',b.dataset.id===id));
  const body=$('gdBody'); if(!body) return; body.innerHTML='<div class="paneload">…</div>';
  let j; try{ j=await(await fetch('/guide?id='+encodeURIComponent(id)+'&lang='+(window._guideLang||'en'))).json(); }catch(e){ body.innerHTML='<div class="readout">Failed to load guide.</div>'; return; }
  if(j.error){ body.innerHTML='<div class="readout">'+j.error+'</div>'; return; }
  body.innerHTML='<div class="md">'+mdToHtml(j.markdown||'')+'</div>';
  body.scrollTop=0;
};
function _curDoc(){ return _docs.find(d=>d.id===_activeDoc)||null; }
window.openDoc=(spec)=>{
  const id = spec.kind==='file' ? 'f:'+spec.rel : 'h:'+spec.kind;
  if(!_docs.some(d=>d.id===id)){
    _docs.push(spec.kind==='file'
      ? {id, kind:'file', rel:spec.rel, title:base(spec.rel), dot:dotClass(spec.rel)}
      : {id, kind:'hub', hub:spec.kind, title:HUBS[spec.kind].title, icon:HUBS[spec.kind].icon});
  }
  setActiveDoc(id);
};
window.setActiveDoc=async(id)=>{
  _activeDoc=id; renderDocTabs();
  const d=_curDoc(), tb=$('tabs');
  if(!d){ if(tb) tb.style.display=''; cur=null;
    $('pane').innerHTML='<div class="placeholder"><div class="big">🎮</div><div>No document open.<br>Pick a file or open a hub.</div></div>'; return; }
  if(d.kind==='file'){
    cur=d.rel; if(tb) tb.style.display='';
    document.querySelectorAll('#tree .row.sel').forEach(r=>r.classList.remove('sel'));
    const row=document.querySelector(`#tree .row.file[data-path="${(d.rel||'').replace(/"/g,'\\"')}"]`); if(row) row.classList.add('sel');
    tab(d.view||_defaultView(d.rel));
    showReach(d.rel);
  } else {
    cur=null; if(tb) tb.style.display='none';            // hub: view-mode tabs not applicable
    { const rc=$('reachChip'); if(rc) rc.innerHTML=''; }
    if(typeof _charDispose==='function') _charDispose();  // free any prior GL viewer
    await HUBS[d.hub].render();                            // renders into #pane
    // restore the last picked item so switching tabs doesn't reset the hub
    try{
      if(d.hub==='vehicles' && window._vehId!=null){ const s=$('vehSel'); if(s){ s.value=String(window._vehId); await loadVehicle(window._vehId); } }
      else if(d.hub==='characters' && window._charName){ const s=$('charSel'); if(s){ s.value=window._charName; await loadCharacter(window._charName); } }
    }catch(e){}
  }
};
window.closeDoc=(id,ev)=>{ if(ev) ev.stopPropagation();
  const i=_docs.findIndex(d=>d.id===id); if(i<0) return;
  const wasActive=_activeDoc===id;
  _docs.splice(i,1);
  if(wasActive){ const nxt=_docs[i]||_docs[i-1]||null;
    if(nxt) setActiveDoc(nxt.id);
    else { _activeDoc=null; renderDocTabs(); const tb=$('tabs'); if(tb) tb.style.display='';
      if(typeof _charDispose==='function') _charDispose(); cur=null;
      $('pane').innerHTML='<div class="placeholder"><div class="big">🎮</div><div>No document open.<br>Pick a file or open a hub.</div></div>'; }
  } else renderDocTabs();
};
function renderDocTabs(){ const bar=$('doctabs'); if(!bar) return;
  if(!_docs.length){ bar.style.display='none'; bar.innerHTML=''; return; }
  bar.style.display='';
  const ord=[..._docs].sort((a,b)=>(b.pinned?1:0)-(a.pinned?1:0));   // pinned tabs first
  bar.innerHTML=ord.map(d=>{
    const esc=d.id.replace(/\\/g,'\\\\').replace(/'/g,"\\'");
    const pin=d.pinned?'📌 ':'';
    const lbl=d.kind==='hub' ? `${pin}${d.icon} ${d.title}` : `${pin}<span class="dot ${d.dot}"></span><span class="dtab-nm">${d.title}</span>`;
    return `<div class="dtab${d.id===_activeDoc?' active':''}" onclick="setActiveDoc('${esc}')" oncontextmenu="return docCtx(event,'${esc}')" title="${d.kind==='file'?d.rel:d.title}">${lbl}<span class="dtab-x" onclick="closeDoc('${esc}',event)">✕</span></div>`;
  }).join('');
}
/* right-click tab menu: pin / close / close others / close all (pinned tabs survive) */
function _ctxClose(){ const m=$('ctxmenu'); if(m) m.remove(); document.removeEventListener('mousedown',_ctxOutside); }
function _ctxOutside(e){ const m=$('ctxmenu'); if(m && !m.contains(e.target)) _ctxClose(); }
window.docCtx=(ev,id)=>{ ev.preventDefault(); ev.stopPropagation();
  const d=_docs.find(x=>x.id===id); if(!d) return false; _ctxClose();
  const esc=id.replace(/\\/g,'\\\\').replace(/'/g,"\\'");
  const m=document.createElement('div'); m.id='ctxmenu'; m.className='ctxmenu';
  m.innerHTML=`<div class="ctxi" onclick="togglePin('${esc}')">${d.pinned?'📌 Unpin tab':'📌 Pin tab'}</div>
    <div class="ctxi" onclick="closeDoc('${esc}');_ctxHide()">✕ Close</div>
    <div class="ctxi" onclick="closeOthers('${esc}')">Close others</div>
    <div class="ctxi" onclick="closeAllDocs()">Close all</div>`;
  document.body.appendChild(m);
  const r=m.getBoundingClientRect();
  m.style.left=Math.min(ev.clientX, innerWidth-r.width-6)+'px';
  m.style.top=Math.min(ev.clientY, innerHeight-r.height-6)+'px';
  document.addEventListener('mousedown',_ctxOutside);
  return false;
};
window._ctxHide=_ctxClose;
window.togglePin=(id)=>{ const d=_docs.find(x=>x.id===id); if(d) d.pinned=!d.pinned; _ctxClose(); renderDocTabs(); };
window.closeOthers=(id)=>{ _ctxClose(); _docs=_docs.filter(d=>d.id===id||d.pinned); setActiveDoc(id); };
window.closeAllDocs=()=>{ _ctxClose(); _docs=_docs.filter(d=>d.pinned);
  if(_docs.length){ setActiveDoc(_docs[0].id); return; }
  _activeDoc=null; renderDocTabs(); const tb=$('tabs'); if(tb) tb.style.display='';
  if(typeof _charDispose==='function') _charDispose(); cur=null;
  $('pane').innerHTML='<div class="placeholder"><div class="big">🎮</div><div>No document open.<br>Pick a file or open a hub.</div></div>'; };
window.loadVehicle=async(id)=>{
  if(id==='') return;
  id=+id; let j; try{ j=await(await jget('/vehicle?id='+id)).json(); }catch(e){ return; }
  const a=j.resolved||{};
  const body=$('vehBody');
  const statsForm = j.stats ? `<h4>Select-screen stats <span style="color:var(--faint);font-size:11px">(UI bars 0..1 — не влияет на езду)</span></h4>`+
    ['acceleration','handling','durability','top_speed'].map(k=>`<div class="kv"><label>${k}</label><input type="number" step="0.01" min="0" max="1" id="vs_${k}" value="${j.stats[k]}"></div>`).join('')+
    `<button class="primary" onclick="saveVehStats()">Save stats</button>` : '<div class="readout">VehicleStats.dat row not found</div>';
  const assetRow=(label,rel)=> `<div>${label}: ${rel?`<a href="#" onclick="gotoRel('${rel.replace(/'/g,'')}');return false" style="color:var(--accent-h)">${rel.split('/').pop()}</a>`:'<span style="color:var(--faint)">— not in project</span>'}</div>`;
  // Some registry entries name a model the game data does not contain (USA: id 10 and 20).
  // That is a property of the game, not an error of the project: say so quietly.
  const noModel=!a.model && j.model;
  const modelRow=noModel ? `<div>Model: <span style="color:var(--muted)">${String(j.model).split('/').pop()} (not in the game data)</span></div>` : assetRow('Model', a.model);
  body.innerHTML=`<div style="display:flex;gap:18px;flex-wrap:wrap">
    <div style="flex:1;min-width:340px"><div id="vehView" style="height:340px"></div><div id="vehCtl" style="margin-top:6px"></div></div>
    <div style="flex:1;min-width:300px">
      <h4>${j.name} · ${j.class.name}</h4>
      ${statsForm}
      <h4>Assets</h4>
      <div class="readout" style="line-height:1.7">
        ${modelRow}
        ${assetRow('Shared textures', a.shared_textures)}
        ${assetRow('Animation', a.anim)}
        ${assetRow('Audio .eva', a.audio_eva)}
        ${assetRow('Audio .vbf', a.audio_vbf)}
        ${assetRow('Handling (Surfaces.inp)', a.surfaces)}
      </div>
      <h4 style="margin-bottom:4px">Animation & config</h4>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        ${a.driver_anp?`<button class="minib" onclick="vehDriverAnim('${base(a.driver_anp).replace(/\.anp$/i,'')}')">🎬 Driver animation</button>`:''}
        ${a.camera_inp?`<button class="minib" onclick="gotoRel('${a.camera_inp.replace(/'/g,'')}')">🎥 Camera (${j.camera_entry||'?'})</button>`:''}
        <button class="minib" onclick="vehSurfaces()">🛣 Surfaces friction</button>
      </div>
      <div id="vehCfg" style="margin-top:8px"></div>
      <p style="color:var(--muted);font-size:11.5px;margin-top:6px">Driving physics is hardcoded in EBOOT. Data levers: <b>Surfaces.inp</b> (per-surface friction, global) + <b>CameraEditor.inp</b> (chase cam per class). Vehicle-part .anp binds to runtime node indices → not previewable; the <b>driver</b> pose (Male1_${j.class.name}) is the playable animation.</p>
    </div></div>`;
  window._vehId=id; window._vehName=(j.name||'vehicle').replace(/[^a-zA-Z0-9_]/g,'');
  window._onVehBuilt=_vehControls; window._vehMeshes=[];
  if(a.model){ cur=a.model; load3d($('vehView')); loadVehTextures(a.model); }
  else if(noModel) $('vehView').innerHTML=`<div class="placeholder"><div style="color:var(--muted)">No model in the game data</div><div style="font-size:11.5px;color:var(--faint);margin-top:6px">The vehicle table names <code>${String(j.model).split('/').pop()}</code>, but the game ships no such file. The entry is unused; nothing is missing from the project.</div></div>`;
  else $('vehView').innerHTML='<div class="placeholder"><div>Model not found in project</div></div>';
};
// Vehicle damage preview (nothing is saved). The game keeps a 0..1 damage per part:
// 2-morph bodies (part flag 0x4000) blend toward the crushed shape (weight 1 - damage),
// other parts show the mesh group their 2-bit table names for each third of damage.
// The slider gives every part the same damage.
function _vehControls(meshes){
  const el=$('vehCtl'); if(!el) return; window._vehMeshes=meshes;
  const live=meshes.some(m=>m.userData.dmg || (m.userData.part!=null && !(m.userData.part&0x4000) && m.userData.states>1));
  el.innerHTML=live?`<div class="kv"><label>Damage</label><input type="range" min="0" max="1" step="0.05" value="0" oninput="vehDamage(this.value)" style="flex:1"><span id="vehDmgV" style="width:34px;text-align:right">0.00</span></div>
    <div style="color:var(--faint);font-size:11px">Same damage on every part, as the game applies it per part: crushed body and the mesh group each part's damage table selects. Nothing is saved.</div>`:'';
}
window.vehDamage=(v)=>{ v=+v; const o=$('vehDmgV'); if(o) o.textContent=v.toFixed(2);
  const band=Math.min(3,Math.floor(v*3));
  (window._vehMeshes||[]).forEach(m=>{ const u=m.userData;
    if(u.base&&u.dmg&&u.dmg.length===u.base.length){ const pa=m.geometry.getAttribute('position');
      for(let i=0;i<u.base.length;i++) pa.array[i]=u.base[i]+(u.dmg[i]-u.base[i])*v;
      pa.needsUpdate=true; m.geometry.computeVertexNormals(); m.geometry.computeBoundingBox(); m.geometry.computeBoundingSphere(); }
    if(u.states>1 && u.part!=null && !(u.part&0x4000)){ const g=(u.part>>(2*band))&3;
      u.vhide=(g>=u.states)?!u.isDefault:(u.state!==g); m.visible=!u.vhide; } }); };
async function loadVehTextures(modelRel){
  const body=$('vehBody'); if(!body) return;
  window._vehModelRel=modelRel;
  let j; try{ j=await(await fetch('/psppve-tex?rel='+encodeURIComponent(modelRel))).json(); }catch(e){ return; }
  if(j.error||!(j.textures||[]).length) return;
  const div=document.createElement('div');
  div.innerHTML=`<h4>Vehicle textures <span style="color:var(--faint);font-size:11px">${j.textures.length}</span></h4>
    <div class="tb-grid">`+j.textures.map((t,i)=>texCell({...t,index:i},'veh')).join('')+`</div>`;
  body.appendChild(div);
}
window.saveVehStats=async()=>{
  const stats={}; ['acceleration','handling','durability','top_speed'].forEach(k=>{ const el=$('vs_'+k); if(el) stats[k]=+el.value; });
  const r=await jpost('/vehicle/stats',{id:window._vehId,stats}); if(r.ok) toast('Vehicle stats saved ✓','ok');
};
/* play the vehicle's driver pose: reuse the char hub (driver anim is a 21-bone Male1_* clip on the player) */
window.vehDriverAnim=async(stem)=>{
  await openCharacters(); await new Promise(r=>setTimeout(r,150));
  const csel=$('charSel'); if(csel) csel.value='Agent';
  await loadCharacter('Agent'); await new Promise(r=>setTimeout(r,250));
  const fsel=$('charAnimFile');
  if(fsel && [...fsel.options].some(o=>o.value===stem)){ fsel.value=stem; await charLoadClips(); toast('Driver anim '+stem+' — pick a clip + ▶ Play','ok'); }
  else toast('Driver anim '+stem+' not found','err');
};
/* Surfaces.inp per-surface friction editor (global driving lever) */
window.vehSurfaces=async()=>{
  const cfg=$('vehCfg'); if(!cfg) return;
  let j; try{ j=await(await jget('/vehicle/surfaces')).json(); }catch(e){ return; }
  if(j.error){ cfg.innerHTML=`<div class="readout">${j.error}</div>`; return; }
  window._surfRows=j.rows;
  const keys=(j.rows[0]&&j.rows[0].fields||[]).map(f=>f[0]);
  let h=`<div class="readout">Per-surface friction (global; affects driving physics). Edit → Save → Build repacks.</div>
    <div style="max-height:46vh;overflow:auto"><table class="dt"><thead><tr><th>Surface</th>`+keys.map(k=>`<th>${k}</th>`).join('')+`</tr></thead><tbody>`;
  j.rows.forEach((r,ri)=>{ h+=`<tr><td><b>${r.name}</b></td>`+r.fields.map((f,fi)=>`<td><input type="number" step="0.01" data-r="${ri}" data-f="${fi}" value="${f[1]}" style="width:78px"></td>`).join('')+`</tr>`; });
  h+=`</tbody></table></div><button class="primary" style="margin-top:8px" onclick="saveSurfaces()">💾 Save Surfaces.inp</button>`;
  cfg.innerHTML=h;
};
window.saveSurfaces=async()=>{
  const rows=window._surfRows; if(!rows) return;
  document.querySelectorAll('#vehCfg input[data-r]').forEach(el=>{ rows[+el.dataset.r].fields[+el.dataset.f][1]=el.value; });
  const r=await jpost('/vehicle/surfaces',{rows}); toast(r.ok?'Surfaces saved ✓ — Build to repack':'Save failed', r.ok?'ok':'err');
};

/* ── Character hub (pick char → skinned + animated model + textures) ── */
let _char=null;   // {renderer,scene,camera,controls,mixer,clock,bones,grp,skelHelper,raf,loop}
window.openCharacters=async()=>{
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.remove('active'));
  _charDispose();
  let j; try{ j=await(await jget('/characters')).json(); }catch(e){ return; }
  const chars=j.characters||[];
  const opts=chars.map(c=>`<option value="${c.name}">${c.name}</option>`).join('');
  $('pane').innerHTML=`<h3>🧍 Character hub <span style="color:var(--muted);font-size:12px">${chars.length} characters · ${(j.anims||[]).length} anim files</span></h3>
    <div class="kv"><label>Character</label><select id="charSel" onchange="loadCharacter(this.value)" style="min-width:280px"><option value="">— pick a character —</option>${opts}</select></div>
    <div id="charBody" style="margin-top:10px"></div>`;
};
window.loadCharacter=async(name)=>{
  if(!name) return;
  _charDispose();
  let j; try{ j=await(await jget('/character?name='+encodeURIComponent(name))).json(); }catch(e){ return; }
  if(j.error){ $('charBody').innerHTML=`<div class="readout">${j.error}</div>`; return; }
  window._charName=name; window._charRel=j.rel;
  const anims=j.anims||[];
  const animOpts=anims.map(a=>`<option value="${a.name}">${a.exact?'★ ':''}${a.name} · ${a.clip_count} clip${a.clip_count!==1?'s':''}</option>`).join('');
  const lod=j.model_count>1?`<div class="kv"><label>LOD variant</label><select id="charLod" onchange="charSetLod(this.value)">${Array.from({length:j.model_count},(_,i)=>`<option value="${i}">model ${i}</option>`).join('')}</select></div>`:'';
  $('charBody').innerHTML=`<div style="display:flex;gap:18px;flex-wrap:wrap">
    <div style="flex:1;min-width:360px"><div id="charView" class="gl-wrap" style="height:380px;position:relative"><canvas id="cgl"></canvas><div class="gl-badge" id="charBadge">${name}</div></div>
      <label style="font-size:12px;color:var(--muted);display:flex;align-items:center;gap:14px;margin-top:4px"><span><input type="checkbox" id="charSkel" onchange="charToggleSkel(this.checked)"> show skeleton</span><span><input type="checkbox" id="charColl" onchange="charToggleColl(this.checked)"> collision rig</span></label></div>
    <div style="flex:1;min-width:300px">
      <h4>${name} <span style="color:var(--muted);font-size:12px">${j.bone_count} bones · ${j.model_count} model${j.model_count!==1?'s':''}</span></h4>
      ${lod}
      <h4 style="margin-bottom:4px">Animation</h4>
      <div class="kv"><label>File</label><select id="charAnimFile" onchange="charLoadClips()" style="min-width:230px">${animOpts||'<option value="">— none compatible —</option>'}</select></div>
      <div class="kv"><label>Clip</label><select id="charClip" onchange="charPlay()" style="min-width:230px"></select></div>
      <div class="kv"><label>Speed</label><input type="range" id="charSpeed" min="0.1" max="2" step="0.1" value="1" oninput="charSetSpeed(this.value);document.getElementById('charSpeedV').textContent=this.value"> <span id="charSpeedV">1</span>×</div>
      <div class="kv"><label></label>
        <button class="primary" id="charPlay" onclick="charPlay()">▶ Play</button>
        <button id="charLoopBtn" onclick="charToggleLoop()">⟳ Loop: off</button>
        <button id="charStop" onclick="charStop()">■ Stop</button></div>
      <div id="charTexWrap"></div>
      <p style="color:var(--muted);font-size:12px;margin-top:8px">${(j.settings&&j.settings.note)||''}</p>
    </div></div>`;
  await charBuild(name, 0);
  if(anims.length) charLoadClips();
  loadCharTextures(j.rel);
};

async function charBuild(name, model){
  let sk; try{ sk=await(await jget('/character/skin?name='+encodeURIComponent(name)+'&model='+model)).json(); }catch(e){ return; }
  if(sk.error){ $('charView').innerHTML=`<div class="readout">${sk.error}</div>`; return; }
  const wrap=$('charView'), cv=$('cgl');
  const W=wrap.clientWidth||720, H=wrap.clientHeight||380;
  const renderer=new THREE.WebGLRenderer({canvas:cv,antialias:true}); renderer.setSize(W,H,false);
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  const scene=new THREE.Scene(); scene.background=new THREE.Color(0x14161e);
  const camera=new THREE.PerspectiveCamera(50,W/H,0.01,100000);
  const controls=new OrbitControls(camera,cv);
  scene.add(new THREE.HemisphereLight(0xffffff,0x404048,1.5));
  const dl=new THREE.DirectionalLight(0xffffff,0.7); dl.position.set(2,4,3); scene.add(dl);
  // bones — PF mat is row-vector w/ translation at flat[12,13,14]; three.js fromArray
  // reads column-major => already the correct column-vector matrix (NO transpose; mirrors
  // Blender armature.py _mat = Matrix(rows).transposed(), which fromArray equals).
  const bones=[];
  sk.bones.forEach(b=>{ const bone=new THREE.Bone(); bone.name='b'+b.index;
    new THREE.Matrix4().fromArray(b.matrix_local).decompose(bone.position,bone.quaternion,bone.scale);
    bones.push(bone); });
  let root=null;
  sk.bones.forEach((b,i)=>{ if(b.parent_index>=0 && bones[b.parent_index]) bones[b.parent_index].add(bones[i]); else root=bones[i]; });
  const grp=new THREE.Group(); if(root) grp.add(root); scene.add(grp);
  grp.updateMatrixWorld(true);                 // bones now at bind world
  const skeleton=new THREE.Skeleton(bones);    // boneInverses computed from bind pose
  const loader=new THREE.TextureLoader();
  const ident=new THREE.Matrix4();
  const cmeshes=[];
  sk.submeshes.forEach(s=>{
    if(!s.positions.length) return;
    const g=new THREE.BufferGeometry();
    g.setAttribute('position',new THREE.Float32BufferAttribute(s.positions,3));
    g.setAttribute('uv',new THREE.Float32BufferAttribute(s.uvs,2));
    g.setAttribute('skinIndex',new THREE.Uint16BufferAttribute(s.skinIndex,4));
    g.setAttribute('skinWeight',new THREE.Float32BufferAttribute(s.skinWeight,4));
    g.setIndex(s.indices); g.computeVertexNormals();
    let mat;
    if(s.tex){ const tx=loader.load(s.tex); tx.flipY=false; tx.colorSpace=THREE.SRGBColorSpace; mat=new THREE.MeshBasicMaterial({map:tx,side:THREE.DoubleSide,alphaTest:0.5}); }   // alphaTest cuts out transparent texels (hair/glass)
    else mat=new THREE.MeshNormalMaterial({side:THREE.DoubleSide});
    if('skinning' in mat) mat.skinning=true;       // pre-r150 three.js compatibility
    const mesh=new THREE.SkinnedMesh(g,mat); grp.add(mesh); mesh.bind(skeleton, ident); cmeshes.push(mesh);
  });
  grp.updateMatrixWorld(true);
  // skeleton helper (hidden by default)
  const skelHelper=new THREE.SkeletonHelper(grp); skelHelper.visible=false; scene.add(skelHelper);
  // camera-fit on bind pose
  const box=new THREE.Box3().setFromObject(grp);
  const center=box.getCenter(new THREE.Vector3()), size=box.getSize(new THREE.Vector3());
  const md=Math.max(size.x,size.y,size.z)||1;
  camera.near=Math.max(md/2000,0.01); camera.far=md*80; camera.updateProjectionMatrix();
  camera.position.set(center.x+md*0.6,center.y+md*0.4,center.z+md*1.2);
  controls.target.copy(center); controls.update();
  viewerHud(wrap, cmeshes, {modes:['textured','mesh','wireframe','rig'],
    onRig:(on)=>{ skelHelper.visible = on ? true : !!($('charSkel')&&$('charSkel').checked); }});
  const mixer=new THREE.AnimationMixer(grp);
  const clock=new THREE.Clock();
  if(_char&&_char.resizeObs) _char.resizeObs.disconnect();
  const resizeObs=new ResizeObserver(()=>{ const w=wrap.clientWidth,h=wrap.clientHeight; if(w&&h){ renderer.setSize(w,h,false); camera.aspect=w/h; camera.updateProjectionMatrix(); }});
  resizeObs.observe(wrap);
  _char={renderer,scene,camera,controls,mixer,clock,bones,grp,skelHelper,resizeObs,action:null,loop:1,speed:1,name,model};
  window._char=_char; window._charModel=model;   // debug/introspection handle
  (function loop(){ if(!document.body.contains(cv)){ _charDispose(); return; }
    _char.raf=requestAnimationFrame(loop);
    mixer.update(clock.getDelta()*(_char.speed||1));
    controls.update(); renderer.render(scene,camera); })();
}
function _charDispose(){ if(!_char) return; try{ cancelAnimationFrame(_char.raf); }catch(e){}
  try{ _char.resizeObs.disconnect(); }catch(e){} try{ _char.renderer.dispose(); }catch(e){} _char=null; }

window.charLoadClips=async()=>{
  const file=$('charAnimFile')?.value; if(!file||!window._charName) return;
  let j; try{ j=await(await jget('/character/clips?name='+encodeURIComponent(window._charName)+'&file='+encodeURIComponent(file))).json(); }catch(e){ return; }
  const clips=(j.clips||[]).filter(c=>c.playable);
  const sel=$('charClip'); if(!sel) return;
  sel.innerHTML=clips.map(c=>`<option value="${c.index}">#${c.index} · ${c.channel_count}ch · ${c.duration_seconds.toFixed(1)}s</option>`).join('')||'<option value="">— no playable clips —</option>';
};
window.charPlay=async()=>{
  if(!_char) return;
  const file=$('charAnimFile')?.value, clip=$('charClip')?.value;
  if(!file||clip===''||clip==null){ toast('Pick an animation clip'); return; }
  let j; try{ j=await(await jget('/character/anim?name='+encodeURIComponent(window._charName)+'&file='+encodeURIComponent(file)+'&clip='+clip)).json(); }catch(e){ return; }
  if(j.error){ toast(j.error,'err'); return; }
  const tracks=[];
  j.tracks.forEach(t=>{ const bn='b'+t.bone_index;
    if(t.positions.length) tracks.push(new THREE.VectorKeyframeTrack(bn+'.position',t.times,t.positions));
    if(t.quaternions.length) tracks.push(new THREE.QuaternionKeyframeTrack(bn+'.quaternion',t.times,t.quaternions));
  });
  const clipObj=new THREE.AnimationClip(file+'#'+clip,j.duration_seconds||-1,tracks);
  _char.mixer.stopAllAction();
  const act=_char.mixer.clipAction(clipObj);
  act.reset(); act.setLoop(_char.loop?THREE.LoopRepeat:THREE.LoopOnce); act.clampWhenFinished=true; act.play();
  _char.action=act; _char.clock.getDelta();
  $('charBadge').textContent=window._charName+' · '+file+' #'+clip;
};
window.charStop=()=>{ if(_char&&_char.action){ _char.action.stop(); } };
window.charToggleLoop=()=>{ if(!_char) return; _char.loop=_char.loop?0:1;
  $('charLoopBtn').textContent='⟳ Loop: '+(_char.loop?'on':'off');
  if(_char.action) _char.action.setLoop(_char.loop?THREE.LoopRepeat:THREE.LoopOnce); };
window.charSetSpeed=(v)=>{ if(_char) _char.speed=+v; };
window.charToggleSkel=(on)=>{ if(_char&&_char.skelHelper) _char.skelHelper.visible=!!on; };
/* FullCharacter.pph: 10 shared per-bone box hit-volumes — each box rides its
   bound skeleton bone (so it spreads over the body + follows the animation) */
window.charToggleColl=async(on)=>{
  if(!_char) return;
  if(!_char.collBoxes){
    let j; try{ j=await(await jget('/charcollision')).json(); }catch(e){ return; }
    if(j.error){ toast(j.error,'err'); const cb=$('charColl'); if(cb) cb.checked=false; return; }
    _char.collBoxes=[];
    const mat=new THREE.MeshBasicMaterial({color:0xff5b6e,wireframe:true});
    (j.shapes||[]).forEach(s=>{ const b=_char.bones[s.bone_id]; if(!b) return; const h=s.half_extents;
      const g=new THREE.BoxGeometry(2*h[0]||0.01,2*h[1]||0.01,2*h[2]||0.01);
      const m=new THREE.Mesh(g,mat); b.add(m); _char.collBoxes.push(m); });   // parented to the bone
  }
  _char.collBoxes.forEach(m=>m.visible=!!on);
};
window.charSetLod=async(m)=>{ if(window._charName) await charBuild(window._charName,+m); charLoadClips(); };

async function loadCharTextures(rel){
  const wrap=$('charTexWrap'); if(!wrap) return;
  let j; try{ j=await(await jget('/character/textures?name='+encodeURIComponent(window._charName))).json(); }catch(e){ return; }
  const texs=j.textures||[];
  if(!texs.length) return;
  wrap.innerHTML=`<h4 style="margin-bottom:4px">Textures <span style="color:var(--faint);font-size:11px">${texs.length}</span></h4>
    <div class="tb-grid">`+texs.map(t=>texCell(t,'char')).join('')+`</div>`;
}
/* shared texture cell: thumbnail + metadata + export + replace */
function texCell(t,kind){
  const cap=`${t.width}×${t.height}`+(t.psm!=null?` · psm${t.psm}`:'')+(t.name?` · ${t.name}`:'');
  const key=t.matref!=null?('m'+t.matref):('i'+(t.index!=null?t.index:0));
  return `<div class="tb-cell">
    <a href="${t.png}" download="${(window._charName||window._vehName||'tex')}_${key}.png" title="Export PNG"><img src="${t.png}"></a>
    <div class="tb-cap">${cap}</div>
    <div style="display:flex;gap:4px;justify-content:center;margin-top:2px">
      <a class="minib" href="${t.png}" download="${(window._charName||window._vehName||'tex')}_${key}.png">⬇ PNG</a>
      <button class="minib" onclick="texReplacePick('${kind}',${t.matref!=null?t.matref:'null'},${t.index!=null?t.index:'null'})">⤒ Replace</button>
    </div></div>`;
}
window.texReplacePick=(kind,matref,index)=>{
  const inp=document.createElement('input'); inp.type='file'; inp.accept='image/*';
  inp.onchange=async()=>{ const f=inp.files[0]; if(!f) return;
    const fd=new FormData(); fd.append('file',f);
    let url;
    if(kind==='char') url='/character/texture/replace?name='+encodeURIComponent(window._charName)+'&matref='+matref+'&model='+(window._charModel||0);
    else url='/vehicle/texture/replace?rel='+encodeURIComponent(window._vehModelRel||'')+'&index='+index;
    showOverlay('Replacing texture');
    let r; try{ r=await fetch(url,{method:'POST',body:fd}); }catch(e){ overlayError('Server unreachable'); return; }
    if(!r.ok){ overlayError(await r.text()); return; }
    _modelCache={};   // model textures changed -> drop cached 3D decodes
    hideOverlay(); toast('Texture replaced ✓ — Restore reverts','ok');
    if(kind==='char'){ await charBuild(window._charName,window._charModel||0); loadCharTextures(window._charRel); }
    else loadVehicle(window._vehId);
  };
  inp.click();
};

/* ── Dialogue / localization editor (text + reference audio, per mission) ── */
let _dlg=null, _dlgLang='EN', _dlgLastN=null, _dlgAudio=null, _dlgRaf=0;
const _DLG_LANGS=['EN','FR','GE','IT','SP'];
window.openDialogue=async()=>{
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.remove('active'));
  let j; try{ j=await(await jget('/dialogue/missions')).json(); }catch(e){ $('pane').innerHTML='<h3>💬 Dialogue</h3><div class="readout">Server unreachable.</div>'; return; }
  const ms=j.missions||[];
  if(!ms.length){ $('pane').innerHTML=`<h3>💬 Dialogue</h3><div class="readout">No <b>Data/Text</b> found. Open a full game image (ISO/CSO) — text lives in <code>Data/Text</code> inside ALL.PAK, voice in <code>Data/Sounds/Speech</code>.</div>`; return; }
  const opts=ms.map(n=>`<option value="${n}">Mission M${n}</option>`).join('');
  const langOpts=_DLG_LANGS.map(l=>`<option value="${l}"${l===_dlgLang?' selected':''}>${l}</option>`).join('');
  $('pane').innerHTML=`<h3>💬 Dialogue editor <span style="color:var(--muted);font-size:12px">${ms.length} missions · EN/FR/GE/IT/SP</span></h3>
    <div class="kv"><label>Mission</label><select id="dlgSel" onchange="loadDialogue(this.value)" style="min-width:160px">${opts}</select>
      <label style="margin-left:14px">Language</label><select id="dlgLang" onchange="dlgSetLang(this.value)" style="min-width:70px">${langOpts}</select>
      <label style="margin-left:14px;font-size:12px;color:var(--muted)"><input type="checkbox" id="dlgOnly" checked onchange="dlgRender()"> dialogue lines only</label></div>
    <div id="dlgBody" style="margin-top:10px"><div class="readout">Loading…</div></div>`;
  const want=(_dlgLastN && ms.includes(_dlgLastN)) ? _dlgLastN : ms[0];   // restore last mission across tab switches
  const ds=$('dlgSel'); if(ds) ds.value=want;
  await loadDialogue(want);
};
window.dlgSetLang=(lg)=>{ _dlgLang=lg; dlgRender(); };
window.loadDialogue=async(n)=>{
  if(!n) return; n=+n; _dlgLastN=n;
  const sel=$('dlgSel'); if(sel) sel.value=n;
  let j; try{ j=await(await jget('/dialogue?n='+n)).json(); }catch(e){ return; }
  if(j.error){ $('dlgBody').innerHTML=`<div class="readout">${j.error}</div>`; return; }
  _dlg=j; dlgRender();
};
window.dlgRender=()=>{
  if(!_dlg) return;
  const body=$('dlgBody'), langs=_dlg.langs;
  if(!body) return;   // the dialogue tab was closed or switched while the mission loaded
  if(!langs.includes(_dlgLang)) _dlgLang=langs[0];
  const onlyD=$('dlgOnly')?.checked;
  const rows=_dlg.rows.filter(r=>!onlyD||r.is_dialogue);
  const audio=_dlg.audio||{}, bank=audio[_dlgLang]||[];
  const HL='background:var(--accent-dim);color:#cfe1ff';   // selected-language column emphasis
  let aud='';
  if(_dlg.has_speech && bank.length){
    aud=`<details open style="margin-bottom:10px"><summary style="cursor:pointer;color:var(--muted)">🔊 Voice bank <b style="color:#cfe1ff">${_dlgLang}</b> — ${bank.length} samples bound to this mission (click a row for waveform, ▶ to play)</summary>
      <div style="max-height:170px;overflow:auto;margin-top:6px;display:flex;flex-direction:column;gap:2px">`+
      bank.map(s=>`<div class="dlg-srow" data-si="${s.sample_index}" onclick="dlgSelectSample(${s.sample_index})" style="display:flex;gap:8px;align-items:center;font-size:12px;cursor:pointer;padding:2px 4px;border-radius:5px">
        <button class="minib" onclick="event.stopPropagation();dlgPlay(${s.sample_index})">▶</button>
        <b style="min-width:84px">${s.speaker||'?'}</b><span style="color:var(--muted)">${s.name}</span>
        <span style="margin-left:auto;color:var(--faint)">${s.duration_s}s</span></div>`).join('')+`</div></details>
      <div id="dlgWavePanel" style="display:none;margin-bottom:10px;background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:10px">
        <div id="dlgWaveInfo" style="font-size:12px;margin-bottom:6px"></div>
        <div style="position:relative">
          <canvas id="dlgWave" width="780" height="90" style="width:100%;height:90px;background:var(--bg);border-radius:6px;display:block"></canvas>
          <div id="dlgPlayhead" style="position:absolute;top:0;left:0;width:2px;height:100%;background:#ff453a;box-shadow:0 0 5px #ff453a;display:none;pointer-events:none"></div>
        </div>
        <div id="dlgWaveText" style="font-size:12px;color:var(--muted);margin-top:6px"></div>
      </div>`;
  } else if(_dlg.has_speech){
    aud=`<div class="readout">No voice samples for <b>${_dlgLang}</b> in M${_dlg.n} (try another language).</div>`;
  }
  let h=aud+`<div class="readout">Active language: <b style="color:#cfe1ff">${_dlgLang}</b>. Edit a cell → <b>Save ${_dlgLang}</b> writes M${_dlg.n}_${_dlgLang}.dat (byte-safe). Voice + in-game order are engine-compiled → reference. <b>${rows.length}</b>/${_dlg.count} rows.</div>`;
  h+=`<div style="margin:6px 0"><button class="minib primary" onclick="dlgSave('${_dlgLang}')">💾 Save ${_dlgLang}</button> `+langs.filter(l=>l!==_dlgLang).map(lg=>`<button class="minib" onclick="dlgSave('${lg}')">💾 ${lg}</button>`).join(' ')+`</div>`;
  h+=`<div style="max-height:52vh;overflow:auto"><table class="dt"><thead><tr><th>#</th>`+langs.map(lg=>`<th style="${lg===_dlgLang?HL:''}">${lg}</th>`).join('')+`</tr></thead><tbody>`;
  rows.forEach(r=>{ h+=`<tr><td class="ri">${r.index}</td>`+langs.map(lg=>`<td style="${lg===_dlgLang?HL:''}"><input value="${(r.text[lg]||'').replace(/"/g,'&quot;')}" data-i="${r.index}" data-l="${lg}" oninput="dlgEdit(this)" style="width:100%;min-width:150px"></td>`).join('')+`</tr>`; });
  h+=`</tbody></table></div>`;
  body.innerHTML=h;
};
window.dlgEdit=(el)=>{ const i=+el.dataset.i, lg=el.dataset.l; const row=_dlg.rows.find(r=>r.index===i); if(row) row.text[lg]=el.value; };
window.dlgSave=async(lg)=>{
  if(!_dlg) return;
  const strings=_dlg.rows.map(r=>r.text[lg]!=null?r.text[lg]:'');
  showOverlay('Saving '+lg);
  let r; try{ r=await jpost('/dialogue/save',{n:_dlg.n,lang:lg,strings}); }catch(e){ overlayError('Server unreachable'); return; }
  hideOverlay();
  toast(r.ok?('Saved '+lg+' ✓ — Build to repack into ISO'):'Save failed', r.ok?'ok':'err');
};
window.dlgPlay=(sample)=>{ const lg=_dlgLang||_dlg.langs[0]||'EN';
  dlgSelectSample(sample);
  if(_dlgAudio){ try{ _dlgAudio.pause(); }catch(e){} }
  cancelAnimationFrame(_dlgRaf);
  const a=new Audio('/dialogue/audio?n='+_dlg.n+'&lang='+lg+'&sample='+sample); _dlgAudio=a;
  const ph=()=>$('dlgPlayhead');
  const tick=()=>{ const p=ph(); if(!p||_dlgAudio!==a) return; if(a.duration) p.style.left=(a.currentTime/a.duration*100)+'%'; _dlgRaf=requestAnimationFrame(tick); };
  a.onplay=()=>{ const p=ph(); if(p) p.style.display=''; cancelAnimationFrame(_dlgRaf); tick(); };
  a.onended=a.onpause=()=>{ const p=ph(); if(p) p.style.display='none'; cancelAnimationFrame(_dlgRaf); };
  a.play().catch(()=>toast('audio decode failed','err')); };
// select a voice sample -> show its waveform + metadata + (best-effort) related text
window.dlgSelectSample=async(si)=>{
  if(!_dlg) return;
  const bank=(_dlg.audio&&_dlg.audio[_dlgLang])||[];
  const s=bank.find(x=>x.sample_index===si); if(!s) return;
  document.querySelectorAll('#dlgBody .dlg-srow').forEach(r=>r.style.background=(+r.dataset.si===si)?'var(--accent-dim)':'');
  const panel=$('dlgWavePanel'); if(panel) panel.style.display='';
  const info=$('dlgWaveInfo'); if(info) info.innerHTML=`🔊 <b style="color:#cfe1ff">${s.speaker||'?'}</b> · <span style="color:var(--muted)">${s.name}</span> · ${s.rate||'?'}Hz · ${s.duration_s}s`;
  // related subtitle: the engine compiles the line<->voice link at runtime (not stored
  // in the files), so we surface the speaker match. Best-effort: rows whose text mentions
  // the speaker, else a note.
  const txt=$('dlgWaveText');
  if(txt){
    const sp=(s.speaker||'').toLowerCase();
    const hit=sp ? _dlg.rows.filter(r=>r.is_dialogue && (r.text[_dlgLang]||'').toLowerCase().includes(sp)).slice(0,3) : [];
    txt.innerHTML = hit.length
      ? '💬 lines mentioning <b>'+s.speaker+'</b>: '+hit.map(r=>`<span title="row ${r.index}">“${(r.text[_dlgLang]||'').slice(0,60)}”</span>`).join(' · ')
      : '<span style="color:var(--faint)">Subtitle↔voice binding is engine-compiled (not in the files); speaker = <b style="color:#8b93a4">'+(s.speaker||'?')+'</b>. Edit lines in the table below.</span>';
  }
  const c=$('dlgWave'); if(!c) return;
  try{
    const buf=await (await fetch('/dialogue/audio?n='+_dlg.n+'&lang='+_dlgLang+'&sample='+si)).arrayBuffer();
    const AC=window.AudioContext||window.webkitAudioContext; const ac=new AC();
    const ab=await ac.decodeAudioData(buf); _drawWave(c, ab.getChannelData(0)); ac.close();
  }catch(e){ const g=c.getContext('2d'); g.clearRect(0,0,c.width,c.height); g.fillStyle='#5c6373'; g.font='12px sans-serif'; g.fillText('waveform decode failed',10,46); }
};
function _drawWave(c, data){
  const g=c.getContext('2d'), W=c.width, H=c.height;
  g.fillStyle='#0f1115'; g.fillRect(0,0,W,H);
  g.strokeStyle='#2b313d'; g.beginPath(); g.moveTo(0,H/2); g.lineTo(W,H/2); g.stroke();
  const step=Math.max(1,Math.floor(data.length/W)); g.strokeStyle='#5a9bff'; g.lineWidth=1; g.beginPath();
  for(let x=0;x<W;x++){ let mn=1,mx=-1; const o=x*step;
    for(let i=0;i<step;i++){ const v=data[o+i]; if(v<mn)mn=v; if(v>mx)mx=v; }
    if(mn>mx){ mn=mx=0; }
    g.moveTo(x+0.5,(1-(mx*0.95+1)/2)*H); g.lineTo(x+0.5,(1-(mn*0.95+1)/2)*H); }
  g.stroke();
}

/* ── .fnt font viewer + TTF/OTF replace ──────────────── */
async function loadFont(p){
  let j; try{ j=await(await jget('/fnt?rel='+encodeURIComponent(cur))).json(); }catch(e){ return; }
  if(j.error){ p.innerHTML=`<h3>${base(cur)}</h3><div class="placeholder"><div>${j.error}</div></div>`; return; }
  p.innerHTML=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${j.glyph_count} glyphs · atlas ${j.width}×${j.height} · line ${j.line_height}px</span></h3>
    <img class="tex-prev" src="${j.atlas}" style="background:#111">
    <div style="margin-top:14px"><b>Replace with TTF/OTF</b> — rasterized into the same glyph cells (ASCII codes), in-place.</div>
    <div class="field" style="margin-top:6px"><input type="file" id="fntf" accept=".ttf,.otf"><button class="primary" onclick="replaceFont()">Replace font</button></div>
    <p style="color:var(--muted);font-size:12px;margin-top:8px">⚠ Keeps the original atlas size + charmap. Non-ASCII / symbol glyphs (e.g. PSP buttons) are left blank. Restore reverts.</p>`;
}
window.replaceFont=async()=>{
  const f=$('fntf').files[0]; if(!f){ toast('Choose a .ttf/.otf first'); return; }
  const fd=new FormData(); fd.append('file',f);
  showOverlay('Rasterizing '+f.name+' into atlas');
  let r; try{ r=await fetch('/fnt/replace?rel='+encodeURIComponent(cur),{method:'POST',body:fd}); }
  catch(e){ overlayError('Server unreachable'); return; }
  if(!r.ok){ overlayError(await r.text()); return; }
  hideOverlay(); toast('Font replaced ✓','ok'); loadFont($('pane'));
};

/* ── .stf archive browser (overrides ALL.PAK) ────────── */
async function loadStf(p){
  let j; try{ j=await(await jget('/stf/list?rel='+encodeURIComponent(cur))).json(); }catch(e){ return; }
  const files=j.files||[];
  let h=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${files.length} files · gzip(FuTS)</span></h3>`;
  h+=`<div class="readout">⚠ This bundle is mounted <b>over</b> ALL.PAK at runtime — the level's real assets live here, not in the loose PAK files. Extract to browse & edit them with the normal tabs.</div>`;
  h+=`<button class="primary" onclick="mountStf()">📦 Extract & browse in tree</button>`;
  h+=`<div style="margin-top:12px;max-height:55vh;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:6px">`;
  files.forEach(f=>{ h+=`<div class="row file" style="cursor:default"><span class="dot ${dotClass(f.name)}"></span><span class="nm">${f.name}</span><span style="color:var(--faint);margin-left:auto;font-size:11px">${f.size} B</span></div>`; });
  h+=`</div>`;
  p.innerHTML=h;
}
window.mountStf=async()=>{
  showOverlay('Extracting '+base(cur));
  $('ovMsg').textContent='Inflating gzip + writing files…';
  let r; try{ r=await fetch('/stf/mount',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rel:cur})}); }
  catch(e){ overlayError('Server unreachable'); return; }
  if(!r.ok){ overlayError(await r.text()); return; }
  const j=await r.json();
  hideOverlay(); await loadTree();
  toast('Extracted '+j.count+' files → open “'+base(cur)+MOUNT_SUFFIX_JS+'” in the tree','ok');
};

/* ── .dat table editor (VehicleStats / Results) ──────── */
async function loadData(p){
  const r=await fetch('/dat?rel='+encodeURIComponent(cur));
  if(!r.ok){   // not a known stat-table
    try{ const t=await(await jget('/textfile?rel='+encodeURIComponent(cur))).json(); const s=t.text||'';
      const printable=(s.match(/[\x09\x0a\x0d\x20-\x7e]/g)||[]).length;
      if(s.length && printable/s.length>0.92) return loadText(p);   // ASCII manifest (Common*.dat) -> text editor
    }catch(e){}
    return loadTextDat(p);   // else localization string table
  }
  const j=await r.json();
  let h=`<h3>${base(cur)}</h3>`;
  if(j.note) h+=`<div class="readout">${j.note}</div>`;
  if(j.kind==='records'){
    const step=j.step||'any', lo=j.range?j.range[0]:'', hi=j.range?j.range[1]:'';
    const types=j.types||j.fields.map(()=>'num');
    h+=`<table class="dt"><thead><tr><th>#</th>${j.fields.map(f=>`<th>${f}</th>`).join('')}</tr></thead><tbody>`;
    j.rows.forEach((row,i)=>{
      h+=`<tr><td class="ri">${i}</td>${row.map((v,c)=>{
        if(types[c]==='str'){ const ev=(''+v).replace(/&/g,'&amp;').replace(/"/g,'&quot;'); return `<td><input type="text" maxlength="8" data-t="str" data-r="${i}" data-c="${c}" value="${ev}"></td>`; }
        return `<td><input type="number" step="${step}" ${lo!==''?`min="${lo}" max="${hi}"`:''} data-t="num" data-r="${i}" data-c="${c}" value="${v}"></td>`;
      }).join('')}</tr>`;
    });
    h+=`</tbody></table><button class="primary" style="margin-top:12px" onclick="saveData('records')">Save .dat</button>`;
  } else { // columns
    const n=Math.max(...j.cols.map(c=>c.values.length));
    h+=`<table class="dt"><thead><tr><th>#</th>${j.cols.map(c=>`<th>${c.name}</th>`).join('')}</tr></thead><tbody>`;
    for(let i=0;i<n;i++){
      h+=`<tr><td class="ri">${i}</td>${j.cols.map((c,ci)=>`<td><input type="number" step="1" data-col="${ci}" data-row="${i}" value="${c.values[i]??0}"></td>`).join('')}</tr>`;
    }
    h+=`</tbody></table><button class="primary" style="margin-top:12px" onclick="saveData('columns')">Save .dat</button>`;
  }
  window._datKind=j.kind; window._datCols=j.kind==='columns'?j.cols.length:0;
  p.innerHTML=h;
}
window.saveData=async(kind)=>{
  if(kind==='records'){
    const rowsMap={};
    document.querySelectorAll('#pane input[data-r]').forEach(inp=>{
      const r=+inp.dataset.r,c=+inp.dataset.c; (rowsMap[r]=rowsMap[r]||[])[c]=inp.dataset.t==='str'?inp.value:+inp.value;
    });
    const rows=Object.keys(rowsMap).sort((a,b)=>a-b).map(k=>rowsMap[k]);
    const res=await jpost('/dat/save',{rel:cur,rows}); if(res.ok) toast('Saved .dat ✓','ok');
  } else {
    const cols=[];
    for(let ci=0;ci<window._datCols;ci++){
      const col=[];
      document.querySelectorAll(`#pane input[data-col="${ci}"]`).forEach(inp=>{ col[+inp.dataset.row]=+inp.value; });
      cols.push(col);
    }
    const res=await jpost('/dat/save',{rel:cur,cols}); if(res.ok) toast('Saved .dat ✓','ok');
  }
};

/* ── localization string tables (Data/Text/*.dat) ───── */
async function loadTextDat(p){
  let j; try{ const r=await fetch('/textdat?rel='+encodeURIComponent(cur)); if(!r.ok){ p.innerHTML=`<h3>${base(cur)}</h3><div class="readout">No table/text editor for this .dat — open the <b>Hex</b> tab.</div>`; return; } j=await r.json(); }catch(e){ return; }
  const strs=j.strings||[]; window._td=strs;
  let h=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${strs.length} strings · localization</span></h3>
    <div class="readout">Latin-1 text; PSP glyph bytes (¥ button, ± Memory Stick) preserved. String count matches across languages → translate id-for-id.</div>
    <div style="max-height:62vh;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:6px">`;
  strs.forEach((s,i)=>{ h+=`<div class="kv"><label style="width:46px;color:var(--faint)">#${i}</label><input data-i="${i}" value="${(''+s).replace(/&/g,'&amp;').replace(/"/g,'&quot;')}" style="flex:1;min-width:320px"></div>`; });
  h+=`</div><button class="primary" style="margin-top:10px" onclick="saveTextDat()">Save strings</button>`;
  p.innerHTML=h;
}
window.saveTextDat=async()=>{
  const strs=(window._td||[]).slice();
  document.querySelectorAll('#pane input[data-i]').forEach(inp=>{ strs[+inp.dataset.i]=inp.value; });
  const r=await jpost('/textdat/save',{rel:cur,strings:strs}); if(r.ok) toast('Strings saved ✓','ok');
};

let _texBust=0;
async function loadTex(p){
  const u='/file?rel='+encodeURIComponent(cur);
  const ub=u+'&b='+_texBust;   // cache-bust the preview so a Replace shows immediately
  const e=ext(cur);
  if(e==='pspp3d'||e==='psppve'){ return loadEmbeddedTex(p); }   // model -> embedded-texture atlas gallery
  if(e==='png'||e==='jpg'||e==='jpeg'){    // already a standard image — just view + download
    p.innerHTML=`<h3>${base(cur)}</h3><img class="tex-prev" src="${ub}">
      <div style="margin-top:14px"><a class="btn-link" href="${u}" download="${base(cur)}">⬇ Download</a>
      <span style="color:var(--faint)">|</span>
      <input type="file" id="anyf"><button onclick="uploadAny()">Replace file</button></div>`;
    return;
  }
  let info=null; try{ info=await(await fetch('/tex-info?rel='+encodeURIComponent(cur))).json(); }catch(e){}
  let meta='';
  if(info && !info.error){
    const pal = info.indexed ? ` · palette ${info.palette_format_name} (${info.colors} colors)` : '';
    meta=`<div class="readout" style="margin:10px 0">📐 <b>${info.width} × ${info.height}</b> px · format <b>${info.format_name}</b>${pal}${info.bufw!==info.width?` · buffer width ${info.bufw}`:''}</div>`;
  }
  const png=base(cur).replace(/\.[^.]+$/,'')+'.png';
  p.innerHTML=`<h3>${base(cur)}</h3>
    ${meta}
    <img class="tex-prev" src="${ub}">
    <div style="margin-top:14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap">
      <a class="btn-link" href="${u}" download="${png}">⬇ Export original PNG</a>
      <span style="color:var(--faint)">|</span>
      <input type="file" id="texf" accept="image/png"><button onclick="texReplace()">Replace with PNG</button>
    </div>
    <p style="color:var(--muted);font-size:12px;margin-top:10px">Edit the exported PNG (keep the same ${info?info.width+'×'+info.height:''} size), then Replace.</p>`;
}

async function loadAudio(p){
  const e=ext(cur), u='/audio?rel='+encodeURIComponent(cur);
  if(e==='vdb'){ p.innerHTML=`<h3>${base(cur)}</h3><div class="placeholder"><div>This is raw sample data.<br>Select the matching <b>.VIB</b> file to list and play its sounds.</div></div>`; return; }
  if(e==='vbf'){ p.innerHTML=`<h3>${base(cur)}</h3><div class="placeholder"><div>Raw engine-audio waveform data.<br>Select the matching <b>.eva</b> file to list and play its samples.</div></div>`; return; }
  if(e==='eva'){
    let j; try{ j=await(await jget('/eva?rel='+encodeURIComponent(cur))).json(); }catch(err){ return; }
    const list=j.samples||[];
    let h=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${list.length} engine samples</span></h3>`;
    h+=`<audio id="aud" controls style="width:100%;margin:6px 0 12px"></audio>`;
    h+=`<div style="display:flex;flex-direction:column;gap:1px">`;
    list.forEach(s=>{ h+=`<div class="row file" onclick="playEva(${s.index},this)"><span class="dot audio"></span><span class="nm">sample ${s.index}</span><span style="color:var(--faint);font-size:11px;margin-left:auto">${s.rate}Hz · ${s.size}B</span></div>`; });
    h+=`</div>`; p.innerHTML=h; return;
  }
  if(e==='vib'){
    let j; try{ j=await(await jget(u)).json(); }catch(err){ return; }
    const list=(j.samples||[]);
    let h=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${list.length} samples</span></h3>`;
    h+=`<audio id="aud" controls style="width:100%;margin:6px 0 12px"></audio>`;
    h+=`<div style="display:flex;flex-direction:column;gap:1px">`;
    list.forEach(s=>{ h+=`<div class="row file" onclick="playSample(${s.index},this)"><span class="dot audio"></span><span class="nm">${s.name||('sample '+s.index)}</span><span style="color:var(--faint);font-size:11px;margin-left:auto">${s.rate}Hz</span></div>`; });
    h+=`</div>`; p.innerHTML=h; return;
  }
  // single stream: .vag / .at3
  p.innerHTML=`<h3>${base(cur)}</h3>
    <audio controls autoplay style="width:100%" src="${u}" onerror="document.getElementById('audErr').style.display='block'"></audio>
    <p id="audErr" style="display:none;color:#ffb3ae;font-size:12px;margin-top:8px">Could not decode (for .at3 ffmpeg must be available — set PF_FFMPEG, or place ffmpeg.exe in the ffmpeg/ folder).</p>
    <p style="color:var(--muted);font-size:12px;margin-top:8px">Decoded to WAV on the fly. <a href="${u}" download="${base(cur)}.wav" style="color:var(--accent-h)">Download WAV</a></p>`;
}
window.playSample=(i,row)=>{ const a=$('aud'); if(a){ a.src='/audio?rel='+encodeURIComponent(cur)+'&index='+i; a.play(); }
  document.querySelectorAll('#pane .row.sel').forEach(r=>r.classList.remove('sel')); if(row) row.classList.add('sel'); };
window.playEva=(i,row)=>{ const a=$('aud'); if(a){ a.src='/eva/wav?rel='+encodeURIComponent(cur)+'&index='+i; a.play(); }
  document.querySelectorAll('#pane .row.sel').forEach(r=>r.classList.remove('sel')); if(row) row.classList.add('sel'); };

function esc(s){ return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])); }
function hexDump(bytes){
  const rows=[];
  for(let off=0; off<bytes.length; off+=16){
    let hex='', asc='';
    for(let i=0;i<16;i++){
      if(off+i<bytes.length){ const b=bytes[off+i];
        hex+=b.toString(16).padStart(2,'0')+' '; asc+=(b>=32&&b<127)?String.fromCharCode(b):'.'; }
      else { hex+='   '; asc+=' '; }
      if(i===7) hex+=' ';
    }
    rows.push(`<span class="ho">${off.toString(16).padStart(8,'0')}</span>  ${hex} <span class="ha">${esc(asc)}</span>`);
  }
  return rows.join('\n');
}
async function loadHex(p){
  const buf=await(await jget('/file?rel='+encodeURIComponent(cur))).arrayBuffer();
  const all=new Uint8Array(buf); const N=Math.min(all.length,8192);
  p.innerHTML=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${all.length} bytes${N<all.length?' · showing first '+N:''}</span></h3>
    <pre class="hex">${hexDump(all.subarray(0,N))}</pre>
    <div class="field" style="margin-top:12px"><input type="file" id="anyf"><button onclick="uploadAny()">Replace file</button></div>`;
}

/* ── Weapon hub ──────────────────────────────────────── */
window.openWeapons=async()=>{
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.remove('active'));
  let j; try{ j=await(await jget('/weapons')).json(); }catch(e){ $('pane').innerHTML='<h3>🔫 Weapons</h3><div class="readout">Server unreachable.</div>'; return; }
  const ws=j.weapons||[];
  if(!ws.length){ $('pane').innerHTML='<h3>🔫 Weapons</h3><div class="readout">No <b>Data/Weapons/weapons.inp</b> in this project. Open a full game image.</div>'; return; }
  window._wpnGunflash=j.gunflash||[];
  const opts=ws.map(w=>`<option value="${w.name}">${w.name}${w.model?'':' (no model)'}</option>`).join('');
  $('pane').innerHTML=`<h3>🔫 Weapon hub <span style="color:var(--muted);font-size:12px">${ws.length} weapons</span></h3>
    <div class="kv"><label>Weapon</label><select id="wpnSel" onchange="loadWeapon(this.value)" style="min-width:260px"><option value="">— pick a weapon —</option>${opts}</select></div>
    <div id="wpnBody" style="margin-top:10px"></div>`;
};
window.loadWeapon=async(name)=>{
  if(!name) return;
  let j; try{ j=await(await jget('/weapon?name='+encodeURIComponent(name))).json(); }catch(e){ return; }
  if(j.error){ $('wpnBody').innerHTML=`<div class="readout">${j.error}</div>`; return; }
  window._wpnName=name; window._wpnModel=j.model||null; window._wpnFlash=j.gunflash||null;
  const help=j.help||{};
  const modelVal=(dict=>dict.Model||'?')(Object.fromEntries((j.pairs||[]).map(p=>[p[0],p[1]])));
  const rows=(j.pairs||[]).map((kv,i)=>`<div class="kv"><label title="${help[kv[0]]||''}" style="width:150px">${kv[0]}</label><input id="wp_${i}" data-k="${kv[0]}" value="${(''+(kv[1]==null?'':kv[1])).replace(/"/g,'&quot;')}" style="width:150px">${help[kv[0]]?`<span style="color:var(--faint);font-size:11px;margin-left:6px">${help[kv[0]]}</span>`:''}</div>`).join('');
  const flashOpts=(window._wpnGunflash||[]).map(f=>`<option value="${f}"${f===j.gunflash?' selected':''}>${f.split('/').pop()}</option>`).join('');
  $('wpnBody').innerHTML=`<div style="display:flex;gap:18px;flex-wrap:wrap">
    <div style="flex:1;min-width:340px">
      <div id="wpnView" style="height:300px"></div>
      <div style="display:flex;gap:6px;margin-top:6px;flex-wrap:wrap;align-items:center">
        <button class="minib" onclick="wpnShow('model')">🔫 Weapon</button>
        <button class="minib primary" onclick="wpnShow('flash')">🔥 Fire (muzzle flash)</button>
        <select id="wpnFlashSel" style="min-width:170px">${flashOpts||'<option value="">no GunFlash</option>'}</select>
        <span style="color:var(--faint);font-size:11px;margin-left:4px">rotate:</span>
        <button class="minib" onclick="rot3d('x')" title="rotate 90° X (view only)">⟲X</button>
        <button class="minib" onclick="rot3d('y')" title="rotate 90° Y">⟲Y</button>
        <button class="minib" onclick="rot3d('z')" title="rotate 90° Z">⟲Z</button>
      </div>
    </div>
    <div style="flex:1;min-width:300px">
      <h4>${name} <span style="color:var(--faint);font-size:11px">params · weapons.inp</span></h4>
      ${rows||'<div class="readout">no params</div>'}
      <button class="primary" style="margin-top:8px" onclick="saveWeapon()">💾 Save params</button>
      <p style="color:var(--muted);font-size:11.5px;margin-top:6px">Model <code>${modelVal}</code> → <code>.pspp3d</code>. Keep .inp suffixes (<code>50.0f</code>/<code>true</code>). MuzzleFlash = GunFlash index. Restore reverts.</p>
    </div></div>`;
  if(j.model){ window._orientRot=_wpnRot(name); cur=j.model; load3d($('wpnView')); }
  else $('wpnView').innerHTML='<div class="readout" style="height:300px;display:flex;align-items:center;justify-content:center">Weapon model not found in project.</div>';
};
window.wpnShow=(what)=>{
  const v=$('wpnView'); if(!v) return;
  if(what==='flash'){ const f=$('wpnFlashSel')?.value||window._wpnFlash; if(!f){ toast('No GunFlash for this weapon'); return; } window._orientRot=_wpnRot(window._wpnName); cur=f; load3d(v); }
  else { if(!window._wpnModel){ toast('No weapon model'); return; } window._orientRot=_wpnRot(window._wpnName); cur=window._wpnModel; load3d(v); }
};
// all weapon viewmodels are modelled barrel-along-Z (verified) -> a single default
// rotation lays every gun horizontal. User can fine-tune roll with the buttons; saved per weapon.
const _WPN_DEFROT={x:0,y:Math.PI/2,z:0};
function _wpnRot(name){ try{ const m=JSON.parse(localStorage.getItem('pf_wpnrot2')||'{}'); return m[name]||_WPN_DEFROT; }catch(e){ return _WPN_DEFROT; } }
window.rot3d=(ax)=>{ const g=window._view3dGrp; if(!g) return;
  g.rotation[ax]+=Math.PI/2;                                   // viewer-only (render loop reflects)
  if(window._wpnName){ try{ const m=JSON.parse(localStorage.getItem('pf_wpnrot2')||'{}');   // remember per weapon
    m[window._wpnName]={x:g.rotation.x,y:g.rotation.y,z:g.rotation.z}; localStorage.setItem('pf_wpnrot2',JSON.stringify(m)); }catch(e){} } };
window.saveWeapon=async()=>{
  if(!window._wpnName) return;
  const pairs=[...document.querySelectorAll('#wpnBody input[data-k]')].map(el=>[el.dataset.k, el.value]);
  let r; try{ r=await jpost('/weapon/save',{name:window._wpnName,pairs}); }catch(e){ toast('Server unreachable','err'); return; }
  toast(r.ok?'Weapon saved ✓ — Build to repack':'Save failed', r.ok?'ok':'err');
};

/* ── Mission hub (scene hierarchy) ───────────────────── */
window.openMissions=async()=>{
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.remove('active'));
  let j; try{ j=await(await jget('/mission/list')).json(); }catch(e){ $('pane').innerHTML='<h3>🗺 Missions</h3><div class="readout">Server unreachable.</div>'; return; }
  const cities=j.cities||[];
  if(!cities.length){ $('pane').innerHTML='<h3>🗺 Missions</h3><div class="readout">No <b>Data/Missions.inp</b> in this project. Open a full game image.</div>'; return; }
  const cityOpts=cities.map((c,i)=>`<option value="${c}">${i}: ${c}</option>`).join('');
  const modeOpts=(j.modes||['Mission']).map(m=>`<option>${m}</option>`).join('');
  $('pane').innerHTML=`<h3>🗺 Mission hub <span style="color:var(--muted);font-size:12px">${cities.length} missions · 3 modes</span></h3>
    <div class="kv"><label>Mission</label><select id="msCity" onchange="loadMission()" style="min-width:200px">${cityOpts}</select>
      <label style="margin-left:12px">Mode</label><select id="msMode" onchange="loadMission()">${modeOpts}</select></div>
    <div id="msBody" style="margin-top:10px"></div>`;
  loadMission();
};
window.loadMission=async()=>{
  const city=$('msCity')?.value, mode=$('msMode')?.value||'Mission'; if(!city) return;
  $('msBody').innerHTML=`<div class="readout">Loading ${city} / ${mode}…</div>`;
  let j; try{ j=await(await jget('/mission?city='+encodeURIComponent(city)+'&mode='+encodeURIComponent(mode))).json(); }catch(e){ return; }
  if(j.error){ $('msBody').innerHTML=`<div class="readout">${j.error} (this city may not have a ${mode} mode)</div>`; return; }
  const sc=j.scene||{}; window._msScene=sc; window._msLand=j.land||null; window._msName=city+' · '+mode;
  const role=v=>v.is_player?'<span style="color:#4aa9ff">●player</span>':v.is_cop?'<span style="color:#52e36a">●cop</span>':((v.role_bits&2)?'<span style="color:#f5a623">●target</span>':'');
  const pos=p=>p?`<span style="color:var(--faint)">(${p[0].toFixed(0)},${p[1].toFixed(0)},${p[2].toFixed(0)})</span>`:'';
  const cat=(title,items,render,open)=>{ if(!items||!items.length) return ''; const sl=items.slice(0,400);
    return `<details ${open?'open':''} style="margin:3px 0"><summary style="cursor:pointer"><b>${title}</b> <span style="color:var(--faint)">${items.length}</span></summary>
      <div style="max-height:230px;overflow:auto;margin:4px 0 8px 14px;font-size:12px;display:flex;flex-direction:column;gap:1px">`+sl.map(render).join('')+(items.length>400?`<div style="color:var(--faint)">…+${items.length-400}</div>`:'')+`</div></details>`; };
  let h=`<div class="readout">🎬 Scene hierarchy of <b>${city} · ${mode}</b> — everything the mission instantiates (.MSP placements + preload manifest). ${j.stf_file_count} files in the .stf bundle.</div>`;
  h+=`<div style="margin:6px 0"><button class="primary" onclick="missionScene3d()">🌍 Render 3D scene${j.land?'':' (no terrain)'}</button> <span style="color:var(--faint);font-size:11px">terrain + all spawns as gizmos (cop/target/player coloured)</span></div><div id="ms3d"></div>`;
  h+=cat('🚗 Vehicles', sc.vehicles, v=>`<div>${v.name||('type '+v.type_id)} ${role(v)} ${pos(v.position)}${v.heading!=null?' <span style="color:var(--faint)">·'+v.heading.toFixed(0)+'°</span>':''}</div>`, true);
  h+=cat('🧍 Characters', sc.characters, v=>`<div>char #${v.type_id} <span style="color:var(--faint)">grp${v.group}</span> ${pos(v.position)}</div>`);
  h+=cat('📦 Objects', sc.objects, v=>`<div>obj ${v.type_id!=null?'#'+v.type_id:''} ${pos(v.position)}</div>`);
  h+=cat('✨ Pos-effects', sc.poseffects, v=>`<div>fx ${pos(v.position)}</div>`);
  h+=cat('🎯 Triggers', sc.triggers, v=>`<div>trigger ${v.type!=null?'#'+v.type:''} ${pos(v.position)}</div>`);
  const links=(title,arr)=>{ if(!arr||!arr.length) return ''; return `<details style="margin:3px 0"><summary style="cursor:pointer"><b>${title}</b> <span style="color:var(--faint)">${arr.length}</span></summary><div style="max-height:200px;overflow:auto;margin:4px 0 8px 14px;font-size:12px">`+arr.map(a=>`<div style="color:var(--muted)">${a}</div>`).join('')+`</div></details>`; };
  h+=`<h4>Loaded assets (manifest)</h4>`+links('Resource.INP preload', j.manifest)+links('CommonMissionStuff (shared by every mission)', j.common);
  if(j.stf) h+=`<div style="margin-top:8px"><a href="#" onclick="gotoRel('${j.stf.replace(/'/g,'')}');return false" style="color:var(--accent-h)">📂 open ${base(j.stf)}</a> <span style="color:var(--faint);font-size:11px">— mount (.stf tab) to edit .MSP spawns / Resource.INP</span></div>`;
  $('msBody').innerHTML=h;
};
// Build a THREE.Group from /model-style parts ([{verts,faces,uvs,tex,blend}]),
// applying the same per-submesh texture + blend logic as load3d. Used to drop
// real vehicle models onto mission spawns. Shared geometry/material → clone() is cheap.
function _buildMeshGroup(parts, loader){
  const grp=new THREE.Group();
  (parts||[]).forEach(m=>{ if(!m.verts||!m.verts.length) return;
    const g=new THREE.BufferGeometry();
    g.setAttribute('position',new THREE.Float32BufferAttribute(m.verts.flat(),3));
    if(m.uvs&&m.uvs.length) g.setAttribute('uv',new THREE.Float32BufferAttribute(m.uvs.flat(),2));
    g.setIndex(m.faces.flat()); g.computeVertexNormals();
    let mat;
    if(m.tex){ const tx=loader.load(m.tex); tx.flipY=false; tx.colorSpace=THREE.SRGBColorSpace;
      const o={map:tx,side:THREE.DoubleSide};
      const bl=m.blend; let mode='opaque', ref=0.5, opac=1;
      if(typeof bl==='string') mode=(bl==='alpha'?'alphablend':bl);
      else if(bl&&bl.mode){ mode=bl.mode; ref=(bl.ref!=null?bl.ref:0.5); opac=(bl.opacity!=null?bl.opacity:1); }
      if(mode==='alphablend'){ o.transparent=true; o.opacity=opac; o.depthWrite=false; o.alphaTest=0.02; }
      else if(mode==='alphatest'){ o.alphaTest=Math.max(0.05,ref); }
      else o.alphaTest=0.5;
      mat=new THREE.MeshBasicMaterial(o); }
    else mat=new THREE.MeshStandardMaterial({color:0x9aa0a8,roughness:0.85,metalness:0.05,side:THREE.DoubleSide});
    grp.add(new THREE.Mesh(g,mat)); });
  return grp;
}
let _msSim=null;
window.missionScene3d=async()=>{
  const host=$('ms3d'); if(!host) return;
  if(_msSim){ try{ cancelAnimationFrame(_msSim.raf); _msSim.renderer.dispose(); }catch(e){} _msSim=null; }
  host.innerHTML=`<div class="gl-wrap" style="height:62vh"><canvas id="msgl"></canvas><div class="gl-badge" id="msBadge">building scene…</div></div>`;
  const cv=$('msgl'), wrap=host.querySelector('.gl-wrap');
  const W=wrap.clientWidth||760, H=wrap.clientHeight||440;
  const renderer=new THREE.WebGLRenderer({canvas:cv,antialias:true}); renderer.setSize(W,H,false); renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  const scene=new THREE.Scene(); scene.background=new THREE.Color(0x0f1320);
  const camera=new THREE.PerspectiveCamera(55,W/H,1,2e6);
  const controls=new OrbitControls(camera,cv);
  scene.add(new THREE.HemisphereLight(0xffffff,0x202830,1.15));
  const dl=new THREE.DirectionalLight(0xffffff,0.85); dl.position.set(0.5,1,0.35); scene.add(dl);
  const box=new THREE.Box3();
  if(window._msLand){ try{ const tj=await(await jget('/chunk?rel='+encodeURIComponent(window._msLand))).json();
    const grp=new THREE.Group();
    // lit terrain (no per-submesh texture in chunk decode yet) — shaded so the
    // landscape reads as 3D relief instead of a flat gray silhouette.
    const tmat=new THREE.MeshStandardMaterial({color:0x6b7280,roughness:0.95,metalness:0.0,flatShading:true,side:THREE.DoubleSide});
    (tj.meshes||[]).forEach(m=>{ if(!m.verts||!m.verts.length)return; const g=new THREE.BufferGeometry();
      g.setAttribute('position',new THREE.Float32BufferAttribute(m.verts.flat(),3)); g.setIndex(m.faces.flat()); g.computeVertexNormals(); grp.add(new THREE.Mesh(g,tmat)); });
    scene.add(grp); box.setFromObject(grp);
  }catch(e){} }
  const sc=window._msScene||{};
  const ext=box.isEmpty()?2000:box.getSize(new THREE.Vector3()).length(); const gz=Math.max(2,ext*0.004);
  const M=c=>new THREE.MeshBasicMaterial({color:c}), Mw=c=>new THREE.MeshBasicMaterial({color:c,wireframe:true});
  const add=(p,mesh)=>{ mesh.position.set(p[0],p[1],p[2]); scene.add(mesh); box.expandByPoint(new THREE.Vector3(p[0],p[1],p[2])); };
  const loader=new THREE.TextureLoader();
  // Real vehicle models at spawns: fetch each UNIQUE model once, then clone() per
  // spawn (clone shares geometry+material → cheap). Fallback to a cone gizmo if the
  // model is missing/fails. Characters/objects/triggers stay as gizmos (hundreds of them).
  const vehs=(sc.vehicles||[]).filter(v=>v.position);
  const rels=[...new Set(vehs.map(v=>v.model).filter(Boolean))];
  const tpl={};
  if(rels.length){ const bd0=$('msBadge'); if(bd0) bd0.textContent=`loading ${rels.length} car models…`;
    await Promise.all(rels.map(async rel=>{ try{ const mj=await(await fetch('/model?rel='+encodeURIComponent(rel))).json();
      const g=_buildMeshGroup(mj.meshes||[],loader); if(g.children.length) tpl[rel]=g; }catch(e){} })); }
  vehs.forEach(v=>{ const t=v.model&&tpl[v.model];
    if(t){ const g=t.clone(); g.position.set(v.position[0],v.position[1],v.position[2]);
      if(v.heading!=null) g.rotation.y=-v.heading*Math.PI/180; scene.add(g);
      box.expandByPoint(new THREE.Vector3(v.position[0],v.position[1],v.position[2])); }
    else { const c=v.is_player?0x4aa9ff:v.is_cop?0x52e36a:(v.role_bits&2)?0xf5a623:0xb8bdc8;
      const m=new THREE.Mesh(new THREE.ConeGeometry(gz,gz*3,6),M(c)); m.rotation.x=Math.PI/2; if(v.heading!=null)m.rotation.z=-v.heading*Math.PI/180; add(v.position,m); } });
  (sc.characters||[]).forEach(v=>{ if(v.position) add(v.position,new THREE.Mesh(new THREE.SphereGeometry(gz*0.9,6,6),M(0xff6ec7))); });
  (sc.objects||[]).forEach(v=>{ if(v.position) add(v.position,new THREE.Mesh(new THREE.BoxGeometry(gz*1.4,gz*1.4,gz*1.4),M(0x5ad1c4))); });
  (sc.poseffects||[]).forEach(v=>{ if(v.position) add(v.position,new THREE.Mesh(new THREE.OctahedronGeometry(gz),Mw(0x35d1c4))); });
  (sc.triggers||[]).forEach(v=>{ if(v.position) add(v.position,new THREE.Mesh(new THREE.BoxGeometry(gz*2,gz*2,gz*2),Mw(0xffd24a))); });
  const ctr=box.getCenter(new THREE.Vector3()), sz=box.getSize(new THREE.Vector3()), md=Math.max(sz.x,sz.y,sz.z)||2000;
  camera.near=Math.max(md/5000,0.5); camera.far=md*40; camera.updateProjectionMatrix();
  camera.position.set(ctr.x+md*0.5,ctr.y+md*0.6,ctr.z+md*0.8); controls.target.copy(ctr); controls.update();
  const bd=$('msBadge'); if(bd) bd.textContent=`${(sc.vehicles||[]).length} veh · ${(sc.characters||[]).length} char · ${(sc.triggers||[]).length} trig · ${(sc.poseffects||[]).length} fx`+(window._msLand?'':' · no terrain');
  wrap.title='Right-drag = fly (WASD move · E/Q up·down · Shift faster) · Left-drag = orbit';
  const fly=attachFly(camera,controls,cv,()=>md*0.6);
  _msSim={renderer,raf:0,fly};
  (function loop(){ if(!_msSim||!document.body.contains(cv)){ fly.dispose(); return; } _msSim.raf=requestAnimationFrame(loop); fly.update(); controls.update(); renderer.render(scene,camera); })();
};

/* ── Particle (.pspppprt) editor ─────────────────────── */
const _FX_NUM=[['sizeBase','Size'],['sizeVar','Size var'],['spawnRate','Spawn rate'],
  ['coneAngle','Cone angle (rad)'],['rotation','Rotation (deg)'],['fade','Fade'],
  ['scaleMul','Scale mult'],['gravity','Gravity'],['maxParticles','Max particles'],['textureIndex','Texture index']];
const _FX_COL=[['colorStart','Color start'],['colorMid','Color mid'],['colorEnd','Color end'],['modulate','Tint']];
function _fxColRow(i,key,label,rgba){
  const hx='#'+rgba.slice(0,3).map(v=>(v&255).toString(16).padStart(2,'0')).join('');
  return `<div class="kv"><label>${label}</label><input type="color" id="fx_${i}_${key}_c" value="${hx}" style="width:54px;padding:2px"><input type="number" min="0" max="255" id="fx_${i}_${key}_a" value="${rgba[3]}" title="alpha 0-255" style="width:64px"></div>`;
}
async function loadFx(p){
  let j; try{ j=await(await jget('/pspprt?rel='+encodeURIComponent(cur))).json(); }catch(e){ return; }
  if(j.error){ p.innerHTML=`<h3>${base(cur)}</h3><div class="placeholder"><div>${j.error}</div></div>`; return; }
  stopFx(); window._fxN=j.emitters.length;
  window._fxSprites=j.emitters.map(e=>e.sprite||null);   // per-emitter sprite for the sim
  window._fxAnim=j.emitters.map(e=>[Math.max(1,e.animX||1),Math.max(1,e.animY||1)]);  // sheet grid
  const geomNote=j.has_geometry?` <span style="color:var(--faint)">· +embedded geometry mesh</span>`:'';
  let h=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${j.count} emitter(s)${geomNote}</span></h3>`;
  h+=`<div class="fx-sim"><canvas id="fxgl"></canvas></div>
    <div class="fx-ctrl"><button class="primary" onclick="playFx(false)">▶ Play</button> <button onclick="playFx(true)">⟳ Loop</button> <button onclick="stopFx()">■ Stop</button> <span id="fxStat" style="color:var(--muted);font-size:12px;margin-left:6px">idle</span></div>`;
  h+=`<h4>Effect position</h4><div class="kv"><label>X / Y / Z</label>
    <input type="number" step="0.1" id="fx_px" value="${j.position[0]}" style="width:84px">
    <input type="number" step="0.1" id="fx_py" value="${j.position[1]}" style="width:84px">
    <input type="number" step="0.1" id="fx_pz" value="${j.position[2]}" style="width:84px"></div>`;
  j.emitters.forEach((e,i)=>{
    const sprite = e.sprite ? `<img src="${e.sprite}" style="width:40px;height:40px;object-fit:contain;image-rendering:pixelated;background:#0a0a0a;border-radius:4px;vertical-align:middle;margin-left:8px" title="sprite shared.pspptb #${e.tex_index}">` : '';
    const tex = e.tex_kind==='shared'?`sprite #${e.tex_index}`:e.tex_kind==='embedded'?'embedded mesh':'no texture';
    h+=`<h4>Emitter ${i} <span style="color:var(--faint);font-size:11px;font-weight:400">${tex}</span>${sprite}</h4>`;
    _FX_COL.forEach(([k,l])=>{ h+=_fxColRow(i,k,l,e[k]); });
    _FX_NUM.forEach(([k,l])=>{ h+=`<div class="kv"><label>${l}</label><input type="number" step="any" id="fx_${i}_${k}" value="${e[k]}" style="width:120px"></div>`; });
  });
  h+=`<button class="primary" style="margin-top:14px" onclick="saveFx(${j.emitters.length})">Save effect</button>
    <p style="color:var(--muted);font-size:12px;margin-top:8px">⚠ Colours + position are confirmed; other params are inferred (labels approximate). Edits write in place — <b>Restore</b> reverts.</p>`;
  p.innerHTML=h;
}
// Read current form values (so the sim previews unsaved edits live).
function gatherFx(n){
  const position=[+$('fx_px').value,+$('fx_py').value,+$('fx_pz').value];
  const emitters=[];
  for(let i=0;i<n;i++){
    const o={};
    _FX_COL.forEach(([k])=>{ const c=$(`fx_${i}_${k}_c`),a=$(`fx_${i}_${k}_a`);
      if(c){ const v=c.value; o[k]=[parseInt(v.substr(1,2),16),parseInt(v.substr(3,2),16),parseInt(v.substr(5,2),16),+a.value]; } });
    _FX_NUM.forEach(([k])=>{ const el=$(`fx_${i}_${k}`); if(el) o[k]=+el.value; });
    emitters.push(o);
  }
  return {position,emitters};
}
window.saveFx=async(n)=>{
  const {position,emitters}=gatherFx(n);
  const r=await jpost('/pspprt/save',{rel:cur,position,emitters});
  if(r.ok) toast('Effect saved ✓','ok');
};

/* ── particle simulation (three.js Points; preview-approx of the in-game emitter) ── */
let _sim=null;
function _spriteTex(){
  const c=document.createElement('canvas'); c.width=c.height=64; const g=c.getContext('2d');
  const grd=g.createRadialGradient(32,32,0,32,32,32);
  grd.addColorStop(0,'rgba(255,255,255,1)'); grd.addColorStop(0.4,'rgba(255,255,255,0.6)'); grd.addColorStop(1,'rgba(255,255,255,0)');
  g.fillStyle=grd; g.fillRect(0,0,64,64);
  const t=new THREE.CanvasTexture(c); return t;
}
/* slice a sprite-sheet (fx×fy cells) to a single cell for the point sprite */
function _sheetTex(url, fx, fy){
  const cv=document.createElement('canvas'); cv.width=cv.height=64;
  const tex=new THREE.CanvasTexture(cv);
  const img=new Image();
  img.onload=()=>{ const cw=img.width/fx, ch=img.height/fy; const g=cv.getContext('2d');
    cv.width=cw; cv.height=ch; g.clearRect(0,0,cw,ch);
    g.drawImage(img, 0, 0, cw, ch, 0, 0, cw, ch);   // cell (0,0) — one clean sprite, not the grid
    tex.needsUpdate=true; };
  img.src=url; return tex;
}
function stopFx(){
  if(_sim){ if(_sim.raf) cancelAnimationFrame(_sim.raf); if(_sim.ro) _sim.ro.disconnect();
    try{ _sim.renderer.dispose(); }catch(e){} _sim=null; }
  const s=$('fxStat'); if(s) s.textContent='stopped';
}
window.stopFx=stopFx;
window.playFx=(loop)=>{
  const cv=$('fxgl'); if(!cv) return;
  stopFx();
  const {emitters}=gatherFx(window._fxN||0);
  if(!emitters.length){ return; }
  const W=cv.clientWidth||600, H=cv.clientHeight||280;
  const renderer=new THREE.WebGLRenderer({canvas:cv,antialias:true,alpha:true}); renderer.setSize(W,H,false); renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  const scene=new THREE.Scene();
  const camera=new THREE.PerspectiveCamera(50,W/H,0.01,100); camera.position.set(0,1.1,3.2); camera.lookAt(0,0.9,0);
  const lifeOf=e=>Math.max(0.3,Math.min(3,(e.lifeSpeed||0.3)*4));   // emitter life -> visible lifespan (s)
  const CAP=Math.max(300,Math.min(5000,Math.round(emitters.reduce((s,e)=>s+Math.max(8,e.spawnRate||30)*lifeOf(e),0)*2.5)));
  const pos=new Float32Array(CAP*3), col=new Float32Array(CAP*3);
  const geo=new THREE.BufferGeometry();
  geo.setAttribute('position',new THREE.BufferAttribute(pos,3));
  geo.setAttribute('color',new THREE.BufferAttribute(col,3));
  const maxSize=Math.max(...emitters.map(e=>(e.sizeBase||0.2)*(e.scaleMul||1)), 0.2);   // use real sizeBase (explosions ~2.5), not a 0.6 cap
  const si=(window._fxSprites||[]).findIndex(Boolean);     // first emitter with a real sprite
  const spriteUrl=si>=0?window._fxSprites[si]:null;
  const grid=(si>=0&&window._fxAnim)?window._fxAnim[si]:[1,1];
  const map=spriteUrl?((grid[0]>1||grid[1]>1)?_sheetTex(spriteUrl,grid[0],grid[1]):new THREE.TextureLoader().load(spriteUrl)):_spriteTex();
  const mat=new THREE.PointsMaterial({size:Math.min(3.0,Math.max(0.06,maxSize)),map:map,
    vertexColors:true,transparent:true,depthWrite:false,blending:THREE.AdditiveBlending,sizeAttenuation:true});
  const points=new THREE.Points(geo,mat); scene.add(points);
  // simple ground grid for orientation
  scene.add(new THREE.GridHelper(4,8,0x334,0x223));
  const parts=[]; const accum=emitters.map(()=>0); let _burst=false;
  const spawnOne=(e)=>{ const cone=Math.max(0,Math.min(Math.PI,e.coneAngle||0.5));
    const sp=Math.max(0.08,(e.velBase||0.4)+Math.random()*(e.velRand||0));   // real emitter velocity
    const th=Math.random()*cone, ph=Math.random()*Math.PI*2;
    parts.push({p:[0,0.05,0],v:[Math.sin(th)*Math.cos(ph)*sp, Math.cos(th)*sp, Math.sin(th)*Math.sin(ph)*sp],a:0,life:lifeOf(e),e}); };
  function lerp(a,b,t){return a+(b-a)*t;}
  function colAt(e,t){ // t 0..1 over life: start->mid->end, premultiply alpha (additive => fade to black)
    const cs=e.colorStart||[255,255,255,255], cm=e.colorMid||cs, ce=e.colorEnd||cm;
    let A,B,u; if(t<0.5){A=cs;B=cm;u=t*2;}else{A=ce;B=ce;u=(t-0.5)*2; A=cm;B=ce;}
    const r=lerp(A[0],B[0],u)/255, g=lerp(A[1],B[1],u)/255, b=lerp(A[2],B[2],u)/255;
    let a=lerp(A[3],B[3],u)/255; a*=Math.min(1,(1-t)*2); // extra fade-out tail
    return [r*a,g*a,b*a];
  }
  _sim={renderer,scene,camera,raf:0,ro:null,emitting:true,t0:performance.now()};
  const ro=new ResizeObserver(()=>{const w=cv.clientWidth,h=cv.clientHeight; if(w&&h){renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}});
  ro.observe(cv); _sim.ro=ro;
  let last=performance.now();
  function frame(now){
    if(!_sim) return;
    if(!document.body.contains(cv)){ stopFx(); return; }   // navigated away
    const dt=Math.min(0.05,(now-last)/1000); last=now;
    const elapsed=(now-_sim.t0)/1000;
    if(!loop && elapsed>3) _sim.emitting=false;          // Play = one ~3s cycle then let them die
    // spawn
    if(_sim.emitting){
      if(!_burst){ _burst=true;          // initial burst (explosion pop), proportional to spawnRate*life
        emitters.forEach(e=>{ const b=Math.min(CAP-parts.length, Math.round(Math.max(8,e.spawnRate||30)*lifeOf(e)*0.5)); for(let k=0;k<b;k++) spawnOne(e); });
      }
      emitters.forEach((e,ei)=>{
        const rate=Math.max(2,Math.min(400,e.spawnRate||30));
        accum[ei]+=rate*dt;
        while(accum[ei]>=1 && parts.length<CAP){ accum[ei]-=1; spawnOne(e); }
      });
    }
    // integrate + write
    let n=0;
    for(let i=parts.length-1;i>=0;i--){
      const pt=parts[i]; pt.a+=dt;
      if(pt.a>=pt.life){ parts.splice(i,1); continue; }
      const g=(pt.e.gravity||0); pt.v[1]+=g*dt;
      pt.p[0]+=pt.v[0]*dt; pt.p[1]+=pt.v[1]*dt; pt.p[2]+=pt.v[2]*dt;
    }
    for(let i=0;i<parts.length;i++){
      const pt=parts[i], c=colAt(pt.e,pt.a/pt.life);
      pos[n*3]=pt.p[0]; pos[n*3+1]=pt.p[1]; pos[n*3+2]=pt.p[2];
      col[n*3]=c[0]; col[n*3+1]=c[1]; col[n*3+2]=c[2]; n++;
    }
    geo.setDrawRange(0,n); geo.attributes.position.needsUpdate=true; geo.attributes.color.needsUpdate=true;
    points.rotation.y += dt*0.15;
    renderer.render(scene,camera);
    const s=$('fxStat'); if(s) s.textContent=(_sim.emitting?'▶ ':'… ')+n+' particles';
    if(!_sim.emitting && parts.length===0){ const st=$('fxStat'); if(st) st.textContent='done'; renderer.render(scene,camera); return; }
    _sim.raf=requestAnimationFrame(frame);
  }
  _sim.raf=requestAnimationFrame(frame);
};

async function loadText(p){
  let j; try{ j=await(await jget('/textfile?rel='+encodeURIComponent(cur))).json(); }
  catch(e){ p.innerHTML=`<h3>${base(cur)}</h3><div class="readout">Failed to read file.</div>`; return; }
  if(j.error){ p.innerHTML=`<h3>${base(cur)}</h3><div class="readout">${j.error}</div>`; return; }
  const esc=(j.text||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  p.innerHTML=`<h3>${base(cur)} <span style="color:var(--muted);font-size:12px">${j.size} B · plain text</span></h3>
    <textarea id="txtEd" spellcheck="false" style="width:100%;height:60vh;box-sizing:border-box;background:var(--panel);border:1px solid var(--border2);border-radius:8px;color:var(--txt);font-family:'Cascadia Code',Consolas,monospace;font-size:13px;line-height:1.5;padding:10px;resize:vertical">${esc}</textarea>
    <div style="margin-top:8px"><button class="primary" onclick="saveText()">💾 Save</button> <span style="color:var(--muted);font-size:12px;margin-left:6px">writes in place — Restore reverts, Build repacks.</span></div>`;
}
window.saveText=async()=>{ const t=$('txtEd'); if(!t) return;
  const r=await jpost('/textfile/save',{rel:cur,text:t.value});
  toast(r.ok?'Saved ✓ — Build to repack into ISO':'Save failed', r.ok?'ok':'err'); };

async function loadInp(p){ const j=await(await jget('/file?rel='+encodeURIComponent(cur))).json();
  if(j.type!=='inp'){ p.innerHTML='<div class="placeholder"><div>Not an .inp script tree.</div></div>'; return; }
  window._inp=j.root; let h=`<h3>${base(cur)}</h3>`;
  // pairs are ordered + may repeat keys (e.g. Surfaces, CameraEditor) — edit by index per node path
  const walk=(n,path)=>{ if(n.name) h+=`<h4>${n.name}</h4>`;
    (n.pairs||[]).forEach((kv,i)=>{ h+=`<div class="kv"><label>${kv[0]}</label><input data-p="${path}" data-i="${i}" value="${(''+(kv[1]==null?'':kv[1])).replace(/"/g,'&quot;')}"></div>`; });
    (n.children||[]).forEach((c,i)=>walk(c,path+'/'+i)); };
  walk(j.root,''); h+=`<button class="primary" style="margin-top:14px" onclick="saveInp()">Save script</button>`; p.innerHTML=h; }
window.saveInp=async()=>{ document.querySelectorAll('#pane input[data-i]').forEach(inp=>{
    const parts=inp.dataset.p.split('/').filter(x=>x!==''); let n=window._inp; parts.forEach(i=>n=n.children[+i]);
    if(n.pairs && n.pairs[+inp.dataset.i]) n.pairs[+inp.dataset.i][1]=inp.value; });
  await jpost('/inp/save',{rel:cur,root:window._inp}); toast('Script saved ✓','ok'); };

/* ── 3D viewer ─────────────────────────────────────── */
/* ── shared 3D viewer HUD: model stats + render modes (textured/mesh/wireframe/rig) ── */
function viewerHud(wrap, meshes, opts){
  opts=opts||{}; if(!meshes.length) return;
  wrap.style.position='relative';
  let verts=0, tris=0; const box=new THREE.Box3();
  meshes.forEach(m=>{ const g=m.geometry; const pos=g.getAttribute('position'); if(!m.userData._om) m.userData._om=m.material; if(m.userData.vhide) return; if(pos) verts+=pos.count;
    const idx=g.getIndex(); tris+= idx? idx.count/3 : (pos? pos.count/3 : 0);
    if(!g.boundingBox) g.computeBoundingBox();
    if(g.boundingBox){ m.updateMatrixWorld(); const b=g.boundingBox.clone().applyMatrix4(m.matrixWorld); box.union(b); }
    if(!m.userData._om) m.userData._om=m.material; });
  const sz=box.getSize(new THREE.Vector3()), c=box.getCenter(new THREE.Vector3());
  const f=n=>(+n).toFixed(1), fmt=n=>Math.round(n).toLocaleString();
  wrap.querySelectorAll('.v-hud').forEach(e=>e.remove());
  const hud=document.createElement('div'); hud.className='v-hud';
  hud.style.cssText='position:absolute;left:8px;bottom:8px;display:flex;flex-direction:column;gap:5px;z-index:6;pointer-events:none';
  const stat=document.createElement('div');
  stat.style.cssText='background:rgba(0,0,0,.6);color:#bcd;padding:3px 8px;border-radius:5px;font:11px monospace;pointer-events:none';
  stat.textContent=`▣ ${fmt(verts)} v · ${fmt(tris)} tris · ${f(sz.x)}×${f(sz.y)}×${f(sz.z)} · ctr ${f(c.x)},${f(c.y)},${f(c.z)}`;
  const row=document.createElement('div'); row.style.cssText='display:flex;gap:4px;pointer-events:auto;flex-wrap:wrap';
  const labels={textured:'🎨 Tex',mesh:'▦ Mesh',wireframe:'△ Wire',rig:'🦴 Rig'};
  let normalMat=null, wireMat=null;
  function setMode(mode,btn,allBtns){
    allBtns.forEach(b=>b.style.borderColor='#2a3340'); if(btn) btn.style.borderColor='#4aa9ff';
    meshes.forEach(m=>{
      if(mode==='rig'){ m.visible=false; return; } m.visible=!m.userData.vhide;
      if(mode==='textured') m.material=m.userData._om;
      else if(mode==='mesh') m.material=(normalMat||(normalMat=new THREE.MeshNormalMaterial({side:THREE.DoubleSide,flatShading:true})));
      else if(mode==='wireframe') m.material=(wireMat||(wireMat=new THREE.MeshBasicMaterial({color:0x8fd0ff,wireframe:true})));
    });
    if(opts.onRig) opts.onRig(mode==='rig');
  }
  const modes=opts.modes||['textured','mesh','wireframe'];
  const allBtns=[];
  modes.forEach((mode,i)=>{ const b=document.createElement('button'); b.textContent=labels[mode]||mode;
    b.style.cssText='font:11px system-ui;padding:2px 8px;background:rgba(18,22,30,.88);color:#bcd;border:1px solid #2a3340;border-radius:5px;cursor:pointer';
    b.onclick=()=>setMode(mode,b,allBtns); allBtns.push(b); row.appendChild(b); });
  if(allBtns[0]) allBtns[0].style.borderColor='#4aa9ff';
  hud.appendChild(stat); hud.appendChild(row); wrap.appendChild(hud);
}

// Per-document persistence: cache the decoded model/chunk/chpsp JSON + the last
// camera pose, keyed by file rel. Switching back to an open tab then rebuilds
// instantly from memory (no server re-fetch/-decode, no progress bar) and restores
// the camera where you left it — so tabs effectively "stay loaded". Cache is busted
// on any edit/build/restore via _bust3dCache().
let _modelCache={}, _camPose={};
window._bust3dCache=(rel)=>{ if(rel) delete _modelCache[rel]; else _modelCache={}; };

// Single live viewer handle for load3d/loadPph (they share the module-global
// renderer). Dispose the previous before creating a new one, else each tab open
// leaks a WebGL context — browsers cap ~16, after which the canvas goes black
// (CONTEXT_LOST). missionScene3d/loadChar/particle-sim track their own handles.
let _v3d=null;
function _disposeV3d(){ if(!_v3d) return; const v=_v3d; _v3d=null;
  try{ cancelAnimationFrame(v.raf); }catch(e){}
  try{ v.fly&&v.fly.dispose(); }catch(e){}
  try{ v.resizeObs&&v.resizeObs.disconnect(); }catch(e){}
  try{ v.renderer&&v.renderer.dispose&&v.renderer.dispose(); }catch(e){}
  try{ v.renderer&&v.renderer.forceContextLoss&&v.renderer.forceContextLoss(); }catch(e){} }

// ── FPS fly navigation (level/scene editing) ──────────────────────────
// Hold RIGHT mouse button to mouse-look; while held, WASD = move in facing
// plane, E = up, Q = down, SHIFT = 4× speed. Releasing RMB restores OrbitControls.
// Coexists with OrbitControls (disabled while flying). Speed scales to scene size
// via speedFn(). Returns {update(), dispose()} — call update() once per frame.
function attachFly(camera, controls, dom, speedFn){
  const keys=new Set(); let active=false, lx=0, ly=0, last=performance.now();
  const euler=new THREE.Euler(0,0,0,'YXZ');
  const dir=new THREE.Vector3(), right=new THREE.Vector3(), move=new THREE.Vector3(), UP=new THREE.Vector3(0,1,0);
  const onCtx=e=>e.preventDefault();
  const onDown=e=>{ if(e.button!==2) return; active=true; lx=e.clientX; ly=e.clientY;
    if(controls) controls.enabled=false; dom.style.cursor='none'; };
  const stop=()=>{ if(!active) return; active=false; keys.clear(); if(controls) controls.enabled=true; dom.style.cursor=''; };
  const onUp=e=>{ if(e.button===2) stop(); };
  const onMove=e=>{ if(!active) return; const dx=e.clientX-lx, dy=e.clientY-ly; lx=e.clientX; ly=e.clientY;
    euler.setFromQuaternion(camera.quaternion);
    euler.y-=dx*0.0026; euler.x-=dy*0.0026;
    euler.x=Math.max(-1.553,Math.min(1.553,euler.x));
    camera.quaternion.setFromEuler(euler); };
  const kc=e=>{ const k=e.key.toLowerCase(); return (k===' '||['w','a','s','d','q','e','shift'].includes(k))?k:null; };
  const onKd=e=>{ if(!active) return; const k=kc(e); if(k){ keys.add(k); e.preventDefault(); } };
  const onKu=e=>{ const k=kc(e); if(k) keys.delete(k); };
  dom.addEventListener('contextmenu',onCtx);
  dom.addEventListener('mousedown',onDown);
  window.addEventListener('mouseup',onUp);
  window.addEventListener('mousemove',onMove);
  window.addEventListener('keydown',onKd);
  window.addEventListener('keyup',onKu);
  window.addEventListener('blur',stop);
  return {
    update(){ const now=performance.now(); const dt=Math.min(0.1,(now-last)/1000); last=now;
      if(!active || !keys.size) return;
      camera.getWorldDirection(dir); right.crossVectors(dir,UP).normalize();
      move.set(0,0,0);
      if(keys.has('w')) move.add(dir); if(keys.has('s')) move.sub(dir);
      if(keys.has('d')) move.add(right); if(keys.has('a')) move.sub(right);
      if(keys.has('e')) move.y+=1; if(keys.has('q')) move.y-=1;
      if(move.lengthSq()===0) return;
      let sp=(speedFn()||1)*dt; if(keys.has('shift')) sp*=4;
      move.normalize().multiplyScalar(sp); camera.position.add(move);
      if(controls){ camera.getWorldDirection(dir); controls.target.copy(camera.position).addScaledVector(dir,(speedFn()||1)*0.15); }
    },
    dispose(){ stop();
      dom.removeEventListener('contextmenu',onCtx); dom.removeEventListener('mousedown',onDown);
      window.removeEventListener('mouseup',onUp); window.removeEventListener('mousemove',onMove);
      window.removeEventListener('keydown',onKd); window.removeEventListener('keyup',onKu);
      window.removeEventListener('blur',stop); }
  };
}

async function load3d(p){
  const _e3=ext(cur), isChar=_e3==='chpsp', isChunk=_e3==='pspchunk';
  const isEffect=/[\\/]Effects[\\/]/i.test(cur||'');   // GunFlash/particles -> additive blend
  const _u3=isChunk?'/chunk?rel=':(isChar?'/chpsp?rel=':'/model?rel=');
  const isVeh=_e3==='psppve';                          // vehicles: damage states + crushed morph too
  const myRel=cur;
  let j=_modelCache[myRel];                            // cached decode -> instant tab switch-back
  if(!j){ if(p===$('pane')) p.innerHTML=_paneLoading(cur);   // bar only on first (slow) decode
    j=await(await jget(_u3+encodeURIComponent(myRel)+(isVeh?'&variants=1':''))).json(); if(!j.error) _modelCache[myRel]=j; }
  const parts = isChar ? (j.submeshes||[]) : (j.meshes||[]);
  if(!parts.length){
    const note = ext(cur)==='ps2l3d'
      ? 'No PSP geometry — <b>.ps2l3d</b> holds PlayStation-2 data the PSP never loads. Open the matching <b>.pspl3d</b> file instead.'
      : 'No decodable geometry in this file.';
    p.innerHTML=`<h3>${base(cur)}</h3><div class="readout">${note}</div>`; return;
  }
  p.innerHTML=`<div class="gl-wrap"><canvas id="gl"></canvas><div class="gl-badge">${base(cur)}</div></div>`;
  const wrap=p.querySelector('.gl-wrap'), cv=$('gl');
  const W=wrap.clientWidth||700, H=wrap.clientHeight||440;
  _disposeV3d();   // free the previous viewer's WebGL context before opening a new one
  renderer=new THREE.WebGLRenderer({canvas:cv,antialias:true}); renderer.setSize(W,H,false);
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  scene=new THREE.Scene();
  camera=new THREE.PerspectiveCamera(50,W/H,0.01,100000);
  controls=new OrbitControls(camera,cv);
  scene.add(new THREE.HemisphereLight(0xffffff,0x404048,1.4));
  const dir=new THREE.DirectionalLight(0xffffff,0.7); dir.position.set(2,4,3); scene.add(dir);
  const loader=new THREE.TextureLoader();
  const grp=new THREE.Group(); scene.add(grp); window._view3dGrp=grp; const _meshes=[];
  parts.forEach(m=>{
    const g=new THREE.BufferGeometry();
    g.setAttribute('position',new THREE.Float32BufferAttribute(m.verts.flat(),3));
    if(m.uvs && m.uvs.length) g.setAttribute('uv',new THREE.Float32BufferAttribute(m.uvs.flat(),2));
    g.setIndex(m.faces.flat()); g.computeVertexNormals();
    let mat;
    if(m.tex){ const tx=loader.load(m.tex); tx.flipY=false; tx.colorSpace=THREE.SRGBColorSpace;
      const o={map:tx,side:THREE.DoubleSide};
      // Per-submesh blend mode from model.textured()'s file-byte rule (RE wavt7g0k2):
      // object {mode:'opaque'|'alphatest'|'alphablend', ref, opacity, double}. Older
      // callers may pass a bare string; the /Effects/ path opts a submesh into additive
      // (glow/flash) since additive is a runtime layer, never stored in the .psppve.
      const bl=m.blend; let mode, ref=0.5, opac=1;
      if(typeof bl==='string'){ mode=(bl==='alpha'?'alphablend':bl); }
      else if(bl&&bl.mode){ mode=bl.mode; ref=(bl.ref!=null?bl.ref:0.5); opac=(bl.opacity!=null?bl.opacity:1); }
      if(!mode||mode==='opaque'){ mode=isEffect?'additive':'opaque'; }
      if(mode==='additive'){ o.transparent=true; o.blending=THREE.AdditiveBlending; o.depthWrite=false; o.alphaTest=0.02; }  // glow/flash on black bg
      else if(mode==='alphablend'){ o.transparent=true; o.opacity=opac; o.depthWrite=false; o.alphaTest=0.02; }              // real translucent glass (tinted)
      else if(mode==='alphatest'){ o.alphaTest=Math.max(0.05,ref); }                                                        // cutout grille/fence/lens at the GE threshold
      else o.alphaTest=0.5;   // opaque default: discard fully-transparent texels -> no white "shards"
      mat=new THREE.MeshBasicMaterial(o); }
    else if(m.color){                                   // untextured: the material's own RGBA (tinted glass, markers)
      const c=m.color, a=(c[3]!=null?c[3]:255)/255;
      const o={color:new THREE.Color(c[0]/255,c[1]/255,c[2]/255).convertSRGBToLinear(),side:THREE.DoubleSide};
      if(a<1){ o.transparent=true; o.opacity=a; o.depthWrite=false; }
      mat=new THREE.MeshBasicMaterial(o); }
    else mat=new THREE.MeshStandardMaterial({color:0x9aa0a8,roughness:0.85,metalness:0.05,flatShading:true,side:THREE.DoubleSide});  // untextured -> neutral gray, not rainbow
    const mm=new THREE.Mesh(g,mat); grp.add(mm); _meshes.push(mm);
    if(m.states!=null){                                 // vehicle node group: 0 intact, 1 damaged, 2 broken
      mm.userData.state=m.state; mm.userData.states=m.states; mm.userData.part=(m.part!=null?m.part:null); mm.userData.isDefault=!!m.default;
      mm.userData.vhide=!m.default; mm.visible=!mm.userData.vhide; }
    if(m.verts_dmg){                                    // crushed morph of the same vertices
      mm.userData.base=Float32Array.from(g.getAttribute('position').array);
      mm.userData.dmg=new Float32Array(m.verts_dmg.flat()); }
  });
  // viewer-only orientation: apply the user's saved per-item rotation (no bbox
  // auto-guess — it can't know "up"/"forward"). Default = native model space.
  // Game model space is left-handed: drawn as-is in three.js (right-handed) every
  // car/prop came out mirrored (plates and badges read backwards). Mirror X for
  // standalone models; chunks keep raw coordinates so spawn X/Y/Z stay editable.
  if(!isChunk && !isChar){ grp.scale.x=-1; }
  if(window._orientRot){ const r=window._orientRot; grp.rotation.set(r.x||0,r.y||0,r.z||0); }
  grp.updateMatrixWorld(true);
  window._orientRot=null;
  // bounds for camera-fit (tiny models & huge levels alike) — expanded by gizmos/spawns below
  const box=new THREE.Box3().setFromObject(grp);
  let md0=Math.max(box.getSize(new THREE.Vector3()).x, box.getSize(new THREE.Vector3()).y, box.getSize(new THREE.Vector3()).z)||1;
  if(isChunk && Array.isArray(j.descriptors)){          // tile bbox gizmos (streaming footprints)
    const gy=box.min.y;
    j.descriptors.forEach(d=>{ const b=d.bbox; if(!b) return; const [x0,y0,x1,y1]=b;
      const pts=[[x0,gy,y0],[x1,gy,y0],[x1,gy,y1],[x0,gy,y1],[x0,gy,y0]].map(c=>new THREE.Vector3(c[0],c[1],c[2]));
      scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),new THREE.LineBasicMaterial({color:0xf5a623})));
      [[x0,gy,y0],[x1,gy,y1]].forEach(c=>box.expandByPoint(new THREE.Vector3(c[0],c[1],c[2]))); });
  }
  if(isChunk && Array.isArray(j.spawns)){               // spawn/character placement gizmos
    const gz=md0*0.008;
    j.spawns.forEach(s=>{ const p3=s.position; if(!p3) return;
      let mesh;
      if(s.kind==='vehicle'){
        const col=s.is_player?0x4aa9ff:s.is_cop?0x52e36a:0xf5a623;
        mesh=new THREE.Mesh(new THREE.ConeGeometry(gz,gz*3,6),new THREE.MeshBasicMaterial({color:col}));
        mesh.rotation.x=Math.PI/2; mesh.rotation.z=-(s.heading||0)*Math.PI/180;
      } else if(s.kind==='effect'){
        mesh=new THREE.Mesh(new THREE.OctahedronGeometry(gz),new THREE.MeshBasicMaterial({color:0x35d1c4,wireframe:true}));
      } else if(s.kind==='trigger'){
        mesh=new THREE.Mesh(new THREE.BoxGeometry(gz*1.6,gz*1.6,gz*1.6),new THREE.MeshBasicMaterial({color:0xffd24a,wireframe:true}));
      } else {
        mesh=new THREE.Mesh(new THREE.SphereGeometry(gz*0.8,6,6),new THREE.MeshBasicMaterial({color:0xff6ec7}));
      }
      mesh.position.set(p3[0],p3[1]+gz,p3[2]); scene.add(mesh);
      box.expandByPoint(new THREE.Vector3(p3[0],p3[1],p3[2])); });
  }
  const center=box.getCenter(new THREE.Vector3()), size=box.getSize(new THREE.Vector3());
  const md=Math.max(size.x,size.y,size.z)||1;
  camera.near=Math.max(md/2000,0.01); camera.far=md*80; camera.updateProjectionMatrix();
  camera.position.set(center.x+md*0.7,center.y+md*0.6,center.z+md*1.1);
  controls.target.copy(center);
  const cp=_camPose[myRel];                            // restore where the user left this tab
  if(cp){ camera.position.set(cp.px,cp.py,cp.pz); controls.target.set(cp.tx,cp.ty,cp.tz); }
  controls.update();
  viewerHud(wrap, _meshes, {modes:['textured','mesh','wireframe']});
  if(isVeh && typeof window._onVehBuilt==='function') window._onVehBuilt(_meshes);
  if(_resizeObs) _resizeObs.disconnect();
  _resizeObs=new ResizeObserver(()=>{ const w=wrap.clientWidth,h=wrap.clientHeight; if(w&&h){ renderer.setSize(w,h,false); camera.aspect=w/h; camera.updateProjectionMatrix(); }});
  _resizeObs.observe(wrap);
  wrap.title='Right-drag = fly (WASD move · E/Q up·down · Shift faster) · Left-drag = orbit';
  const fly=attachFly(camera,controls,cv,()=>md*0.6);
  _v3d={renderer,fly,resizeObs:_resizeObs,raf:0};
  (function loop(){ if(!document.body.contains(cv)){ if(_resizeObs)_resizeObs.disconnect(); fly.dispose(); return; }
    _v3d.raf=requestAnimationFrame(loop); fly.update(); controls.update(); renderer.render(scene,camera);
    _camPose[myRel]={px:camera.position.x,py:camera.position.y,pz:camera.position.z,tx:controls.target.x,ty:controls.target.y,tz:controls.target.z}; })();
}

// Embedded-texture atlas gallery (e.g. the frontend combi frontendcombi_textures.pspp3d,
// 293 textures): browse every embedded texture, find the one you want, Replace by index.
async function loadEmbeddedTex(p){
  const myRel=cur;
  p.innerHTML=_paneLoading(cur);
  let j; try{ j=await(await fetch('/psppve-tex?rel='+encodeURIComponent(myRel))).json(); }catch(e){ p.innerHTML=`<h3>${base(myRel)}</h3><div class="readout">Failed to read embedded textures.</div>`; return; }
  const tx=(j.textures||[]);
  if(j.error||!tx.length){ p.innerHTML=`<h3>${base(myRel)}</h3><div class="readout">No embedded textures in this model.</div>`; return; }
  window._embTexRel=myRel;
  const dims=[...new Set(tx.map(t=>t.width+'×'+t.height))].sort();
  const cells=tx.map(t=>{ const ix=(t.index!=null?t.index:0); return `<div class="tb-cell embc" data-k="${ix} ${t.width}x${t.height} ${t.width}×${t.height}">
      <img src="${t.png}" loading="lazy"><div class="tb-cap">#${ix} · ${t.width}×${t.height}</div>
      <button style="margin-top:4px;font-size:11px;padding:3px 8px" onclick="embTexReplace(${ix})">Replace</button></div>`;}).join('');
  p.innerHTML=`<h3>${base(myRel)} <span style="color:var(--muted);font-size:12px">${tx.length} embedded textures</span></h3>
    <div class="readout" style="margin:8px 0">Combined texture atlas — the game draws these by index. Find the one you want (use the filter), Replace with a PNG (auto-resized to its size, mapped to its palette). <input id="anyf" type="file" style="display:none"></div>
    <div style="display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap">
      <input id="embFilter" placeholder="filter by #index or 256×128…" oninput="embFilterApply()" style="padding:6px 9px;background:var(--bg);border:1px solid var(--border2);border-radius:7px;color:var(--txt);min-width:220px">
      <span style="color:var(--faint);font-size:12px">sizes: ${dims.join(', ')}</span></div>
    <div class="tb-grid" id="embGrid">${cells}</div>`;
}
window.embFilterApply=()=>{ const q=($('embFilter')?.value||'').trim().toLowerCase();
  document.querySelectorAll('#embGrid .embc').forEach(c=>{ c.style.display = (!q || c.dataset.k.toLowerCase().includes(q)) ? '' : 'none'; }); };
window.embTexReplace=(index)=>{ const inp=$('anyf'); if(!inp) return;
  inp.value=''; inp.accept='image/png,image/*';
  inp.onchange=async()=>{ const f=inp.files[0]; if(!f) return; const fd=new FormData(); fd.append('file',f);
    showOverlay('Replacing embedded texture #'+index);
    let r; try{ r=await fetch('/embedded-tex/replace?rel='+encodeURIComponent(window._embTexRel)+'&index='+index,{method:'POST',body:fd}); }catch(e){ overlayError('Server unreachable'); return; }
    if(!r.ok){ overlayError(await r.text()); return; }
    _modelCache={}; hideOverlay(); toast('Embedded texture #'+index+' replaced ✓ — Build to apply','ok');
    loadEmbeddedTex($('pane')); };
  inp.click();
};
window.texReplace=async()=>{ const f=$('texf').files[0]; if(!f)return; const fd=new FormData(); fd.append('file',f);
  const r=await fetch('/tex-replace?rel='+encodeURIComponent(cur),{method:'POST',body:fd});
  if(r.ok){ _texBust++; _modelCache={}; toast('Texture replaced ✓','ok'); tab('tex'); } else toast('Error: '+await r.text(),'err'); };
window.uploadAny=async()=>{ const f=$('anyf').files[0]; if(!f)return; const fd=new FormData(); fd.append('file',f);
  const r=await fetch('/upload?rel='+encodeURIComponent(cur),{method:'POST',body:fd}); if(r.ok){ _texBust++; _modelCache={}; tab('tex'); } toast(r.ok?'File replaced ✓':'Error','ok'); };

/* ── tweaks ────────────────────────────────────────── */
// Runtime settings and bundled mods on the memory stick (/memstick/*): no project needed.
let _msCat=null;
const _msEsc=t=>String(t??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function _msField(id,f,v){ const n='ms_'+id+'_'+f.key, help=f.help?` <span style="color:var(--faint);font-size:11px">${_msEsc(f.help)}</span>`:'';
  if(f.type==='bool') return `<div class="kv"><label>${_msEsc(f.label)}</label><input type="checkbox" id="${n}" ${v?'checked':''}>${help}</div>`;
  return `<div class="kv"><label>${_msEsc(f.label)}</label><input type="number" id="${n}" min="${f.min}" max="${f.max}" value="${v}" style="width:90px"> <span style="color:var(--faint);font-size:11px">${f.min}..${f.max}</span>${help}</div>`; }
function _msHtml(cat){
  const mods=Object.entries(cat.mods).filter(([id])=>id!=='quick-start');
  let h=`<h4>Game settings and bundled mods <span style="color:var(--faint);font-size:11px">— written to your memory stick (PSP card or the PPSSPP memstick folder); the mod runtime must be installed</span></h4>
  <div class="kv"><label>Memory stick folder</label><input id="msRoot" placeholder="the folder that holds PSP/" style="min-width:320px"><button onclick="msBrowse()">Browse…</button><button onclick="msRead()">Read</button></div>
  <div id="msStatus" style="color:var(--faint);font-size:12px;margin:2px 0 8px"></div>
  <div class="kv"><label>Frame rate</label><select id="msFps">`+cat.fps_modes.map(m=>`<option value="${m}">${m==='unlimited'?'unlimited':m+' FPS'}</option>`).join('')+`</select> <span style="color:var(--faint);font-size:11px">PSP/SGPROBE/UCUS98640/fps.ini; no file = 30</span></div>
  <div class="kv"><label>Skip intro</label><input type="checkbox" id="msSkip"> <span style="color:var(--faint);font-size:11px">title, intro movie and Press START go straight to the save; also in the game: MODS, QUICK START. Needs ${_msEsc(cat.mods['quick-start'].needs||'')}.</span></div>
  <div style="margin:10px 0 4px;color:var(--muted);font-size:12.5px">Bundled mods (tick to install and enable)</div>`;
  for(const [id,m] of mods){
    h+=`<div style="border:1px solid var(--border);border-radius:8px;padding:7px 10px;margin:6px 0">
      <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="ms_on_${id}"> <b>${_msEsc(m.name)}</b> <span id="ms_pkg_${id}" style="color:var(--faint);font-size:11px"></span></label>
      <div style="color:var(--faint);font-size:12px;margin:3px 0 4px 24px">${_msEsc(m.description)}</div>`;
    if(m.fields.length) h+=`<details style="margin-left:24px"><summary style="cursor:pointer;font-size:12px">Settings</summary>`+m.fields.map(f=>_msField(id,f,f.default)).join('')+`</details>`;
    h+=`</div>`; }
  return h+`<div style="margin:10px 0"><button class="primary" onclick="msWrite()">Write to memory stick</button></div>`; }
function _msFill(st){
  $('msFps').value=st.fps; const qs=st.mods['quick-start']; $('msSkip').checked=!!(qs&&qs.enabled&&qs.values['skip-intro']);
  for(const [id,m] of Object.entries(_msCat.mods)){ const s=st.mods[id]; if(!s||id==='quick-start') continue;
    $('ms_on_'+id).checked=s.enabled;
    $('ms_pkg_'+id).textContent={missing:'not on the stick',same:'installed',different:'installed, differs from the bundled one'}[s.package]+(s.values_source==='invalid'?'; settings file damaged':'');
    for(const f of m.fields){ const e=$('ms_'+id+'_'+f.key); if(!e) continue; const v=s.values[f.key]; if(f.type==='bool') e.checked=!!v; else e.value=v; } }
  const other=st.other_packages.length?' Other packages kept: '+st.other_packages.join(', ')+'.':'';
  $('msStatus').textContent=(st.psp_folder?'Read.':'No PSP folder here yet (it is created on write).')
    +(st.fps_file==='invalid'?' fps.ini is not in the runtime format.':'')+(st.settings_file==='invalid'?' settings.ini is not in the runtime format.':'')+other; }
function _msWant(){ const mods={};
  for(const [id,m] of Object.entries(_msCat.mods)){ if(id==='quick-start') continue; const values={};
    for(const f of m.fields){ const e=$('ms_'+id+'_'+f.key); values[f.key]=f.type==='bool'?(e.checked?1:0):parseInt(e.value,10); }
    mods[id]={enabled:$('ms_on_'+id).checked, values}; }
  const skip=$('msSkip').checked; mods['quick-start']={enabled:skip, values:{'skip-intro':skip?1:0}};
  return {root:$('msRoot').value.trim(), fps:$('msFps').value, mods}; }
window.msBrowse=async()=>{ const j=await(await fetch('/pick-folder')).json(); if(j.path){ $('msRoot').value=j.path; msRead(); } };
window.msRead=async()=>{ const root=$('msRoot').value.trim(); if(!root){ toast('Choose the memory stick folder','err'); return; }
  localStorage.setItem('pfMsRoot',root);
  const r=await fetch('/memstick/state?root='+encodeURIComponent(root)); const j=await r.json();
  if(!r.ok){ $('msStatus').textContent=j.error||'Cannot read'; return; } _msFill(j); };
window.msWrite=async(force)=>{ const body=_msWant(); if(!body.root){ toast('Choose the memory stick folder','err'); return; }
  for(const [id,m] of Object.entries(_msCat.mods)) for(const f of m.fields){ const v=body.mods[id]&&body.mods[id].values[f.key];
    if(v!==undefined&&(isNaN(v)||v<f.min||v>f.max)){ toast(m.name+': '+f.label+' must be '+f.min+'..'+f.max,'err'); return; } }
  localStorage.setItem('pfMsRoot',body.root); body.force=!!force;
  const r=await fetch('/memstick/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); const j=await r.json();
  if(!r.ok){ toast('Error: '+(j.error||r.status),'err'); return; }
  if(!j.ok){ const list=j.conflicts.map(c=>'• '+c.path+': '+c.why).join('\n');
    if(confirm('These files on the memory stick are not ours or not in the runtime format:\n\n'+list+'\n\nReplace them? The old files are kept as .old next to them.')) msWrite(true);
    return; }
  toast(j.written.length?('Written '+j.written.length+' file(s) ✓'):'Nothing to change ✓','ok'); msRead(); };

window.showTweaks=async()=>{ document.querySelectorAll('#tabs button').forEach(b=>b.classList.remove('active'));
  const p=$('pane'); if(!_msCat){ try{ _msCat=await(await jget('/memstick/catalog')).json(); }catch(e){ return; } }
  let h=`<h3>⚙ Tweaks</h3>`+_msHtml(_msCat);
  if(!_projectOpen){ p.innerHTML=h+`<div style="color:var(--faint);font-size:12px;margin-top:14px">Open a game image for the GameData keys and presets.</div>`; _msInit(); return; }
  const t=await(await jget('/tweaks')).json();
  h+=`<h4>Image: preset</h4><div class="kv"><label>Preset</label><select id="preset">`+t.presets.map(n=>`<option>${n}</option>`).join('')+`</select><button onclick="applyPreset()">Apply preset</button></div><h4>GameData.inp — quick keys</h4>`;
  for(const k in t.gamedata) h+=`<div class="kv"><label>${k}</label><input id="gd_${k}" value="${(''+t.gamedata[k]).replace(/"/g,'&quot;')}"><button onclick="setTweak('${k}')">Set</button></div>`;
  let cat={}; try{ cat=await(await jget('/tweaks/catalog')).json(); }catch(e){}
  if(cat.items && cat.items.length){
    h+=`<h4>Global config files <span style="color:var(--faint);font-size:11px">— click to open the editor (per-vehicle/weapon/character tweaks live in their hubs)</span></h4>`;
    const groups={}; cat.items.forEach(it=>{ (groups[it.group]=groups[it.group]||[]).push(it); });
    for(const g in groups){ h+=`<div style="margin:2px 0 8px"><b style="color:var(--muted);font-size:12px">${g}</b><div style="display:flex;flex-direction:column;gap:3px;margin:4px 0 0 10px">`+
      groups[g].map(it=>`<div><a href="#" onclick="gotoRel('${it.rel.replace(/'/g,'')}');return false" style="color:var(--accent-h)">${it.label}</a> <span style="color:var(--faint);font-size:11px">— ${it.desc}</span></div>`).join('')+`</div></div>`; }
  }
  p.innerHTML=h; _msInit(); };
function _msInit(){ const root=localStorage.getItem('pfMsRoot')||''; if(root){ $('msRoot').value=root; msRead(); } }
window.applyPreset=async()=>{ await jpost('/tweak-preset',{name:$('preset').value}); toast('Preset applied ✓','ok'); showTweaks(); };
window.setTweak=async(k)=>{ await jpost('/tweak',{key:k,value:$('gd_'+k).value}); toast('Set '+k,'ok'); };

/* ── build (modal + progress) ──────────────────────── */
// Per-file reachability chip: does the game actually load THIS file?
const _REACH_UI={
  LOADED:{t:'✅ loaded by game',c:'#34c759'},
  LOADED_VIA_PATTERN:{t:'✅ loaded by game',c:'#34c759'},
  IN_LOADED_STF:{t:'✅ in level bundle',c:'#34c759'},
  SHADOWED_BY:{t:'⚠ NOT loaded — shadowed',c:'#ffd24a'},
  UNREFERENCED:{t:'❓ may not load',c:'#8b93a4'},
  UNKNOWN:{t:'❔ unknown (no EBOOT path list)',c:'#8b93a4'},
};
window.showReach=async(rel)=>{ const el=$('reachChip'); if(!el) return; el.innerHTML='';
  let v; try{ v=await(await fetch('/reachability?rel='+encodeURIComponent(rel))).json(); }catch(e){ return; }
  if(!v||!v.status) return;
  const ui0=_REACH_UI[v.status]||{t:v.status,c:'#8b93a4'};
  const ui=(v.status==='SHADOWED_BY'&&v.confidence==='LOW')?{t:ui0.t+' (likely)',c:ui0.c}:ui0;
  let tip=v.evidence||''; if(v.redirect) tip+='  →  edit '+base(v.redirect)+' instead';
  const warn=(v.status==='SHADOWED_BY'||v.status==='UNREFERENCED');
  el.innerHTML=`<span title="${tip.replace(/"/g,'&quot;')}" style="font-size:11.5px;color:${ui.c};border:1px solid ${ui.c}55;border-radius:11px;padding:2px 9px;cursor:help">${ui.t}</span>`
    + (warn&&v.redirect?` <button onclick="openReachTarget('${v.redirect.replace(/'/g,'')}')" style="font-size:11px;padding:2px 8px">open real target ›</button>`:'');
};
// jump to the file the game actually loads, and land on the texture gallery (the
// combi atlas has no 3D geometry, so its default 3D view would just be empty)
window.openReachTarget=async(rel)=>{ gotoRel(rel);
  const e=ext(rel); if(e==='pspp3d'||e==='psppve'){ setTimeout(()=>tab('tex'),60); } };
window.openBuild=()=>{ if(!_projectOpen){ toast('Open a project first'); return; } $('buildModal').classList.remove('hidden'); buildCoverage(); };
// Pre-build "will my edits reach the game?" check — flags edited files the game
// never loads (shadowed by an atlas / unreferenced) so you don't ship a no-op mod.
async function buildCoverage(){
  const el=$('bldCoverage'); if(!el) return;
  el.innerHTML='<span style="color:var(--muted)">checking which edits reach the game…</span>';
  let j; try{ j=await(await fetch('/reachability/report')).json(); }catch(e){ el.innerHTML=''; return; }
  const n=j.edited||0, probs=j.problems||[];
  if(!n){ el.innerHTML='<span style="color:var(--muted)">No edits detected.</span>'; return; }
  if(!probs.length){ el.innerHTML=`<span style="color:var(--green)">✅ All ${n} edited file(s) are loaded by the game.</span>`; return; }
  const rows=probs.slice(0,12).map(p=>{ const tgt=p.redirect?` → edit <b>${base(p.redirect)}</b> instead`:'';
    const tag=p.status==='SHADOWED_BY'?'shadowed by atlas':'not loaded at runtime';
    return `<div style="margin:2px 0">⚠ <span style="color:#ffd24a">${base(p.rel)}</span> <span style="color:var(--faint)">— ${tag}${tgt}</span></div>`; }).join('');
  el.innerHTML=`<div style="background:#3a2f1e;border:1px solid #5a4a28;border-radius:8px;padding:9px 11px;color:#ffd9a0">
    <b>⚠ ${probs.length} of ${n} edited file(s) will NOT change the game.</b>
    <div style="margin-top:5px">${rows}</div>
    ${probs.length>12?`<div style="color:var(--faint)">…and ${probs.length-12} more</div>`:''}
    <div style="margin-top:6px;color:var(--faint);font-size:11px">The game loads these from a combined atlas / by another name. Build still works for the rest.</div></div>`;
}
window.closeBuild=()=>$('buildModal').classList.add('hidden');
window.pickBuildFolder=async()=>{ const d=await(await fetch('/pick-folder')).json(); if(d.path) $('bldFolder').value=d.path; };
window.startBuild=async()=>{
  const folder=$('bldFolder').value.trim(), name=$('bldName').value.trim()||'modded.iso';
  if(!folder){ toast('Choose an output folder','err'); return; }
  const out=folder.replace(/[\\/]$/,'')+'/'+name;
  closeBuild(); showOverlay('Building '+name);
  const r=await fetch('/build',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({out})});
  if(r.status===409){ overlayError('Another operation is already running.'); return; }
  if(!r.ok){ overlayError(await r.text()); return; }
  pollProgress(()=>{ hideOverlay(); toast('Built → '+out,'ok'); });
};

/* ── Mod patch: install the mod runtime as a plugin and the bundled mods (pflib.kit, pflib.memstick) ── */
const _esc=t=>String(t??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const _patVal=id=>{ const e=$(id); return e?e.value.trim():''; };   // fields that only the private dialog has
// the kit the user chose (folder, kit.json or the downloaded .zip); the private Advanced field is the fallback
const _patKit=()=>_patVal('patKitSel')||_patVal('patKit');
window.patKitChanged=()=>{ localStorage.setItem('pfKit',_patVal('patKitSel')); patLoadOptions(); };
window.patBrowseKit=async(kind)=>{ const j=await(await fetch(kind==='folder'?'/pick-folder':'/pick-kit')).json();
  if(j.path){ $('patKitSel').value=j.path; patKitChanged(); } };
window.openPatch=()=>{ $('patchModal').classList.remove('hidden');
  if(!$('patKitSel').value) $('patKitSel').value=localStorage.getItem('pfKit')||'';
  patLoadOptions(); };
window.closePatch=()=>$('patchModal').classList.add('hidden');
window.patBrowseRoot=async()=>{ const j=await(await fetch('/pick-folder')).json(); if(j.path) $('patRoot').value=j.path; };
// Install mods: places are found by the server (PPSSPP memsticks, PSP memory sticks); Browse is the fallback.
let _patPlaces=[], _patPlugin={}, _patPrivate=false, _pmState=null;
// Bundled mods in the dialog: the same set and fields as Tweaks (/memstick/catalog), ids prefixed pm_.
function _pmField(id,f,v){ const n='pm_'+id+'_'+f.key, help=f.help?` <span style="color:var(--faint);font-size:11px">${_msEsc(f.help)}</span>`:'';
  if(f.type==='bool') return `<div class="kv"><label>${_msEsc(f.label)}</label><input type="checkbox" id="${n}" ${v?'checked':''}>${help}</div>`;
  return `<div class="kv"><label>${_msEsc(f.label)}</label><input type="number" id="${n}" min="${f.min}" max="${f.max}" value="${v}" style="width:90px"> <span style="color:var(--faint);font-size:11px">${f.min}..${f.max}</span>${help}</div>`; }
async function _pmRender(){
  if(!_msCat){ try{ _msCat=await(await fetch('/memstick/catalog')).json(); }catch(e){ return; } }
  if($('patMods').dataset.done) return; $('patMods').dataset.done='1';
  $('patMods').innerHTML=Object.entries(_msCat.mods).map(([id,m])=>{
    // ticking Quick start means skipping the intro: its one setting starts on in this dialog
    const fields=m.fields.length?`<details style="margin-left:24px"><summary style="cursor:pointer;font-size:12px">Settings</summary>`
      +m.fields.map(f=>_pmField(id,f,(id==='quick-start'&&f.key==='skip-intro')?1:f.default)).join('')+`</details>`:'';
    return `<div style="margin:4px 0"><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="pm_on_${id}"> <b>${_msEsc(m.name)}</b> <span id="pm_st_${id}" style="color:var(--faint);font-size:11px"></span></label>`
      +`<div style="color:var(--faint);font-size:12px;margin:2px 0 2px 24px">${_msEsc(m.description)}</div>${fields}</div>`; }).join(''); }
async function _pmLoadState(){ _pmState=null; if(!_msCat) return; const p=_patPlace();
  for(const id in _msCat.mods){ const st=$('pm_st_'+id); if(st) st.textContent=''; }
  if(!p||!p.root) return;
  let j; try{ const r=await fetch('/memstick/state?root='+encodeURIComponent(p.root)); if(!r.ok) return; j=await r.json(); }catch(e){ return; }
  if(_patPlace()!==p&&_patPlace()?.root!==p.root) return; _pmState=j;
  for(const [id,m] of Object.entries(_msCat.mods)){ const s=j.mods[id]; if(!s) continue;
    $('pm_on_'+id).checked=s.package!=='missing'&&s.enabled;
    $('pm_st_'+id).textContent={missing:'',same:'installed',different:'installed, files changed'}[s.package];
    if(s.values_source!=='default') for(const f of m.fields){ const e=$('pm_'+id+'_'+f.key); if(!e) continue;
      if(f.type==='bool') e.checked=!!s.values[f.key]; else e.value=s.values[f.key]; } } }
function _patPlace(){ const v=$('patPlace').value;
  if(v==='other') return {kind:$('patKind').value, root:$('patRoot').value.trim(), ready:!!_patPlugin[$('patKind').value==='psp'?'cfw':'ppsspp']};
  return _patPlaces[+v]||null; }
window.patPlaceChanged=()=>{ const other=$('patPlace').value==='other'; $('patOtherRow').style.display=other?'':'none';
  { const o=$('patPlace').selectedOptions[0]; $('patPlace').title=o?(o.title||o.text):''; }
  const p=_patPlace(); const pl=_patPlugin;
  $('patInstallBtn').disabled=!(p&&p.ready&&(other?p.root:true));
  $('patPluginNote').textContent=pl.ready?((p&&!p.ready)?'This kit cannot install for this place: '+(pl.detail||''):''):(pl.note||'');
  $('patArkNote').style.display=(p&&p.kind==='psp')?'':'none';   // ARK settings this game needs on a PSP
  if(other){ $('patRoot').oninput=patPlaceChanged; $('patRoot').onchange=_pmLoadState; }
  _pmLoadState(); };
const _patShort=s=>s.length<=72?s:s.slice(0,34)+'…'+s.slice(-37);   // long paths: middle cut, full text in the tooltip
window.patLoadOptions=async()=>{
  const sel0=$('patPlace');
  if(!sel0.options.length||sel0.dataset.searching){ sel0.dataset.searching='1'; sel0.disabled=true;
    sel0.innerHTML='<option>Searching…</option>'; $('patPlaceNote').textContent='Looking for PPSSPP and PSP memory sticks…'; }
  let j; try{ j=await(await fetch('/patch/options?kit='+encodeURIComponent(_patKit())
    +'&image='+encodeURIComponent(_patVal('patImg')))).json(); }catch(e){ return; }
  _patPrivate=!!j.private;
  { const n=$('patKitSelNote'); n.style.color=j.kit?'var(--faint)':(j.kit_given?'#ff6b5e':'#ffd9a0');
    n.textContent=j.kit?('Kit: '+j.kit.title+' (build '+j.kit.build+')'):(j.kit_error||''); }
  await _pmRender();
  const pl=j.plugin||{}; _patPlugin=pl; _patPlaces=pl.places||[];
  const sel=$('patPlace'), last=localStorage.getItem('pfMsRoot')||'';
  sel.innerHTML=_patPlaces.map((p,i)=>`<option value="${i}" title="${_esc(p.label)}">${_esc(_patShort(p.label))}</option>`).join('')+'<option value="other">Other folder…</option>';
  sel.disabled=false; delete sel.dataset.searching; sel.title='';
  // default: the last choice, else the user's own PPSSPP or a PSP memory stick; an emulator found only
  // because it is running (a test copy elsewhere) is never picked by itself
  const li=_patPlaces.findIndex(p=>p.root===last), own=_patPlaces.findIndex(p=>p.source!=='running');
  sel.value=li>=0?String(li):(own>=0?String(own):'other');
  $('patPlaceNote').textContent=!_patPlaces.length?'No PPSSPP memstick or PSP memory stick found: connect the memory stick or choose a folder.'
    :own<0?'Only a running emulator was found (not chosen by itself): pick it or choose a folder.'
    :_patPlaces.length===1?'Found automatically.':'Found '+_patPlaces.length+' places: choose one.';
  patPlaceChanged();
  $('patResult').innerHTML='';
};
window.patInstall=async(force)=>{
  const p=_patPlace(); if(!p||!p.root){ toast('Choose where to install','err'); return; }
  const mods={}, remove=[];
  for(const [id,m] of Object.entries(_msCat?_msCat.mods:{})){ const values={};
    for(const f of m.fields){ const e=$('pm_'+id+'_'+f.key); const v=f.type==='bool'?(e.checked?1:0):parseInt(e.value,10);
      if(isNaN(v)||v<f.min||v>f.max){ toast(m.name+': '+f.label+' must be '+f.min+'..'+f.max,'err'); return; } values[f.key]=v; }
    if($('pm_on_'+id).checked) mods[id]={enabled:true, values};
    else if(_pmState&&_pmState.mods[id]&&_pmState.mods[id].package!=='missing') remove.push(id); }
  if(remove.length&&!force&&!confirm('Remove these mods from '+p.root+'?\n\n'+remove.map(id=>'• '+_msCat.mods[id].name).join('\n')
    +'\n\nOnly the files of our packages are deleted; changed files stay.')) return;
  localStorage.setItem('pfMsRoot',p.root);
  const r=await fetch('/patch/install',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({root:p.root, kind:p.kind, kit:_patKit(), mods, remove, force:!!force})});
  const j=await r.json().catch(()=>({}));
  if(!r.ok){ $('patResult').innerHTML='<span style="color:#ff6b5e">'+_esc(j.error||r.status)+'</span>'; return; }
  if(!j.ok){ const list=j.conflicts.map(c=>'• '+c.path+': '+c.why).join('\n');
    if(confirm('These files on the memory stick are not ours:\n\n'+list+'\n\nReplace them? The old files are kept as .old next to them.')) patInstall(true);
    return; }
  $('patResult').innerHTML='<div style="color:var(--green)">✅ Done: '+j.written.length+' file(s) written'
    +(j.removed&&j.removed.length?', '+j.removed.length+' removed':'')+'.</div>'
    +(j.kept&&j.kept.length?'<div style="color:var(--faint)">Kept (changed by you): '+j.kept.map(_esc).join(', ')+'</div>':'');
  toast('Mods installed','ok'); _pmLoadState(); };

window.restoreAll=async()=>{ if(!confirm('Restore ALL files to original? This discards every edit.')) return;
  await fetch('/restore-all',{method:'POST'}); _modelCache={}; _camPose={}; toast('All files restored','ok'); };

/* ── Trainer tab ───────────────────────────────────── */
let _trPollId=null, _trBookmarks=[];
function showTrainer(p){
  p.innerHTML=`<h3>🎯 Trainer <span style="font-size:12px;color:var(--muted);font-weight:400">(PPSSPP WebSocket)</span></h3>
<details class="readout" style="margin-bottom:10px"><summary style="cursor:pointer"><b>⚙ Как включить хост в PPSSPP</b> (сделай это первым)</summary>
<ol style="margin:8px 0 0 18px;line-height:1.75">
<li>В PPSSPP (десктоп) верхнее меню <b>Game settings → More settings…</b> — откроет полный экран настроек (там, где нет в выпадающем меню кнопки Settings).</li>
<li>В настройках открой <b>Tools → Developer tools</b>.</li>
<li>В секции <b>General</b> поставь галку <b>«Allow remote debugger»</b>. (Запускает WebSocket-сервер; порт общий с disc-sharing/сетью.)</li>
<li>Игра загружена, PPSSPP не свёрнут → жми <b>Connect</b> ниже (авто-поиск через PPSSPP matchmaking, по <b>http</b>, не https).</li>
<li><b>Если авто не находит:</b> впиши <b>Port</b> вручную (тот же сетевой порт PPSSPP) и Connect.</li>
<li>Проверка: открой <a href="http://ppsspp-debugger.unknownbrackets.org/" target="_blank">официальный веб-дебаггер</a> — если он коннектится, наш Connect тоже сработает.</li>
</ol></details>
<div class="kv"><label>Host</label><input id="trHost" value="127.0.0.1"><label style="width:40px">Port</label><input id="trPort" placeholder="auto" size="6" style="width:70px"><button class="primary" onclick="trainerConnect()">Connect</button> <span id="trainerStatus" style="color:var(--muted)">not connected</span></div>
<div class="readout" id="trainerReadout">—</div>
<div class="kv"><label>God mode</label><input type="checkbox" id="trGod" onchange="trainerSet('god',this.checked)"></div>
<div class="kv"><label>Free-cam</label><input type="checkbox" id="trFreecam" onchange="trainerSet('freecam',this.checked)"></div>
<div class="kv"><label>Timescale (0=pause, 1=normal)</label><input type="range" id="trTime" min="0" max="1" step="0.05" value="1" oninput="document.getElementById('trTimeVal').textContent=this.value;trainerSet('timescale',parseFloat(this.value))"> <span id="trTimeVal">1</span></div>
<div class="kv"><label>Health</label><input type="number" id="trHealth" value="100" style="width:80px"><button onclick="trainerSetHealth()">Set</button></div>
<div class="kv"><label>Skin</label><input type="number" id="trSkin" value="0" style="width:80px"><button onclick="trainerSetSkin()">Set skin</button></div>
<div class="kv"><label>Teleport</label><input type="number" id="trX" value="0" style="width:70px" title="X"> <input type="number" id="trY" value="0" style="width:70px" title="Y"> <input type="number" id="trZ" value="0" style="width:70px" title="Z"> <button onclick="trainerTeleport()">Go</button></div>
<div class="kv"><label>Bookmark</label><input id="trBkName" placeholder="name" size="12"><button onclick="trainerSaveBookmark()">Save</button> <select id="trBookmarks"></select> <button onclick="trainerGotoBookmark()">Go to</button></div>
<div class="kv"><label></label><button onclick="window.open('/trainer/cheats.ini')">⬇ Download cheats.ini</button></div>`;
}
window.trainerConnect=async()=>{
  const host=$('trHost').value||'127.0.0.1'; const portRaw=$('trPort').value;
  const body={host}; if(portRaw) body.port=parseInt(portRaw,10); const st=$('trainerStatus');
  try{ const r=await fetch('/trainer/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const j=await r.json();
    if(!r.ok){ st.textContent='error: '+(j.error||r.status); return; }
    st.textContent=j.calibrated?'connected (calibrated)':'connected (uncalibrated)';
    if(_trPollId) clearInterval(_trPollId); _trPollId=setInterval(trainerPoll,500);
  }catch(e){ st.textContent='connect failed: '+e.message; }
};
async function trainerPoll(){
  try{ const r=await fetch('/trainer/state');
    if(!r.ok){ clearInterval(_trPollId);_trPollId=null; const st=$('trainerStatus'); if(st)st.textContent='disconnected'; return; }
    const j=await r.json(); const rd=$('trainerReadout');
    if(!rd){ clearInterval(_trPollId);_trPollId=null; return; }
    const pos=j.pos?j.pos.map(v=>v.toFixed(2)).join(', '):'?';
    rd.textContent=`pos:(${pos})   health:${j.health!=null?j.health.toFixed(1):'?'}   vehicle:${j.vehicle_type??'?'}`;
  }catch(e){ clearInterval(_trPollId);_trPollId=null; }
}
window.trainerSet=async(feature,value)=>{
  try{ const r=await fetch('/trainer/set',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({feature,value})});
    if(!r.ok){ const st=$('trainerStatus'); if(st)st.textContent='set error: '+r.status; }
  }catch(e){ const st=$('trainerStatus'); if(st)st.textContent='set failed: '+e.message; }
};
window.trainerSetHealth=()=>{ const v=parseFloat($('trHealth').value); if(!isNaN(v)) trainerSet('health',v); };
window.trainerSetSkin=()=>{ const v=parseInt($('trSkin').value,10); if(!isNaN(v)) trainerSet('skin',v); };
window.trainerTeleport=async()=>{
  const x=parseFloat($('trX').value),y=parseFloat($('trY').value),z=parseFloat($('trZ').value);
  if([x,y,z].some(isNaN)) return;
  try{ const r=await fetch('/trainer/teleport',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({x,y,z})});
    if(!r.ok){ const st=$('trainerStatus'); if(st)st.textContent='teleport error: '+r.status; }
  }catch(e){ const st=$('trainerStatus'); if(st)st.textContent='teleport failed: '+e.message; }
};
window.trainerSaveBookmark=()=>{
  const name=$('trBkName').value.trim()||('bk'+(_trBookmarks.length+1));
  const x=parseFloat($('trX').value)||0,y=parseFloat($('trY').value)||0,z=parseFloat($('trZ').value)||0;
  _trBookmarks.push({name,x,y,z}); const sel=$('trBookmarks');
  if(sel){ const opt=document.createElement('option'); opt.value=_trBookmarks.length-1; opt.textContent=`${name} (${x.toFixed(1)},${y.toFixed(1)},${z.toFixed(1)})`; sel.appendChild(opt); }
};
window.trainerGotoBookmark=()=>{
  const sel=$('trBookmarks'); if(!sel||sel.value==='') return;
  const bk=_trBookmarks[parseInt(sel.value,10)]; if(!bk) return;
  $('trX').value=bk.x; $('trY').value=bk.y; $('trZ').value=bk.z; trainerTeleport();
};

/* ── window splitter (resize file tree) ─────────────── */
(function(){ const sp=$('splitter'),side=$('side'); if(!sp||!side) return;
  let drag=false;
  const sv=localStorage.getItem('pf_side_w'); if(sv) side.style.width=sv;
  sp.addEventListener('mousedown',e=>{ drag=true; document.body.style.userSelect='none'; document.body.style.cursor='col-resize'; e.preventDefault(); });
  window.addEventListener('mousemove',e=>{ if(!drag) return;
    const w=Math.max(170,Math.min(680,e.clientX)); side.style.width=w+'px'; });
  window.addEventListener('mouseup',()=>{ if(drag){ drag=false; document.body.style.userSelect=''; document.body.style.cursor='';
    localStorage.setItem('pf_side_w',side.style.width);
    if(_resizeObs&&renderer){ const c=renderer.domElement.parentElement; if(c) renderer.setSize(c.clientWidth,c.clientHeight); } } });
})();

/* ── UI-Text hub: menu/HUD string tables, id × language grid ───────── */
let _uiPrefix=null, _uiGrid=null, _uiDirty=new Set();
window.uiTouch=(l)=>_uiDirty.add(l);

window.openUiText=async function(){
  const pane=$('pane');
  let j; try{ j=await(await jget('/uitext/groups')).json(); }
  catch(e){ pane.innerHTML='<h3>🔤 UI Text</h3><div class="readout">Server unreachable.</div>'; return; }
  const gs=j.groups||[];
  if(!gs.length){ pane.innerHTML='<h3>🔤 UI Text</h3><div class="readout">No <b>Data/Text</b> found. Open a full game image (ISO/CSO) — menu/HUD text lives in <code>Data/Text</code> inside ALL.PAK.</div>'; return; }
  const eh=s=>(''+s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  const cats={}; gs.forEach(g=>{ (cats[g.category]=cats[g.category]||[]).push(g); });
  let opts='';
  Object.keys(cats).forEach(c=>{
    opts+=`<optgroup label="${eh(c)}">`;
    cats[c].forEach(g=>{ opts+=`<option value="${eh(g.prefix)}">${eh(g.prefix)} — ${(+g.count)||0} strings · ${eh((g.langs||[]).join('/'))}</option>`; });
    opts+='</optgroup>';
  });
  pane.innerHTML=`<h3>🔤 UI Text <span style="color:var(--muted);font-size:12px">${gs.length} tables · EN/FR/GE/IT/SP</span></h3>
    <div class="readout">Edit menu/HUD strings in every language side by side. String count is locked per table (ids stay aligned across languages). PSP glyph bytes (¥/±) preserved.</div>
    <div class="kv" style="gap:10px;flex-wrap:wrap;align-items:center">
      <select id="uiGroup" onchange="loadUiGrid(this.value)">${opts}</select>
      <input id="uiSearch" placeholder="🔍 filter strings…" oninput="uiFilter()" style="flex:1;min-width:200px">
      <label style="display:flex;align-items:center;gap:4px;color:var(--muted)"><input type="checkbox" id="uiUntr" onchange="uiFilter()"> untranslated only</label>
      <button class="primary" onclick="saveUiText()">Save all changed</button>
    </div>
    <div id="uiGridWrap" style="margin-top:10px;max-height:64vh;overflow:auto;border:1px solid var(--border);border-radius:8px"></div>`;
  const sel=$('uiGroup'); if(sel&&sel.value) loadUiGrid(sel.value);
};

window.loadUiGrid=async function(prefix){
  _uiPrefix=prefix; _uiDirty=new Set();
  const wrap=$('uiGridWrap'); wrap.innerHTML='<div class="readout">Loading…</div>';
  let j; try{ j=await(await jget('/uitext/grid?prefix='+encodeURIComponent(prefix))).json(); }
  catch(e){ wrap.innerHTML='<div class="readout">Failed to load.</div>'; return; }
  _uiGrid=j; const langs=j.langs||[], rows=j.rows||[], enIdx=langs.indexOf('EN');
  const esc=s=>(''+s).replace(/&/g,'&amp;').replace(/"/g,'&quot;');
  let h=`<table class="dt uitext"><thead><tr><th>#</th>${langs.map(l=>`<th>${l}</th>`).join('')}</tr></thead><tbody>`;
  rows.forEach((row,i)=>{
    h+=`<tr><td class="ri">${i}</td>`;
    row.forEach((v,c)=>{
      if(v===null){ h+=`<td><input disabled value="" style="opacity:.3"></td>`; }
      else{
        const en=enIdx>=0?row[enIdx]:null;
        const untr=(c!==enIdx&&enIdx>=0&&(v===en||v===''))?' class="untr"':'';
        h+=`<td><input data-r="${i}" data-l="${langs[c]}"${untr} value="${esc(v)}" oninput="uiTouch(this.dataset.l)"></td>`;
      }
    });
    h+='</tr>';
  });
  h+='</tbody></table>';
  wrap.innerHTML=h; uiFilter();
};

window.uiFilter=function(){
  const q=(($('uiSearch')||{}).value||'').toLowerCase();
  const untrOnly=(($('uiUntr')||{}).checked)||false;
  document.querySelectorAll('#uiGridWrap tbody tr').forEach(tr=>{
    const txt=[...tr.querySelectorAll('input')].map(i=>i.value.toLowerCase()).join(' ');
    const hasUntr=tr.querySelector('input.untr')!=null;
    tr.style.display=((!q||txt.includes(q))&&(!untrOnly||hasUntr))?'':'none';
  });
};

window.saveUiText=async function(){
  if(!_uiPrefix||!_uiGrid) return;
  const langs=_uiGrid.langs, counts=_uiGrid.counts, rows=_uiGrid.rows;
  const dirty=[..._uiDirty];
  if(!dirty.length){ toast('No changes',''); return; }
  const saved=[];
  for(const l of dirty){
    const n=counts[l], li=langs.indexOf(l), strs=[];
    for(let i=0;i<n;i++){
      const inp=document.querySelector(`#uiGridWrap input[data-r="${i}"][data-l="${l}"]`);
      strs.push(inp?inp.value:((rows[i]||[])[li]??''));
    }
    const r=await jpost('/uitext/save',{prefix:_uiPrefix,lang:l,strings:strs});
    if(r.ok) saved.push(l); else toast('Save '+l+' failed: '+(r.error||''),'err');
  }
  if(saved.length){ _uiDirty=new Set(); toast('Saved '+saved.join(', ')+' ✓','ok'); }
};

/* ── restore open project after a page reload ───────── */
(async function(){ try{
  renderDocTabs();   // hide the (empty) document-tab bar on boot
  const s=await(await jget('/state')).json();
  if(s&&s.open){ setProject(s.image||s.projdir, s.projdir); await loadTree(); }
}catch(e){} })();
