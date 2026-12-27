/**
 * app.js — JH-ArtNode v2.0 Frontend Controller
 */
'use strict';

const CONTENT_DIMS_META = {
  zh: [
    ['subject', '[CONTENT-1 主体]'],
    ['scene', '[CONTENT-2 场景]'],
    ['composition', '[CONTENT-3 构图]'],
    ['camera', '[CONTENT-4 视角]'],
    ['geometry', '[CONTENT-5 几何与线条]'],
    ['details', '[CONTENT-6 关键细节]'],
  ],
  en: [
    ['subject', '[CONTENT-1 Subject]'],
    ['scene', '[CONTENT-2 Scene]'],
    ['composition', '[CONTENT-3 Composition]'],
    ['camera', '[CONTENT-4 Camera]'],
    ['geometry', '[CONTENT-5 Geometry & Lines]'],
    ['details', '[CONTENT-6 Key Details]'],
  ],
};

const STYLE_DIMS_META = {
  zh: [
    ['medium', '[STYLE-1 媒介]'],
    ['palette', '[STYLE-2 调色]'],
    ['lighting', '[STYLE-3 光影语言]'],
    ['texture', '[STYLE-4 笔触与材质]'],
    ['mood', '[STYLE-5 画面氛围]'],
    ['signature', '[STYLE-6 标志元素]'],
    ['style_tag', '[STYLE-7 风格标签]'],
  ],
  en: [
    ['medium', '[STYLE-1 Medium]'],
    ['palette', '[STYLE-2 Palette]'],
    ['lighting', '[STYLE-3 Lighting]'],
    ['texture', '[STYLE-4 Texture & Brushwork]'],
    ['mood', '[STYLE-5 Mood]'],
    ['signature', '[STYLE-6 Signature Cues]'],
    ['style_tag', '[STYLE-7 Style Tag]'],
  ],
};

const NODE_INFO = {
  clarify: {
    title: '节点 1 · 意图梳理与安全区画布',
    body: '在右侧画布框选静态元素（蓝）与 Spine 动态锚点（紫），自动校验 9:16 顶底 12% UI 死区，并输出无风格污染的纯内容摘要。',
  },
  content: {
    title: '节点 2 · 内容图 6 维解耦解析',
    body: '提取主体/场景/构图/视角/几何/关键细节，输出零颜色/零风格词的纯内容 Prompt。支持勾选维度积木与一键去污染。',
  },
  style: {
    title: '节点 3 · 风格图 7 维解耦解析',
    body: '提取媒介/调色/光影/笔触/氛围/标志元素/风格标签，附带真实像素 Top-6 色板与黑白灰 Value Check，零具体物件名词污染。',
  },
  merge: {
    title: '节点 4 · 多引擎提示词合并编译',
    body: '按通用 / Gemini / FLUX / Midjourney / SDXL-Anima 五种语法编译最终生图指令与负向约束。',
  },
  reverse: {
    title: '节点 5 · 并发反向提词（Gulf of Execution Bridge）',
    body: '服务端并发执行内容+风格双路解耦，50% 提速逆向还原目标效果图并可直接导入工作流微调。',
  },
};

const state = {
  activeTab: 'clarify',
  lang: 'zh',
  engine: 'general',
  clarify: { full: '', pure: '', negative: '' },
  content: {
    file: null,
    zhPrompt: '',
    enPrompt: '',
    dimsZh: {},
    dimsEn: {},
    enabledDims: new Set(['subject', 'scene', 'composition', 'camera', 'geometry', 'details']),
    purityZh: null,
    purityEn: null,
    palette: [],
    valueStats: null,
  },
  style: {
    file: null,
    zhPrompt: '',
    enPrompt: '',
    dimsZh: {},
    dimsEn: {},
    enabledDims: new Set(['medium', 'palette', 'lighting', 'texture', 'mood', 'signature', 'style_tag']),
    purityZh: null,
    purityEn: null,
    palette: [],
    valueStats: null,
  },
  reverse: {
    file: null,
    result: null,
  },
};

let safeCanvas = null;

// ── Init ──
document.addEventListener('DOMContentLoaded', () => {
  const savedServer = localStorage.getItem('artnode_server') || window.location.origin || 'http://localhost:8765';
  document.getElementById('server-url').value = savedServer.startsWith('http') ? savedServer : 'http://localhost:8765';
  document.getElementById('api-key-input').value = localStorage.getItem('artnode_key') || '';

  safeCanvas = new window.ArtNodeCanvas.SafeZoneCanvas(document.getElementById('sz-canvas'), {
    ratio: '9:16',
    onChange: renderAnchorList,
  });

  // Parse query params from Chrome Extension (?cp=...&sp=...&lang=...)
  const params = new URLSearchParams(window.location.search);
  const qpLang = params.get('lang');
  if (qpLang === 'en' || qpLang === 'zh') {
    setLang(qpLang, true);
  }
  const cp = params.get('cp');
  const sp = params.get('sp');
  if (cp) {
    if (state.lang === 'zh') state.content.zhPrompt = cp;
    else state.content.enPrompt = cp;
    syncRoleUI('content');
  }
  if (sp) {
    if (state.lang === 'zh') state.style.zhPrompt = sp;
    else state.style.enPrompt = sp;
    syncRoleUI('style');
  }
  if (cp && sp) {
    switchTab('merge');
    mergePrompts();
  } else {
    switchTab('clarify');
  }

  checkHealth();
  updatePipeline();
  updateMergeDeps();
  bindGlobalPaste();
});

function getServer() {
  return (document.getElementById('server-url').value.trim() || 'http://localhost:8765').replace(/\/$/, '');
}

function getHeaders() {
  const key = (document.getElementById('api-key-input').value || '').trim();
  const h = {};
  if (key) h['X-Gemini-Key'] = key;
  return h;
}

function saveSettings() {
  localStorage.setItem('artnode_server', getServer());
  localStorage.setItem('artnode_key', document.getElementById('api-key-input').value.trim());
  checkHealth();
  toast('✅ 设置已保存');
}

async function checkHealth() {
  const pill = document.getElementById('health-pill');
  const txt = document.getElementById('health-text');
  try {
    const resp = await fetch(getServer() + '/health');
    if (!resp.ok) throw new Error(resp.statusText);
    const data = await resp.json();
    pill.className = 'health-pill ok';
    txt.textContent = `在线 · ${data.model || 'gemini'} (${data.has_server_key ? '服务端Key' : '需前端Key'})`;
  } catch {
    pill.className = 'health-pill err';
    txt.textContent = '后端未连接';
  }
}

function setLang(lang, silent = false) {
  state.lang = lang === 'en' ? 'en' : 'zh';
  document.getElementById('lang-btn-zh').classList.toggle('active', state.lang === 'zh');
  document.getElementById('lang-btn-en').classList.toggle('active', state.lang === 'en');
  syncRoleUI('content');
  syncRoleUI('style');
  if (state.reverse.result) renderReverseFromState();
  if (!silent) toast(state.lang === 'zh' ? '已切换为中文（零消耗）' : 'Switched to EN (0 API cost)');
}

function switchTab(name) {
  state.activeTab = name;
  document.querySelectorAll('.panel').forEach((p) => p.classList.remove('active'));
  const target = document.getElementById('panel-' + name);
  if (target) target.classList.add('active');

  document.querySelectorAll('.pnode').forEach((n) => n.classList.remove('viewing'));
  const pn = document.getElementById('pn-' + name);
  if (pn) pn.classList.add('viewing');

  const info = NODE_INFO[name];
  if (info) {
    document.getElementById('ni-title').textContent = info.title;
    document.getElementById('ni-body').textContent = info.body;
  }
}

function setNodeState(id, st) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove('idle', 'active', 'done');
  el.classList.add(st);
}

function updatePipeline() {
  const clDone = !!state.clarify.full;
  const cDone = !!(state.content.zhPrompt || state.content.enPrompt);
  const sDone = !!(state.style.zhPrompt || state.style.enPrompt);
  const mDone = !!document.getElementById('merged-output').value.trim();
  const rDone = !!state.reverse.result;

  setNodeState('pn-clarify', clDone ? 'done' : 'idle');
  setNodeState('pn-content', cDone ? 'done' : 'idle');
  setNodeState('pn-style', sDone ? 'done' : 'idle');
  setNodeState('pn-merge', mDone ? 'done' : 'idle');
  setNodeState('pn-reverse', rDone ? 'done' : 'idle');

  document.getElementById('conn-0').className = 'pnode-connector' + (clDone ? ' lit-cl' : '');
  document.getElementById('conn-1').className = 'pnode-connector' + (cDone ? ' lit-c' : '');
  document.getElementById('conn-2').className = 'pnode-connector' + (sDone ? ' lit-s' : '');
  document.getElementById('conn-3').className = 'pnode-connector' + (mDone ? ' lit-m' : '');
}

function updateMergeDeps() {
  const cOk = !!(state.content.zhPrompt || state.content.enPrompt);
  const sOk = !!(state.style.zhPrompt || state.style.enPrompt);
  const dc = document.getElementById('dep-c-st');
  const ds = document.getElementById('dep-s-st');
  if (dc) { dc.textContent = cOk ? '✅ 已就绪' : '未就绪'; dc.style.color = cOk ? 'var(--success)' : 'var(--muted)'; }
  if (ds) { ds.textContent = sOk ? '✅ 已就绪' : '未就绪'; ds.style.color = sOk ? 'var(--success)' : 'var(--muted)'; }
}

// ── Global Ctrl+V Image Paste ──
function bindGlobalPaste() {
  document.addEventListener('paste', (e) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (const item of items) {
      if (item.type && item.type.startsWith('image/')) {
        const file = item.getAsFile();
        if (!file) continue;
        e.preventDefault();
        if (state.activeTab === 'clarify') {
          safeCanvas.setBackgroundFile(file);
          toast('📋 已将截图垫入意图画布底图');
        } else if (state.activeTab === 'content' || state.activeTab === 'style' || state.activeTab === 'reverse') {
          setImage(state.activeTab, file);
          toast(`📋 已将截图粘贴至「${state.activeTab}」`);
        } else {
          setImage('content', file);
          switchTab('content');
          toast('📋 已将截图粘贴至「内容解析」');
        }
        break;
      }
    }
  });
}

// ── Canvas Controls (Node 1) ──
function onSafeZoneRatioChange(val) {
  if (!safeCanvas) return;
  safeCanvas.setRatio(val.includes('16:9') && !val.includes('9:16') ? '16:9' : '9:16');
}

function setCanvasMode(mode) {
  safeCanvas.setMode(mode);
  document.getElementById('mode-static-btn').classList.toggle('active', mode === 'static');
  document.getElementById('mode-dynamic-btn').classList.toggle('active', mode === 'dynamic');
}

function toggleCanvasOverlay(which) {
  if (which === 'safeZone') {
    safeCanvas.setOverlays({ safeZone: !safeCanvas.showSafeZone });
    document.getElementById('ov-sz-btn').classList.toggle('active', safeCanvas.showSafeZone);
  } else {
    safeCanvas.setOverlays({ thirds: !safeCanvas.showThirds });
    document.getElementById('ov-th-btn').classList.toggle('active', safeCanvas.showThirds);
  }
}

function onCanvasBgSelect(e) {
  const file = e.target.files[0];
  if (file) safeCanvas.setBackgroundFile(file);
  e.target.value = '';
}

function clearCanvasBoxes() {
  safeCanvas.clearBoxes();
}

function renderAnchorList() {
  const listEl = document.getElementById('anchor-list');
  const warnEl = document.getElementById('sz-warning');
  warnEl.classList.toggle('show', safeCanvas.hasOutOfBounds());
  listEl.innerHTML = '';

  safeCanvas.boxes.forEach((box) => {
    const oob = safeCanvas.isOutOfSafeZone(box);
    const row = document.createElement('div');
    row.className = 'anchor-item' + (oob ? ' oob' : '');

    const badge = document.createElement('span');
    badge.className = 'anchor-badge ' + box.type;
    badge.textContent = box.type === 'static' ? '静态' : 'Spine';

    const input = document.createElement('input');
    input.value = box.label;
    input.oninput = () => safeCanvas.renameBox(box.id, input.value);

    const coord = document.createElement('span');
    coord.className = 'anchor-coord';
    coord.textContent = `Y:${Math.round(box.y1 * 100)}-${Math.round(box.y2 * 100)}%`;

    const del = document.createElement('button');
    del.className = 'anchor-del';
    del.textContent = '✕';
    del.onclick = () => safeCanvas.removeBox(box.id);

    row.appendChild(badge);
    row.appendChild(input);
    row.appendChild(coord);
    row.appendChild(del);
    listEl.appendChild(row);
  });
}

// ── Drag & Drop + Preview Inspector ──
function onDragOver(e, role) { e.preventDefault(); document.getElementById(role + '-zone').classList.add('dragover'); }
function onDragLeave(role) { document.getElementById(role + '-zone').classList.remove('dragover'); }
function onDrop(e, role) {
  e.preventDefault();
  document.getElementById(role + '-zone').classList.remove('dragover');
  const file = e.dataTransfer.files[0];
  if (file && file.type.startsWith('image/')) setImage(role, file);
}
function onFileSelect(e, role) {
  const file = e.target.files[0];
  if (file) setImage(role, file);
}

function setImage(role, file) {
  state[role].file = file;
  const reader = new FileReader();
  reader.onload = (ev) => {
    document.getElementById(role + '-preview').src = ev.target.result;
    document.getElementById(role + '-stage').classList.add('has-img');
    document.getElementById(role + '-placeholder').style.display = 'none';
    const tools = document.getElementById(role + '-inspector-tools');
    if (tools) tools.style.display = 'flex';
  };
  reader.readAsDataURL(file);

  const btn = document.getElementById('btn-' + role);
  if (btn) btn.disabled = false;

  // Instant local Pillow palette & value check (0 API cost)
  fetchLocalPalette(role, file);
}

async function fetchLocalPalette(role, file) {
  try {
    const fd = new FormData();
    fd.append('image', file);
    const resp = await fetch(getServer() + '/palette', { method: 'POST', body: fd });
    if (!resp.ok) return;
    const data = await resp.json();
    renderInspectorStats(role, data.palette, data.value_stats);
  } catch { /* ignore if backend offline */ }
}

function renderInspectorStats(role, palette, valueStats) {
  const palEl = document.getElementById(role + '-palette-bar');
  const valEl = document.getElementById(role + '-value-bar');
  window.ArtNodeCanvas.renderPaletteBar(palEl, palette, (hex) => {
    navigator.clipboard.writeText(hex).then(() => toast(`📋 已复制色码 ${hex}`));
  });
  window.ArtNodeCanvas.renderValueBar(valEl, valueStats);
}

function togglePreviewOverlay(role, type, btn) {
  const el = document.getElementById(`${role}-ov-${type}`);
  if (!el) return;
  const on = el.classList.toggle('on');
  btn.classList.toggle('active', on);
}

function togglePreviewGray(role, btn) {
  const stage = document.getElementById(`${role}-stage`);
  if (!stage) return;
  const on = stage.classList.toggle('grayscale');
  btn.classList.toggle('active', on);
}

// ── Node 1: Clarify ──
async function doClarify() {
  const subject = document.getElementById('cl-subject').value.trim();
  if (!subject) { toast('❌ 请至少填写「画面主题」', true); return; }

  const btn = document.getElementById('btn-clarify');
  const spin = document.getElementById('spin-clarify');
  btn.disabled = true; spin.classList.add('active');
  setNodeState('pn-clarify', 'active');

  const fd = new FormData();
  fd.append('subject', subject);
  fd.append('static_clues', document.getElementById('cl-static-clues').value.trim());
  fd.append('dynamic_clues', document.getElementById('cl-dynamic-clues').value.trim());
  fd.append('safe_zone', document.getElementById('cl-safe-zone').value);
  fd.append('style', document.getElementById('cl-style').value);
  fd.append('mood', document.getElementById('cl-mood').value.trim());
  fd.append('composition', document.getElementById('cl-composition').value);
  fd.append('lighting', document.getElementById('cl-lighting').value.trim());
  fd.append('negative', document.getElementById('cl-negative').value.trim());
  fd.append('extra', document.getElementById('cl-extra').value.trim());
  fd.append('canvas_annotations', safeCanvas.exportAnnotations(state.lang));
  fd.append('lang', state.lang);

  try {
    const resp = await fetch(getServer() + '/clarify', {
      method: 'POST',
      headers: getHeaders(),
      body: fd,
    });
    if (!resp.ok) throw new Error((await resp.json().catch(() => ({}))).detail || resp.statusText);
    const data = await resp.json();
    state.clarify = {
      full: data.result || '',
      pure: data.pure_content_prompt || data.result || '',
      negative: data.negative_prompt || '',
    };
    document.getElementById('cl-result-text').value = state.clarify.full;
    document.getElementById('cl-pure-text').value = state.clarify.pure;
    document.getElementById('cl-result-card').style.display = 'block';
    updatePipeline();
    toast('✅ 意图整理完成');
  } catch (e) {
    setNodeState('pn-clarify', 'idle');
    toast('❌ 失败: ' + e.message, true);
  } finally {
    btn.disabled = false; spin.classList.remove('active');
  }
}

function clearClarify() {
  ['cl-subject', 'cl-static-clues', 'cl-dynamic-clues', 'cl-mood', 'cl-lighting', 'cl-negative', 'cl-extra'].forEach((id) => {
    document.getElementById(id).value = '';
  });
  document.getElementById('cl-style').value = '';
  document.getElementById('cl-composition').value = '';
  document.getElementById('cl-result-card').style.display = 'none';
  state.clarify = { full: '', pure: '', negative: '' };
  safeCanvas.clearBoxes();
  safeCanvas.clearBackground();
  updatePipeline();
}

function copyClarify() {
  copyText('cl-result-text');
}

function useClarifyAsPrompt() {
  const pure = document.getElementById('cl-pure-text').value.trim() || state.clarify.pure;
  if (!pure) return;
  if (state.lang === 'zh') state.content.zhPrompt = pure;
  else state.content.enPrompt = pure;

  if (state.clarify.negative) {
    document.getElementById('merged-negative').value = state.clarify.negative;
  }
  syncRoleUI('content');
  updatePipeline();
  updateMergeDeps();
  switchTab('content');
  toast('✅ 已导入纯净内容至节点 2（无风格污染）');
}

// ── Node 2 & 3: Analyze ──
async function analyze(role) {
  const file = state[role].file;
  if (!file) return;
  const btn = document.getElementById('btn-' + role);
  const spin = document.getElementById('spin-' + role);
  btn.disabled = true; spin.classList.add('active');
  setNodeState('pn-' + role, 'active');

  try {
    const fd = new FormData();
    fd.append('image', file);
    fd.append('role', role);
    fd.append('lang', state.lang);
    const resp = await fetch(getServer() + '/analyze', {
      method: 'POST',
      headers: getHeaders(),
      body: fd,
    });
    if (!resp.ok) throw new Error((await resp.json().catch(() => ({}))).detail || resp.statusText);
    const data = await resp.json();

    state[role].zhPrompt = data.zh_prompt || '';
    state[role].enPrompt = data.en_prompt || '';
    state[role].dimsZh = data.dimensions_zh || {};
    state[role].dimsEn = data.dimensions_en || {};
    state[role].purityZh = data.purity_zh || null;
    state[role].purityEn = data.purity_en || null;
    state[role].palette = data.palette || [];
    state[role].valueStats = data.value_stats || null;

    renderInspectorStats(role, data.palette, data.value_stats);
    syncRoleUI(role);
    updatePipeline();
    updateMergeDeps();
    toast('✅ ' + (role === 'content' ? '内容图' : '风格图') + '解析完成');
  } catch (e) {
    setNodeState('pn-' + role, 'idle');
    toast('❌ 分析失败: ' + e.message, true);
  } finally {
    btn.disabled = false; spin.classList.remove('active');
  }
}

function getActivePrompt(role) {
  const r = state[role];
  return state.lang === 'zh' ? (r.zhPrompt || r.enPrompt) : (r.enPrompt || r.zhPrompt);
}

function syncRoleUI(role) {
  const prefix = role === 'content' ? 'cp' : 'sp';
  const badge = document.getElementById(role === 'content' ? 'c-done-badge' : 's-done-badge');
  const prompt = getActivePrompt(role);

  if (!prompt) {
    document.getElementById(prefix + '-empty').style.display = 'block';
    document.getElementById(prefix + '-result-area').style.display = 'none';
    if (badge) badge.style.display = 'none';
    return;
  }

  document.getElementById(prefix + '-empty').style.display = 'none';
  document.getElementById(prefix + '-result-area').style.display = 'block';
  document.getElementById(prefix + '-text').value = prompt;
  if (badge) badge.style.display = 'inline';

  const purity = state.lang === 'zh' ? state[role].purityZh : state[role].purityEn;
  renderPurityBar(role, purity);
  renderDimCards(role);
}

function onPromptManualEdit(role) {
  const prefix = role === 'content' ? 'cp' : 'sp';
  const val = document.getElementById(prefix + '-text').value;
  if (state.lang === 'zh') state[role].zhPrompt = val;
  else state[role].enPrompt = val;
  updatePipeline();
  updateMergeDeps();
}

function renderPurityBar(role, purity) {
  const prefix = role === 'content' ? 'cp' : 'sp';
  const bar = document.getElementById(prefix + '-purity-bar');
  if (!purity) { bar.style.display = 'none'; return; }
  bar.style.display = 'flex';
  bar.innerHTML = '';

  if (purity.clean) {
    bar.className = 'purity-bar clean';
    bar.textContent = `✓ 解耦纯度 ${purity.score}/100（零跨维污染）`;
  } else {
    bar.className = 'purity-bar warn';
    const terms = (purity.warnings || []).map((w) => w.term).join('、');
    const txt = document.createElement('span');
    txt.innerHTML = `⚠ 纯度 ${purity.score}/100 · 检测到潜在污染词：<span class="purity-terms"></span>`;
    txt.querySelector('.purity-terms').textContent = terms;

    const btn = document.createElement('button');
    btn.className = 'btn btn-sm btn-warn';
    btn.style.marginLeft = 'auto';
    btn.textContent = '✨ 一键清洗去污染';
    btn.onclick = () => cleanPollution(role);

    bar.appendChild(txt);
    bar.appendChild(btn);
  }
}

async function cleanPollution(role) {
  const prefix = role === 'content' ? 'cp' : 'sp';
  const text = document.getElementById(prefix + '-text').value.trim();
  if (!text) return;

  try {
    const fd = new FormData();
    fd.append('text', text);
    fd.append('role', role);
    fd.append('lang', state.lang);
    const resp = await fetch(getServer() + '/clean-pollution', { method: 'POST', body: fd });
    if (!resp.ok) throw new Error();
    const data = await resp.json();

    if (state.lang === 'zh') {
      state[role].zhPrompt = data.cleaned_text;
      state[role].purityZh = data.purity_after;
    } else {
      state[role].enPrompt = data.cleaned_text;
      state[role].purityEn = data.purity_after;
    }
    syncRoleUI(role);
    toast(`✨ 已清除 ${data.removed_terms.length} 处污染词`);
  } catch {
    toast('❌ 清洗失败', true);
  }
}

function renderDimCards(role) {
  const prefix = role === 'content' ? 'cp' : 'sp';
  const container = document.getElementById(prefix + '-dim-cards');
  container.innerHTML = '';

  const dims = state.lang === 'zh' ? state[role].dimsZh : state[role].dimsEn;
  if (!dims || !Object.keys(dims).length) return;

  const meta = (role === 'content' ? CONTENT_DIMS_META : STYLE_DIMS_META)[state.lang];
  meta.forEach(([key, label]) => {
    const val = dims[key] || '';
    const enabled = state[role].enabledDims.has(key);

    const card = document.createElement('div');
    card.className = 'dim-card' + (enabled ? '' : ' disabled');

    const head = document.createElement('div');
    head.className = 'dim-card-head';

    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = enabled;
    cb.onchange = () => {
      if (cb.checked) state[role].enabledDims.add(key);
      else state[role].enabledDims.delete(key);
      card.classList.toggle('disabled', !cb.checked);
    };

    const lbl = document.createElement('span');
    lbl.textContent = label;
    head.appendChild(cb);
    head.appendChild(lbl);

    const ta = document.createElement('textarea');
    ta.value = val;
    ta.oninput = () => { dims[key] = ta.value; };

    card.appendChild(head);
    card.appendChild(ta);
    container.appendChild(card);
  });
}

function recomposeFromDims(role) {
  const dims = state.lang === 'zh' ? state[role].dimsZh : state[role].dimsEn;
  const meta = (role === 'content' ? CONTENT_DIMS_META : STYLE_DIMS_META)[state.lang];
  const sep = state.lang === 'zh' ? '，' : ', ';
  const pieces = [];
  meta.forEach(([key]) => {
    if (state[role].enabledDims.has(key)) {
      const v = (dims[key] || '').trim().replace(/[。.，,]+$/, '');
      if (v) pieces.push(v);
    }
  });
  if (!pieces.length) { toast('❌ 请至少保留一个维度', true); return; }
  const merged = pieces.join(sep);
  if (state.lang === 'zh') state[role].zhPrompt = merged;
  else state[role].enPrompt = merged;
  syncRoleUI(role);
  toast('🧩 已按选中维度重新拼装 Prompt');
}

// ── Node 4: Multi-Engine Merge Compiler ──
function selectEngine(engine, btn) {
  state.engine = engine;
  document.querySelectorAll('.engine-tab').forEach((b) => b.classList.remove('active'));
  btn.classList.add('active');
}

async function mergePrompts() {
  const cp = getActivePrompt('content').trim();
  const sp = getActivePrompt('style').trim();
  if (!cp || !sp) { toast('❌ 请先完成内容端与风格端解析', true); return; }

  setNodeState('pn-merge', 'active');
  const ratio = document.getElementById('merge-ratio').value;
  const neg = document.getElementById('merged-negative').value.trim();
  const cDims = state.lang === 'zh' ? state.content.dimsZh : state.content.dimsEn;
  const sDims = state.lang === 'zh' ? state.style.dimsZh : state.style.dimsEn;

  try {
    const fd = new FormData();
    fd.append('content_prompt', cp);
    fd.append('style_prompt', sp);
    fd.append('lang', state.lang);
    fd.append('engine', state.engine);
    fd.append('aspect_ratio', ratio);
    fd.append('negative_prompt', neg);
    if (cDims && Object.keys(cDims).length) fd.append('content_dims', JSON.stringify(cDims));
    if (sDims && Object.keys(sDims).length) fd.append('style_dims', JSON.stringify(sDims));

    const resp = await fetch(getServer() + '/merge', { method: 'POST', body: fd });
    if (!resp.ok) throw new Error();
    const data = await resp.json();

    document.getElementById('merged-output').value = data.compiled_prompt;
    document.getElementById('merged-negative').value = data.negative_prompt || '';
    updatePipeline();
    toast(`✅ 已按 [${state.engine.toUpperCase()}] 编译完成`);
  } catch {
    // Offline fallback identical to backend prompts.py
    const cleanC = cp.replace(/[。.]+$/, '').trim();
    const cleanS = sp.replace(/[。.]+$/, '').trim();
    const fallback = state.lang === 'zh'
      ? `${cleanC}，呈现为以下风格：${cleanS}。保留参考原图的构图、主体身份、相机角度与空间布局；仅应用参考风格图的美术风格、配色、光影与质感。不要改变画面中出现的物体——只改变它们的呈现方式。`
      : `${cleanC}, rendered in the following style: ${cleanS}. Preserve the original composition, subject identity, camera angle and spatial layout from the content reference. Apply only the art style, color, lighting and texture from the style reference. Do not change what objects appear in the image — only how they look.`;
    document.getElementById('merged-output').value = fallback;
    updatePipeline();
    toast('✅ 本地兜底合并完成');
  }
}

// ── Node 5: Concurrent Reverse ──
async function doReverse() {
  const file = state.reverse.file;
  if (!file) return;
  const btn = document.getElementById('btn-reverse');
  const spin = document.getElementById('spin-reverse');
  btn.disabled = true; spin.classList.add('active');
  setNodeState('pn-reverse', 'active');

  const mode = document.querySelector('input[name="rev-mode"]:checked').value;
  const fd = new FormData();
  fd.append('image', file);
  fd.append('mode', mode);
  fd.append('lang', state.lang);
  fd.append('engine', state.engine);
  fd.append('aspect_ratio', document.getElementById('merge-ratio').value);

  try {
    const resp = await fetch(getServer() + '/reverse', {
      method: 'POST',
      headers: getHeaders(),
      body: fd,
    });
    if (!resp.ok) throw new Error((await resp.json().catch(() => ({}))).detail || resp.statusText);
    const data = await resp.json();
    state.reverse.result = data;

    renderInspectorStats('reverse', data.palette, data.value_stats);
    renderReverseFromState();
    updatePipeline();
    toast('✅ 并发反向提词完成');
  } catch (e) {
    setNodeState('pn-reverse', 'idle');
    toast('❌ 生成失败: ' + e.message, true);
  } finally {
    btn.disabled = false; spin.classList.remove('active');
  }
}

function renderReverseFromState() {
  const r = state.reverse.result;
  if (!r) return;
  document.getElementById('rp-empty').style.display = 'none';
  document.getElementById('rp-result').style.display = 'block';
  document.getElementById('r-done-badge').style.display = 'inline';

  const cData = r.content_data;
  const sData = r.style_data;
  const cp = cData ? (state.lang === 'zh' ? cData.zh_prompt : cData.en_prompt) : r.content_prompt;
  const sp = sData ? (state.lang === 'zh' ? sData.zh_prompt : sData.en_prompt) : r.style_prompt;

  if (r.mode === 'both' && cp && sp) {
    document.getElementById('rp-both-section').style.display = 'block';
    document.getElementById('rp-content').textContent = cp;
    document.getElementById('rp-style').textContent = sp;
    document.getElementById('rp-final').value = r.final_prompt;
  } else {
    document.getElementById('rp-both-section').style.display = 'none';
    document.getElementById('rp-final').value = cp || sp || r.final_prompt;
  }
}

function sendReverseToWorkflow() {
  const r = state.reverse.result;
  if (!r) return;
  if (r.content_data) {
    state.content.zhPrompt = r.content_data.zh_prompt || '';
    state.content.enPrompt = r.content_data.en_prompt || '';
    state.content.dimsZh = r.content_data.dimensions_zh || {};
    state.content.dimsEn = r.content_data.dimensions_en || {};
    syncRoleUI('content');
  }
  if (r.style_data) {
    state.style.zhPrompt = r.style_data.zh_prompt || '';
    state.style.enPrompt = r.style_data.en_prompt || '';
    state.style.dimsZh = r.style_data.dimensions_zh || {};
    state.style.dimsEn = r.style_data.dimensions_en || {};
    syncRoleUI('style');
  }
  updatePipeline();
  updateMergeDeps();
  switchTab('merge');
  toast('✅ 已导入工作流，可直接切换引擎编译');
}

// ── Clear & Copy ──
function clearAll() {
  clearClarify();
  ['content', 'style'].forEach((role) => {
    state[role].file = null;
    state[role].zhPrompt = '';
    state[role].enPrompt = '';
    state[role].dimsZh = {};
    state[role].dimsEn = {};
    state[role].purityZh = null;
    state[role].purityEn = null;
    state[role].palette = [];
    state[role].valueStats = null;
    document.getElementById(role + '-file-input').value = '';
    document.getElementById(role + '-stage').classList.remove('has-img', 'grayscale');
    document.getElementById(role + '-placeholder').style.display = 'block';
    document.getElementById(role + '-inspector-tools').style.display = 'none';
    document.getElementById(role + '-palette-bar').innerHTML = '';
    document.getElementById(role + '-value-bar').innerHTML = '';
    document.getElementById('btn-' + role).disabled = true;
    syncRoleUI(role);
  });

  state.reverse = { file: null, result: null };
  document.getElementById('reverse-file-input').value = '';
  document.getElementById('reverse-stage').classList.remove('has-img', 'grayscale');
  document.getElementById('reverse-placeholder').style.display = 'block';
  document.getElementById('reverse-inspector-tools').style.display = 'none';
  document.getElementById('reverse-palette-bar').innerHTML = '';
  document.getElementById('reverse-value-bar').innerHTML = '';
  document.getElementById('btn-reverse').disabled = true;
  document.getElementById('rp-empty').style.display = 'block';
  document.getElementById('rp-result').style.display = 'none';
  document.getElementById('r-done-badge').style.display = 'none';

  document.getElementById('merged-output').value = '';
  document.getElementById('merged-negative').value = '';
  updatePipeline();
  updateMergeDeps();
  toast('已清空全部节点');
}

function copyText(elId) {
  const el = document.getElementById(elId);
  const val = (el.value !== undefined ? el.value : el.textContent) || '';
  if (!val.trim()) { toast('❌ 没有可复制的内容', true); return; }
  navigator.clipboard.writeText(val).then(() => toast('📋 已复制到剪贴板'));
}

let _toastTimer;
function toast(msg, isErr = false) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.borderColor = isErr ? 'var(--err)' : 'var(--border)';
  el.classList.add('show');
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => el.classList.remove('show'), 2800);
}
