"""Self-contained Web Console HTML/CSS/JS for SameProject (zero external CDN dependencies)."""

WEB_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SameProject 控制台</title>
<script>
(function(){
  try {
    var t = localStorage.getItem('sameproject_theme') || 'system';
    if (t === 'dark' || t === 'light') document.documentElement.setAttribute('data-theme', t);
  } catch(e) {}
})();
</script>
<style>
  :root {
    --bg: #f6f7f9;
    --surface: #ffffff;
    --surface-2: #f1f3f6;
    --border: #e2e6ec;
    --text: #18202c;
    --muted: #64748b;
    --primary: #2563eb;
    --primary-hover: #1d4ed8;
    --primary-soft: #eff6ff;
    --primary-badge: #dbeafe;
    --danger: #dc2626;
    --danger-border: #fecaca;
    --danger-bg: #fef2f2;
    --success: #16a34a;
    --warn: #d97706;
    --quote-text: #334155;
    --banner-bg: #eff6ff;
    --banner-border: #bfdbfe;
    --banner-text: #1e3a8a;
    --chip-add-bg: #dcfce7; --chip-add-fg: #166534;
    --chip-mod-bg: #dbeafe; --chip-mod-fg: #1e40af;
    --chip-ren-bg: #fef3c7; --chip-ren-fg: #92400e;
    --chip-del-bg: #fee2e2; --chip-del-fg: #991b1b;
    --checker-a: #f1f5f9; --checker-b: #ffffff;
    --shadow: 0 10px 30px rgba(15,23,42,.06);
    --radius: 10px;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  }
  [data-theme="dark"] {
    --bg: #0b0f17;
    --surface: #131a26;
    --surface-2: #1c2536;
    --border: #263247;
    --text: #e6edf7;
    --muted: #94a3b8;
    --primary: #3b82f6;
    --primary-hover: #60a5fa;
    --primary-soft: #172554;
    --primary-badge: #1e3a8a;
    --danger: #f87171;
    --danger-border: #7f1d1d;
    --danger-bg: #2a1215;
    --success: #22c55e;
    --warn: #f59e0b;
    --quote-text: #cbd5e1;
    --banner-bg: #172554;
    --banner-border: #1d4ed8;
    --banner-text: #bfdbfe;
    --chip-add-bg: #14532d; --chip-add-fg: #86efac;
    --chip-mod-bg: #1e3a8a; --chip-mod-fg: #93c5fd;
    --chip-ren-bg: #78350f; --chip-ren-fg: #fde68a;
    --chip-del-bg: #7f1d1d; --chip-del-fg: #fca5a5;
    --checker-a: #1e293b; --checker-b: #0f172a;
    --shadow: 0 10px 30px rgba(0,0,0,.45);
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --bg: #0b0f17;
      --surface: #131a26;
      --surface-2: #1c2536;
      --border: #263247;
      --text: #e6edf7;
      --muted: #94a3b8;
      --primary: #3b82f6;
      --primary-hover: #60a5fa;
      --primary-soft: #172554;
      --primary-badge: #1e3a8a;
      --danger: #f87171;
      --danger-border: #7f1d1d;
      --danger-bg: #2a1215;
      --success: #22c55e;
      --warn: #f59e0b;
      --quote-text: #cbd5e1;
      --banner-bg: #172554;
      --banner-border: #1d4ed8;
      --banner-text: #bfdbfe;
      --chip-add-bg: #14532d; --chip-add-fg: #86efac;
      --chip-mod-bg: #1e3a8a; --chip-mod-fg: #93c5fd;
      --chip-ren-bg: #78350f; --chip-ren-fg: #fde68a;
      --chip-del-bg: #7f1d1d; --chip-del-fg: #fca5a5;
      --checker-a: #1e293b; --checker-b: #0f172a;
      --shadow: 0 10px 30px rgba(0,0,0,.45);
    }
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: var(--sans); background: var(--bg); color: var(--text); font-size: 14px; line-height: 1.6; }
  button, input, textarea, select { font: inherit; }
  button { cursor: pointer; border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 7px; padding: 6px 12px; transition: .15s; }
  button:hover { background: var(--surface-2); }
  button.primary { background: var(--primary); border-color: var(--primary); color: #fff; }
  button.primary:hover { background: var(--primary-hover); }
  button.danger { color: var(--danger); border-color: var(--danger-border); }
  button.danger:hover { background: var(--danger-bg); }
  button.sm { padding: 4px 9px; font-size: 12px; }
  input[type=text], input[type=password], textarea, select {
    width: 100%; border: 1px solid var(--border); border-radius: 7px; padding: 8px 11px; background: var(--surface); color: var(--text);
  }
  select { width: auto; }
  input:focus, textarea:focus, select:focus { outline: 2px solid #93c5fd; border-color: var(--primary); }
  .hidden { display: none !important; }

  /* Login screen */
  #login-view { min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 20px; position: relative; }
  .login-theme { position: fixed; top: 16px; right: 16px; }
  .login-card { width: 100%; max-width: 380px; background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 28px; box-shadow: var(--shadow); }
  .login-card h1 { margin: 0 0 6px; font-size: 20px; }
  .login-card p { margin: 0 0 20px; color: var(--muted); font-size: 13px; }
  .field { margin-bottom: 14px; }
  .field label { display: block; font-size: 12px; font-weight: 600; color: var(--muted); margin-bottom: 5px; }
  .err { color: var(--danger); font-size: 12px; margin-top: 8px; }

  /* App shell */
  #app-view { display: flex; flex-direction: column; height: 100vh; }
  header {
    height: 54px; background: var(--surface); border-bottom: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; padding: 0 18px; flex-shrink: 0; gap: 12px;
  }
  .brand { font-weight: 700; font-size: 16px; display: flex; align-items: center; gap: 8px; }
  .brand-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--success); display: inline-block; }
  .tabs { display: flex; gap: 4px; }
  .tab { border: none; background: transparent; padding: 7px 13px; border-radius: 7px; color: var(--muted); font-weight: 500; }
  .tab.active { background: var(--primary-soft); color: var(--primary); }
  .user-bar { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--muted); }

  main { flex: 1; display: flex; overflow: hidden; }
  .sidebar {
    width: 280px; background: var(--surface); border-right: 1px solid var(--border);
    display: flex; flex-direction: column; flex-shrink: 0; overflow: hidden;
  }
  .side-sec { padding: 12px; border-bottom: 1px solid var(--border); }
  .side-title { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; }
  .proj-list { max-height: 180px; overflow-y: auto; display: flex; flex-direction: column; gap: 3px; }
  .proj-item { padding: 7px 10px; border-radius: 7px; cursor: pointer; display: flex; justify-content: space-between; align-items: center; }
  .proj-item:hover { background: var(--surface-2); }
  .proj-item.active { background: var(--primary-soft); color: var(--primary); font-weight: 600; }
  .badge { font-size: 11px; padding: 1px 6px; border-radius: 99px; background: var(--surface-2); color: var(--muted); }
  .proj-item.active .badge { background: var(--primary-badge); color: var(--primary); }

  .file-tree { flex: 1; overflow-y: auto; padding: 8px 10px 20px; }
  .tree-dir { font-size: 12px; font-weight: 600; color: var(--muted); padding: 6px 6px 2px; margin-top: 4px; word-break: break-all; }
  .tree-file {
    padding: 5px 8px; border-radius: 6px; cursor: pointer; display: flex; justify-content: space-between;
    align-items: center; gap: 6px; font-size: 13px; word-break: break-all;
  }
  .tree-file:hover { background: var(--surface-2); }
  .tree-file.active { background: var(--primary-soft); color: var(--primary); font-weight: 500; }
  .tree-size { font-size: 11px; color: var(--muted); flex-shrink: 0; }

  .content { flex: 1; display: flex; flex-direction: column; overflow: hidden; background: var(--bg); }
  .toolbar {
    padding: 10px 18px; background: var(--surface); border-bottom: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
  }
  .filepath { font-family: var(--mono); font-size: 13px; font-weight: 600; word-break: break-all; }
  .actions { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .viewer { flex: 1; overflow-y: auto; padding: 20px 24px; }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 22px 26px; max-width: 980px; margin: 0 auto; }
  .empty { text-align: center; color: var(--muted); padding: 60px 20px; }

  /* Markdown rendering */
  .md h1 { font-size: 24px; border-bottom: 1px solid var(--border); padding-bottom: 8px; margin-top: 0; }
  .md h2 { font-size: 19px; margin-top: 24px; border-bottom: 1px solid var(--surface-2); padding-bottom: 4px; }
  .md h3 { font-size: 16px; margin-top: 18px; }
  .md p { margin: 10px 0; }
  .md ul, .md ol { padding-left: 22px; }
  .md blockquote { margin: 12px 0; padding: 6px 14px; border-left: 3px solid var(--primary); background: var(--surface-2); color: var(--quote-text); border-radius: 0 6px 6px 0; }
  .md a { color: var(--primary); }
  .md code { font-family: var(--mono); font-size: 12.5px; background: var(--surface-2); padding: 2px 5px; border-radius: 4px; }
  .md pre { background: #0f172a; color: #e2e8f0; padding: 14px 16px; border-radius: 8px; overflow-x: auto; font-size: 12.5px; }
  .md pre code { background: none; color: inherit; padding: 0; }
  .md table { width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 13px; }
  .md th, .md td { border: 1px solid var(--border); padding: 7px 10px; text-align: left; }
  .md th { background: var(--surface-2); }
  .md img { max-width: 100%; border-radius: 8px; border: 1px solid var(--border); margin: 8px 0; }
  .code-view { font-family: var(--mono); font-size: 12.5px; white-space: pre-wrap; word-break: break-word; background: #0f172a; color: #e2e8f0; padding: 16px; border-radius: 8px; overflow-x: auto; }
  .img-preview { text-align: center; }
  .img-preview img { max-width: 100%; max-height: 70vh; border-radius: 8px; border: 1px solid var(--border); background: repeating-conic-gradient(var(--checker-a) 0% 25%, var(--checker-b) 0% 50%) 50%/16px 16px; }
  .editor-area { width: 100%; min-height: 62vh; font-family: var(--mono); font-size: 13px; line-height: 1.55; resize: vertical; }

  /* Full page panels (History, Logs, Tokens) */
  .panel { flex: 1; overflow-y: auto; padding: 22px; }
  .panel-inner { max-width: 1020px; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }
  .row-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px 18px; }
  .meta { font-size: 12px; color: var(--muted); display: flex; gap: 12px; flex-wrap: wrap; align-items: center; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
  .chip { font-size: 12px; padding: 2px 8px; border-radius: 6px; font-family: var(--mono); }
  .chip.add { background: var(--chip-add-bg); color: var(--chip-add-fg); }
  .chip.mod { background: var(--chip-mod-bg); color: var(--chip-mod-fg); }
  .chip.ren { background: var(--chip-ren-bg); color: var(--chip-ren-fg); }
  .chip.del { background: var(--chip-del-bg); color: var(--chip-del-fg); }
  .banner { background: var(--banner-bg); border: 1px solid var(--banner-border); color: var(--banner-text); border-radius: 8px; padding: 10px 14px; font-size: 13px; display: flex; justify-content: space-between; align-items: center; gap: 10px; }
  .token-box { background: #0f172a; color: #86efac; padding: 12px 14px; border-radius: 8px; font-family: var(--mono); font-size: 13px; word-break: break-all; margin: 10px 0; }
  .grid-2 { display: grid; grid-template-columns: 1fr auto; gap: 10px; align-items: center; }
  .toast { position: fixed; bottom: 18px; right: 18px; background: #18202c; color: #fff; padding: 10px 16px; border-radius: 8px; font-size: 13px; z-index: 999; box-shadow: 0 8px 20px rgba(0,0,0,.2); }

  @media (max-width: 780px) {
    main { flex-direction: column; }
    .sidebar { width: 100%; max-height: 36vh; border-right: none; border-bottom: 1px solid var(--border); }
    header { height: auto; padding: 8px 12px; flex-wrap: wrap; }
  }
</style>
</head>
<body>
<div id="login-view" class="hidden">
  <button class="sm login-theme theme-toggle" type="button" title="切换浅色/深色/跟随系统"></button>
  <div class="login-card">
    <h1>SameProject</h1>
    <p id="login-subtitle">私有跨设备项目同步与文档控制台</p>
    <form id="login-form">
      <div id="cred-fields">
        <div class="field"><label>用户名</label><input id="u-input" type="text" autocomplete="username" placeholder="输入管理员账号"></div>
        <div class="field"><label>密码</label><input id="p-input" type="password" autocomplete="current-password" placeholder="输入密码"></div>
      </div>
      <div id="token-field" class="field hidden">
        <label>访问令牌（SAMEPROJECT_TOKEN）</label>
        <input id="t-input" type="password" placeholder="粘贴令牌登录">
      </div>
      <button type="submit" class="primary" style="width:100%;padding:9px">登录控制台</button>
      <div id="login-err" class="err hidden"></div>
    </form>
  </div>
</div>

<div id="app-view" class="hidden">
  <header>
    <div class="brand"><span class="brand-dot"></span> SameProject</div>
    <div class="tabs">
      <button class="tab active" data-tab="files">文件与阅读</button>
      <button class="tab" data-tab="history">历史快照</button>
      <button class="tab" data-tab="logs">同步日志</button>
      <button class="tab" data-tab="tokens">设备与令牌</button>
    </div>
    <div class="user-bar">
      <button class="sm theme-toggle" type="button" title="切换浅色/深色/跟随系统"></button>
      <span id="whoami"></span>
      <button class="sm" id="logout-btn">退出</button>
    </div>
  </header>

  <!-- Files & Reader -->
  <main id="tab-files">
    <aside class="sidebar">
      <div class="side-sec">
        <div class="side-title"><span>项目列表</span><button class="sm" id="new-proj-btn">+ 新建</button></div>
        <div id="proj-list" class="proj-list"></div>
      </div>
      <div class="side-sec" style="padding:8px 12px">
        <input id="file-filter" type="text" placeholder="搜索文件名..." style="padding:6px 9px;font-size:12px">
      </div>
      <div id="file-tree" class="file-tree"></div>
    </aside>
    <section class="content">
      <div id="snapshot-banner" class="banner hidden" style="margin:10px 18px 0">
        <span id="snapshot-banner-text"></span>
        <div style="display:flex;gap:6px">
          <button class="sm primary" id="restore-snap-btn">整项目恢复到此快照</button>
          <button class="sm" id="exit-snap-btn">返回最新版</button>
        </div>
      </div>
      <div class="toolbar">
        <div class="filepath" id="cur-filepath">请选择左侧项目与文件</div>
        <div class="actions">
          <button class="sm" id="new-file-btn">+ 新建文档</button>
          <button class="sm" id="upload-btn">上传文件</button>
          <input id="upload-input" type="file" multiple class="hidden">
          <button class="sm hidden" id="edit-btn">编辑</button>
          <button class="sm primary hidden" id="save-btn">保存并同步</button>
          <button class="sm hidden" id="cancel-edit-btn">取消</button>
          <button class="sm hidden" id="rename-btn">重命名</button>
          <button class="sm hidden" id="restore-file-btn">恢复此单文件</button>
          <button class="sm hidden" id="dl-btn">下载</button>
          <button class="sm danger hidden" id="del-btn">删除</button>
        </div>
      </div>
      <div id="viewer" class="viewer"><div class="empty">从左侧选择一个项目和文件开始阅读或管理</div></div>
    </section>
  </main>

  <!-- History & Snapshots -->
  <section id="tab-history" class="panel hidden">
    <div class="panel-inner">
      <div class="grid-2">
        <h2 style="margin:0;font-size:18px">版本历史与快照回滚</h2>
        <select id="hist-proj-select" style="padding:6px 10px;border-radius:7px;border:1px solid var(--border)"></select>
      </div>
      <div id="hist-list"></div>
    </div>
  </section>

  <!-- Sync Logs -->
  <section id="tab-logs" class="panel hidden">
    <div class="panel-inner">
      <div class="grid-2">
        <h2 style="margin:0;font-size:18px">全站同步日志</h2>
        <button class="sm" id="refresh-logs-btn">刷新日志</button>
      </div>
      <div id="logs-list"></div>
    </div>
  </section>

  <!-- Devices & Tokens -->
  <section id="tab-tokens" class="panel hidden">
    <div class="panel-inner">
      <div class="row-card" id="password-card">
        <h3 style="margin:0 0 8px">修改登录密码</h3>
        <p style="margin:0 0 12px;color:var(--muted);font-size:13px">修改后立即生效（持久化保存，重启容器不丢失），其他浏览器会话将自动退出。</p>
        <form id="pwd-form" style="display:grid;gap:10px;max-width:420px">
          <input id="cur-pwd" type="password" autocomplete="current-password" placeholder="当前密码" required>
          <input id="new-pwd" type="password" autocomplete="new-password" placeholder="新密码（至少 8 位）" required minlength="8">
          <input id="new-pwd2" type="password" autocomplete="new-password" placeholder="再次确认新密码" required minlength="8">
          <div style="display:flex;align-items:center;gap:10px">
            <button type="submit" class="primary">保存新密码</button>
            <span id="pwd-msg" style="font-size:12px"></span>
          </div>
        </form>
      </div>

      <div class="row-card">
        <h3 style="margin:0 0 8px">生成新设备令牌</h3>
        <p style="margin:0 0 12px;color:var(--muted);font-size:13px">客户端可直接通过 <code>sameproject.py login</code> 账密登录自动签发；需要手动配令牌或更换旧令牌时，可在此签发、一键更换或吊销。</p>
        <div style="display:flex;gap:8px;max-width:480px">
          <input id="new-token-label" type="text" placeholder="设备备注名，如：公司 PC / 家里 Mac">
          <button class="primary" id="create-token-btn" style="flex-shrink:0">生成令牌</button>
        </div>
        <div id="issued-token-area" class="hidden" style="margin-top:12px">
          <div style="font-size:12px;color:var(--warn);font-weight:600">新令牌仅显示这一次，请立即复制保存：</div>
          <div id="issued-token-val" class="token-box"></div>
          <button class="sm primary" id="copy-token-btn">复制令牌</button>
        </div>
      </div>

      <div class="row-card">
        <h3 style="margin:0 0 10px">已签发设备令牌</h3>
        <div id="tokens-list"></div>
      </div>

      <div class="row-card">
        <h3 style="margin:0 0 8px">快速接入命令</h3>
        <pre class="code-view" id="cli-help-box" style="margin:0"></pre>
      </div>
    </div>
  </section>
</div>

<div id="toast" class="toast hidden"></div>

<script>
const state = {
  authMode: 'password',
  user: null,
  projects: [],
  project: null,
  version: null,      // null = latest head, string = inspecting historical snapshot
  headVersion: null,
  files: [],
  file: null,
  editing: false,
  rawText: '',
  tab: 'files',
};

const $ = (id) => document.getElementById(id);
function toast(msg) {
  const el = $('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add('hidden'), 2600);
}

const THEME_ORDER = ['system', 'light', 'dark'];
const THEME_LABELS = {system: '💻 跟随系统', light: '☀ 浅色', dark: '🌙 深色'};
function applyTheme(mode) {
  const m = THEME_ORDER.includes(mode) ? mode : 'system';
  if (m === 'system') document.documentElement.removeAttribute('data-theme');
  else document.documentElement.setAttribute('data-theme', m);
  try { localStorage.setItem('sameproject_theme', m); } catch (e) {}
  document.querySelectorAll('.theme-toggle').forEach(btn => { btn.textContent = THEME_LABELS[m]; });
}
function initTheme() {
  let saved = 'system';
  try { saved = localStorage.getItem('sameproject_theme') || 'system'; } catch (e) {}
  applyTheme(saved);
  document.querySelectorAll('.theme-toggle').forEach(btn => {
    btn.addEventListener('click', () => {
      let cur = 'system';
      try { cur = localStorage.getItem('sameproject_theme') || 'system'; } catch (e) {}
      const next = THEME_ORDER[(THEME_ORDER.indexOf(cur) + 1) % THEME_ORDER.length];
      applyTheme(next);
      toast('主题已切换：' + THEME_LABELS[next]);
    });
  });
}
initTheme();

async function api(path, opts = {}) {
  const headers = Object.assign({'X-Requested-With': 'sameproject-web'}, opts.headers || {});
  if (opts.json !== undefined) {
    headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(opts.json);
    delete opts.json;
  }
  const resp = await fetch(path, Object.assign({}, opts, {headers, credentials: 'same-origin'}));
  if (resp.status === 401 && !path.startsWith('/api/auth/')) {
    showLogin();
    throw new Error('登录已过期，请重新登录');
  }
  const ct = resp.headers.get('content-type') || '';
  const data = ct.includes('application/json') ? await resp.json() : await resp.text();
  if (!resp.ok) {
    throw new Error((data && data.error) || `HTTP ${resp.status}`);
  }
  return data;
}

function fmtSize(n) {
  if (n == null) return '';
  if (n < 1024) return n + ' B';
  if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
  return (n / 1048576).toFixed(2) + ' MB';
}
function fmtTime(iso) {
  if (!iso) return '-';
  try { return new Date(iso).toLocaleString('zh-CN', {hour12: false}); } catch { return iso; }
}
function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function resolveRelPath(baseFile, rel) {
  if (/^(https?:|data:)/i.test(rel)) return rel;
  const baseParts = (baseFile || '').split('/').slice(0, -1);
  for (const part of rel.split('/')) {
    if (!part || part === '.') continue;
    if (part === '..') baseParts.pop();
    else baseParts.push(part);
  }
  const joined = baseParts.join('/');
  const q = new URLSearchParams({path: joined});
  if (state.version) q.set('version', state.version);
  return `/api/projects/${encodeURIComponent(state.project)}/raw?${q.toString()}`;
}

function renderMarkdown(md, currentFile) {
  const lines = md.replace(/\r\n/g, '\n').split('\n');
  let html = '', inCode = false, codeBuf = [], inUl = false, inOl = false, inTable = false;
  const closeLists = () => {
    if (inUl) { html += '</ul>'; inUl = false; }
    if (inOl) { html += '</ol>'; inOl = false; }
    if (inTable) { html += '</tbody></table>'; inTable = false; }
  };
  const inline = (txt) => {
    let s = esc(txt);
    s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
    s = s.replace(/!\[([^\]]*)\]\(([^)]+)\)/g, (_, alt, src) => `<img alt="${alt}" src="${esc(resolveRelPath(currentFile, src.trim()))}">`);
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/\*([^*]+)\*/g, '<em>$1</em>');
    return s;
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith('```') || line.startsWith('~~~')) {
      closeLists();
      if (!inCode) { inCode = true; codeBuf = []; }
      else { html += `<pre><code>${esc(codeBuf.join('\n'))}</code></pre>`; inCode = false; }
      continue;
    }
    if (inCode) { codeBuf.push(line); continue; }
    if (!line.trim()) { closeLists(); continue; }
    const hm = line.match(/^(#{1,6})\s+(.*)$/);
    if (hm) { closeLists(); const lv = hm[1].length; html += `<h${lv}>${inline(hm[2])}</h${lv}>`; continue; }
    if (line.startsWith('> ')) { closeLists(); html += `<blockquote>${inline(line.slice(2))}</blockquote>`; continue; }
    if (line.includes('|') && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
      closeLists();
      const splitRow = r => r.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
      const headers = splitRow(line);
      html += '<table><thead><tr>' + headers.map(h => `<th>${inline(h)}</th>`).join('') + '</tr></thead><tbody>';
      inTable = true; i++; continue;
    }
    if (inTable && line.includes('|')) {
      const cells = line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
      html += '<tr>' + cells.map(c => `<td>${inline(c)}</td>`).join('') + '</tr>';
      continue;
    }
    if (/^\s*[-*+]\s+/.test(line)) {
      if (inOl) { html += '</ol>'; inOl = false; }
      if (inTable) { html += '</tbody></table>'; inTable = false; }
      if (!inUl) { html += '<ul>'; inUl = true; }
      const body = line.replace(/^\s*[-*+]\s+/, '').replace(/^\[x\]\s+/i, '☑ ').replace(/^\[ \]\s+/, '☐ ');
      html += `<li>${inline(body)}</li>`;
      continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      if (inUl) { html += '</ul>'; inUl = false; }
      if (inTable) { html += '</tbody></table>'; inTable = false; }
      if (!inOl) { html += '<ol>'; inOl = true; }
      html += `<li>${inline(line.replace(/^\s*\d+\.\s+/, ''))}</li>`;
      continue;
    }
    closeLists();
    html += `<p>${inline(line)}</p>`;
  }
  if (inCode) html += `<pre><code>${esc(codeBuf.join('\n'))}</code></pre>`;
  closeLists();
  return html;
}

function showLogin() {
  $('app-view').classList.add('hidden');
  $('login-view').classList.remove('hidden');
  if (state.authMode === 'password') {
    $('cred-fields').classList.remove('hidden');
    $('token-field').classList.add('hidden');
  } else {
    $('cred-fields').classList.add('hidden');
    $('token-field').classList.remove('hidden');
  }
}

async function init() {
  const status = await api('/api/auth/status');
  state.authMode = status.mode;
  if (!status.authenticated) {
    showLogin();
    return;
  }
  state.user = status.user;
  $('whoami').textContent = status.user;
  $('login-view').classList.add('hidden');
  $('app-view').classList.remove('hidden');
  $('cli-help-box').textContent =
`# 1. 账密登录（自动保存设备令牌，无需手动配环境变量）
python3 ~/.local/share/sameproject/sameproject.py login --server ${location.origin} --label "我的设备"

# 2. 一键接入已有项目（全部文件自动同步）
python3 ~/.local/share/sameproject/sameproject.py join --project <项目ID> --workspace <本地目录> --server ${location.origin}

# 3. 后台实时监听
python3 ~/.local/share/sameproject/sameproject.py watch --project <项目ID>`;
  $('password-card').classList.toggle('hidden', state.authMode !== 'password');
  await loadProjects();
}

$('pwd-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const msg = $('pwd-msg');
  msg.textContent = '';
  const p1 = $('new-pwd').value, p2 = $('new-pwd2').value;
  if (p1 !== p2) { msg.style.color = 'var(--danger)'; msg.textContent = '两次输入的新密码不一致'; return; }
  try {
    await api('/api/auth/password', {
      method: 'POST', json: {current_password: $('cur-pwd').value, new_password: p1},
    });
    $('cur-pwd').value = ''; $('new-pwd').value = ''; $('new-pwd2').value = '';
    msg.style.color = 'var(--success)'; msg.textContent = '密码已更新';
    toast('登录密码已修改');
  } catch (err) {
    msg.style.color = 'var(--danger)'; msg.textContent = err.message;
  }
});

$('login-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('login-err').classList.add('hidden');
  try {
    const payload = state.authMode === 'password'
      ? {username: $('u-input').value.trim(), password: $('p-input').value}
      : {token: $('t-input').value.trim()};
    await api('/api/auth/login', {method: 'POST', json: payload});
    $('p-input').value = ''; $('t-input').value = '';
    await init();
  } catch (err) {
    $('login-err').textContent = err.message;
    $('login-err').classList.remove('hidden');
  }
});

$('logout-btn').addEventListener('click', async () => {
  await api('/api/auth/logout', {method: 'POST'});
  showLogin();
});

document.querySelectorAll('.tab').forEach(btn => {
  btn.addEventListener('click', async () => {
    state.tab = btn.dataset.tab;
    document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b === btn));
    ['files', 'history', 'logs', 'tokens'].forEach(t => $('tab-' + t).classList.toggle('hidden', t !== state.tab));
    if (state.tab === 'history') await loadHistory();
    if (state.tab === 'logs') await loadLogs();
    if (state.tab === 'tokens') await loadTokens();
  });
});

async function loadProjects() {
  const res = await api('/api/projects');
  state.projects = res.projects;
  renderProjects();
  if (!state.project && state.projects.length) {
    await selectProject(state.projects[0].project_id);
  } else if (state.project) {
    await selectProject(state.project, state.version);
  }
}

function renderProjects() {
  const list = $('proj-list');
  list.innerHTML = '';
  const sel = $('hist-proj-select');
  sel.innerHTML = '';
  if (!state.projects.length) {
    list.innerHTML = '<div style="color:var(--muted);font-size:12px;padding:6px">暂无项目，点右上角新建或从客户端同步</div>';
    return;
  }
  for (const p of state.projects) {
    const div = document.createElement('div');
    div.className = 'proj-item' + (p.project_id === state.project ? ' active' : '');
    div.innerHTML = `<span>${esc(p.project_id)}</span><span class="badge">${p.file_count}</span>`;
    div.onclick = () => selectProject(p.project_id, null);
    list.appendChild(div);
    const opt = document.createElement('option');
    opt.value = p.project_id; opt.textContent = `${p.project_id} (${p.file_count} 文件)`;
    if (p.project_id === state.project) opt.selected = true;
    sel.appendChild(opt);
  }
}

async function selectProject(project, version = null) {
  state.project = project;
  state.version = version;
  state.editing = false;
  renderProjects();
  const q = version ? `?version=${encodeURIComponent(version)}` : '';
  const data = await api(`/api/projects/${encodeURIComponent(project)}/files${q}`);
  state.headVersion = data.head;
  state.files = data.files;
  if (version && version !== data.head) {
    $('snapshot-banner').classList.remove('hidden');
    $('snapshot-banner-text').textContent = `正在预览历史快照：${version}（只读，可一键恢复整项目或单个文件）`;
  } else {
    state.version = null;
    $('snapshot-banner').classList.add('hidden');
  }
  renderTree();
  if (state.file && state.files.some(f => f.path === state.file)) {
    await openFile(state.file);
  } else if (state.files.length) {
    const firstMd = state.files.find(f => f.path.toLowerCase().endsWith('.md')) || state.files[0];
    await openFile(firstMd.path);
  } else {
    state.file = null;
    $('cur-filepath').textContent = `${project}（空项目）`;
    $('viewer').innerHTML = '<div class="empty">当前项目没有文件，可点击「+ 新建文档」或「上传文件」</div>';
    updateToolbar();
  }
}

function renderTree() {
  const kw = $('file-filter').value.trim().toLowerCase();
  const tree = $('file-tree');
  tree.innerHTML = '';
  const groups = new Map();
  for (const f of state.files) {
    if (kw && !f.path.toLowerCase().includes(kw)) continue;
    const idx = f.path.lastIndexOf('/');
    const dir = idx === -1 ? '' : f.path.slice(0, idx);
    if (!groups.has(dir)) groups.set(dir, []);
    groups.get(dir).push(f);
  }
  for (const [dir, items] of groups.entries()) {
    if (dir) {
      const h = document.createElement('div');
      h.className = 'tree-dir'; h.textContent = '📁 ' + dir;
      tree.appendChild(h);
    }
    for (const f of items) {
      const name = f.path.includes('/') ? f.path.slice(f.path.lastIndexOf('/') + 1) : f.path;
      const el = document.createElement('div');
      el.className = 'tree-file' + (f.path === state.file ? ' active' : '');
      el.innerHTML = `<span>${esc(name)}</span><span class="tree-size">${fmtSize(f.size)}</span>`;
      el.onclick = () => openFile(f.path);
      tree.appendChild(el);
    }
  }
}
$('file-filter').addEventListener('input', renderTree);

function isTextFile(path) {
  return /\.(md|markdown|txt|json|yaml|yml|toml|py|js|ts|tsx|jsx|html|htm|css|scss|sh|ps1|csv|xml|svg|ini|conf|log)$/i.test(path);
}
function isImageFile(path) {
  return /\.(png|jpe?g|gif|webp|svg|bmp|ico)$/i.test(path);
}

function updateToolbar() {
  const hasFile = Boolean(state.file);
  const inSnap = Boolean(state.version);
  const editable = hasFile && !inSnap && isTextFile(state.file);
  $('new-file-btn').classList.toggle('hidden', !state.project || inSnap || state.editing);
  $('upload-btn').classList.toggle('hidden', !state.project || inSnap || state.editing);
  $('edit-btn').classList.toggle('hidden', !editable || state.editing);
  $('save-btn').classList.toggle('hidden', !state.editing);
  $('cancel-edit-btn').classList.toggle('hidden', !state.editing);
  $('rename-btn').classList.toggle('hidden', !hasFile || inSnap || state.editing);
  $('del-btn').classList.toggle('hidden', !hasFile || inSnap || state.editing);
  $('dl-btn').classList.toggle('hidden', !hasFile || state.editing);
  $('restore-file-btn').classList.toggle('hidden', !hasFile || !inSnap);
}

async function openFile(path) {
  state.file = path;
  state.editing = false;
  renderTree();
  $('cur-filepath').textContent = `${state.project} / ${path}`;
  updateToolbar();
  const q = new URLSearchParams({path});
  if (state.version) q.set('version', state.version);
  const rawUrl = `/api/projects/${encodeURIComponent(state.project)}/raw?${q.toString()}`;
  const viewer = $('viewer');

  if (isImageFile(path)) {
    viewer.innerHTML = `<div class="card img-preview"><img src="${rawUrl}" alt="${esc(path)}"></div>`;
    return;
  }
  if (/\.pdf$/i.test(path)) {
    viewer.innerHTML = `<div class="card" style="padding:0;overflow:hidden"><iframe src="${rawUrl}" style="width:100%;height:74vh;border:none"></iframe></div>`;
    return;
  }
  if (!isTextFile(path)) {
    const info = state.files.find(f => f.path === path);
    viewer.innerHTML = `<div class="card"><h3 style="margin-top:0">${esc(path)}</h3>
      <p class="meta">大小：${fmtSize(info && info.size)} · SHA-256：<code>${esc(info && info.sha256 || '')}</code></p>
      <p style="color:var(--muted)">二进制文档，请点击右上角「下载」到本地打开。</p></div>`;
    return;
  }
  const resp = await fetch(rawUrl, {credentials: 'same-origin'});
  const text = await resp.text();
  state.rawText = text;
  if (/\.(md|markdown)$/i.test(path)) {
    viewer.innerHTML = `<div class="card md">${renderMarkdown(text, path)}</div>`;
  } else {
    viewer.innerHTML = `<div class="card"><pre class="code-view" style="margin:0">${esc(text)}</pre></div>`;
  }
}

$('edit-btn').addEventListener('click', () => {
  state.editing = true;
  updateToolbar();
  $('viewer').innerHTML = `<div class="card"><textarea id="editor-box" class="editor-area"></textarea></div>`;
  $('editor-box').value = state.rawText;
  $('editor-box').focus();
});
$('cancel-edit-btn').addEventListener('click', () => openFile(state.file));
$('save-btn').addEventListener('click', async () => {
  try {
    const content = $('editor-box').value;
    await api(`/api/projects/${encodeURIComponent(state.project)}/file`, {
      method: 'PUT', json: {path: state.file, content},
    });
    toast('已保存并提交新版本，各设备将自动同步');
    await loadProjects();
  } catch (err) { toast('保存失败：' + err.message); }
});

$('dl-btn').addEventListener('click', () => {
  const q = new URLSearchParams({path: state.file, download: '1'});
  if (state.version) q.set('version', state.version);
  location.href = `/api/projects/${encodeURIComponent(state.project)}/raw?${q.toString()}`;
});

$('new-proj-btn').addEventListener('click', async () => {
  const id = prompt('输入新项目 ID（小写字母、数字、连字符，如 my-notes）：');
  if (!id) return;
  try {
    await api(`/api/projects/${encodeURIComponent(id.trim())}/file`, {
      method: 'PUT', json: {path: 'notes/progress.md', content: `# ${id.trim()}\n\n## 当前进展\n- 项目已创建。\n`},
    });
    state.project = id.trim();
    state.file = 'notes/progress.md';
    await loadProjects();
    toast('项目已创建');
  } catch (err) { toast('创建失败：' + err.message); }
});

$('new-file-btn').addEventListener('click', async () => {
  const rel = prompt('输入相对文件路径（如 notes/todo.md）：', 'notes/');
  if (!rel || rel.endsWith('/')) return;
  try {
    await api(`/api/projects/${encodeURIComponent(state.project)}/file`, {
      method: 'PUT', json: {path: rel.trim(), content: `# ${rel.trim().split('/').pop()}\n\n`},
    });
    state.file = rel.trim();
    await loadProjects();
    toast('文档已创建');
  } catch (err) { toast('创建失败：' + err.message); }
});

$('upload-btn').addEventListener('click', () => $('upload-input').click());
$('upload-input').addEventListener('change', async (e) => {
  const files = Array.from(e.target.files || []);
  e.target.value = '';
  if (!files.length) return;
  const prefix = prompt('上传到哪个子目录？（留空传到项目根目录，如 images）', '') || '';
  const cleanPrefix = prefix.trim().replace(/^\/+|\/+$/g, '');
  const form = new FormData();
  for (const f of files) {
    const dest = cleanPrefix ? `${cleanPrefix}/${f.name}` : f.name;
    form.append('file', f, dest);
  }
  try {
    await api(`/api/projects/${encodeURIComponent(state.project)}/upload`, {method: 'POST', body: form});
    toast(`已上传 ${files.length} 个文件`);
    await loadProjects();
  } catch (err) { toast('上传失败：' + err.message); }
});

$('rename-btn').addEventListener('click', async () => {
  const next = prompt('重命名/移动到新路径：', state.file);
  if (!next || next.trim() === state.file) return;
  try {
    await api(`/api/projects/${encodeURIComponent(state.project)}/rename`, {
      method: 'POST', json: {source: state.file, target: next.trim()},
    });
    state.file = next.trim();
    await loadProjects();
    toast('已重命名');
  } catch (err) { toast('重命名失败：' + err.message); }
});

$('del-btn').addEventListener('click', async () => {
  if (!confirm(`确定删除 ${state.file} 吗？\n\n两端设备会将旧文件移入 30 天本地回收站，且服务端历史快照永久保留，随时可一键恢复。`)) return;
  try {
    const q = new URLSearchParams({path: state.file});
    await api(`/api/projects/${encodeURIComponent(state.project)}/file?${q.toString()}`, {method: 'DELETE'});
    state.file = null;
    await loadProjects();
    toast('已安全删除（可随时从历史快照恢复）');
  } catch (err) { toast('删除失败：' + err.message); }
});

$('exit-snap-btn').addEventListener('click', () => selectProject(state.project, null));
$('restore-snap-btn').addEventListener('click', async () => {
  if (!confirm(`确定将整个项目恢复到快照 ${state.version} 吗？（会生成一个新版本，不会覆盖历史记录）`)) return;
  try {
    await api(`/api/projects/${encodeURIComponent(state.project)}/restore`, {
      method: 'POST', json: {version: state.version},
    });
    state.version = null;
    await loadProjects();
    toast('已恢复整个项目快照');
  } catch (err) { toast('恢复失败：' + err.message); }
});
$('restore-file-btn').addEventListener('click', async () => {
  if (!confirm(`确定把 ${state.file} 恢复为快照 ${state.version} 的内容吗？`)) return;
  try {
    await api(`/api/projects/${encodeURIComponent(state.project)}/restore`, {
      method: 'POST', json: {version: state.version, file: state.file},
    });
    state.version = null;
    await loadProjects();
    toast('已恢复该文件');
  } catch (err) { toast('恢复失败：' + err.message); }
});

function renderSummaryChips(s) {
  if (!s) return '';
  let out = '';
  for (const p of (s.added || []).slice(0, 12)) out += `<span class="chip add">+ ${esc(p)}</span>`;
  for (const p of (s.modified || []).slice(0, 12)) out += `<span class="chip mod">~ ${esc(p)}</span>`;
  for (const r of (s.renamed || []).slice(0, 12)) out += `<span class="chip ren">→ ${esc(r.from)} ⇢ ${esc(r.to)}</span>`;
  for (const p of (s.deleted || []).slice(0, 12)) out += `<span class="chip del">- ${esc(p)}</span>`;
  const total = (s.added||[]).length + (s.modified||[]).length + (s.renamed||[]).length + (s.deleted||[]).length;
  if (total > 48) out += `<span class="badge">共 ${total} 项变更</span>`;
  return out || '<span class="badge">无文件差异</span>';
}

async function loadHistory() {
  const proj = $('hist-proj-select').value || state.project;
  if (!proj) { $('hist-list').innerHTML = '<div class="empty">暂无项目</div>'; return; }
  const data = await api(`/api/projects/${encodeURIComponent(proj)}/history?limit=50`);
  const list = $('hist-list');
  list.innerHTML = '';
  for (const item of data.history) {
    const card = document.createElement('div');
    card.className = 'row-card';
    card.innerHTML = `
      <div class="grid-2">
        <div>
          <strong style="font-family:var(--mono);font-size:13px">${esc(item.version)}</strong>
          <div class="meta">
            <span>🕒 ${fmtTime(item.saved_at)}</span>
            <span>💻 <a href="#" data-dev="${esc(item.device_id)}" class="rename-dev">${esc(item.device_label)}</a></span>
            <span>📄 ${item.file_count} 文件</span>
            <span>🏷 ${esc(item.action)}</span>
          </div>
        </div>
        <div style="display:flex;gap:6px">
          <button class="sm" data-view="${esc(item.version)}">预览快照</button>
          <button class="sm primary" data-restore="${esc(item.version)}">恢复此版</button>
        </div>
      </div>
      <div class="chips">${renderSummaryChips(item.summary)}</div>`;
    card.querySelector('[data-view]').onclick = async () => {
      document.querySelector('[data-tab="files"]').click();
      await selectProject(proj, item.version);
    };
    card.querySelector('[data-restore]').onclick = async () => {
      if (!confirm(`恢复项目 ${proj} 到快照 ${item.version}？`)) return;
      await api(`/api/projects/${encodeURIComponent(proj)}/restore`, {method: 'POST', json: {version: item.version}});
      toast('已恢复并生成新版本');
      await loadHistory();
    };
    card.querySelector('.rename-dev').onclick = async (e) => {
      e.preventDefault();
      const label = prompt('给这台设备起个好记的名字：', item.device_label);
      if (!label) return;
      await api('/api/devices/label', {method: 'POST', json: {device_id: item.device_id, label}});
      toast('设备名已更新');
      await loadHistory();
    };
    list.appendChild(card);
  }
}
$('hist-proj-select').addEventListener('change', loadHistory);

async function loadLogs() {
  const data = await api('/api/events?limit=100');
  const list = $('logs-list');
  list.innerHTML = '';
  if (!data.events.length) { list.innerHTML = '<div class="empty">暂无同步日志</div>'; return; }
  for (const ev of data.events) {
    const card = document.createElement('div');
    card.className = 'row-card';
    card.innerHTML = `
      <div class="meta">
        <strong>${esc(ev.project)}</strong>
        <span>🕒 ${fmtTime(ev.created_at)}</span>
        <span>💻 ${esc(ev.device_label)}</span>
        <span>🏷 ${esc(ev.action)}</span>
        <span style="font-family:var(--mono)">${esc(ev.version)}</span>
      </div>
      <div class="chips">${renderSummaryChips(ev.summary)}</div>`;
    list.appendChild(card);
  }
}
$('refresh-logs-btn').addEventListener('click', loadLogs);

async function loadTokens() {
  const data = await api('/api/tokens');
  const list = $('tokens-list');
  list.innerHTML = '';
  if (!data.tokens.length) {
    list.innerHTML = '<div style="color:var(--muted);font-size:13px">暂无独立设备令牌（当前可使用主令牌或在上方生成）。</div>';
    return;
  }
  for (const t of data.tokens) {
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid var(--border);gap:10px;flex-wrap:wrap';
    row.innerHTML = `
      <div>
        <strong>${esc(t.label)}</strong> <span class="badge">${esc(t.token_id)}</span>
        <div class="meta">创建：${fmtTime(t.created_at)} · 最近使用：${fmtTime(t.last_used_at)}</div>
      </div>
      <div style="display:flex;gap:6px">
        <button class="sm" data-rot="${esc(t.token_id)}">更换令牌</button>
        <button class="sm danger" data-rev="${esc(t.token_id)}">吊销</button>
      </div>`;
    row.querySelector('[data-rot]').onclick = async () => {
      if (!confirm(`更换「${t.label}」的令牌？旧令牌将立即失效。`)) return;
      const res = await api(`/api/tokens/${encodeURIComponent(t.token_id)}/rotate`, {method: 'POST'});
      showIssuedToken(res.token);
      toast('已更换新令牌，旧令牌已失效');
      await loadTokens();
    };
    row.querySelector('[data-rev]').onclick = async () => {
      if (!confirm(`确定吊销「${t.label}」的令牌？该设备将无法继续同步。`)) return;
      await api(`/api/tokens/${encodeURIComponent(t.token_id)}`, {method: 'DELETE'});
      toast('令牌已吊销');
      await loadTokens();
    };
    list.appendChild(row);
  }
}

function showIssuedToken(tok) {
  $('issued-token-val').textContent = tok;
  $('issued-token-area').classList.remove('hidden');
}
$('create-token-btn').addEventListener('click', async () => {
  const label = $('new-token-label').value.trim() || '未命名设备';
  const res = await api('/api/tokens', {method: 'POST', json: {label}});
  $('new-token-label').value = '';
  showIssuedToken(res.token);
  toast('新令牌已生成');
  await loadTokens();
});
$('copy-token-btn').addEventListener('click', async () => {
  await navigator.clipboard.writeText($('issued-token-val').textContent);
  toast('已复制到剪贴板');
});

init().catch(err => toast(err.message));
</script>
</body>
</html>
"""
