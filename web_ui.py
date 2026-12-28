"""Self-contained Web Console HTML/CSS/JS and vector brand icon for SameProject (zero external CDN dependencies)."""

ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 560 560" fill="none">
  <style>
    .sp-ink { fill: #0F172A; }
    .sp-accent { fill: #0284C7; }
    @media (prefers-color-scheme: dark) {
      .sp-ink { fill: #F8FAFC; }
      .sp-accent { fill: #22D3EE; }
    }
  </style>
  <g transform="translate(24 24)">
    <path class="sp-ink" d="M 164 0 H 444 A 68 68 0 0 1 512 68 V 144 A 68 68 0 0 1 444 212 H 270 L 204 167 H 444 A 23 23 0 0 0 467 144 V 68 A 23 23 0 0 0 444 45 H 122 V 154 L 406 320 V 402 L 361 441 V 346 L 77 180 V 74 Z"/>
    <polygon class="sp-ink" points="0,467 329,467 276,512 0,512"/>
    <rect class="sp-accent" x="122" y="77" width="312" height="45"/>
    <path class="sp-accent" d="M 45 95 L 0 134 V 220 L 284 389 H 0 V 434 H 328 V 360 L 45 194 Z"/>
  </g>
</svg>
"""

WEB_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SameProject 控制台</title>
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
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
    --bg: #f6f8fb;
    --bg-subtle: #eef2f7;
    --surface: #ffffff;
    --surface-2: #f3f5f9;
    --surface-glass: rgba(255, 255, 255, .86);
    --border: rgba(15, 23, 42, .09);
    --border-strong: rgba(15, 23, 42, .16);
    --text: #0f172a;
    --text-2: #334155;
    --muted: #64748b;
    --primary: #2563eb;
    --primary-2: #4f46e5;
    --primary-hover: #1d4ed8;
    --primary-soft: rgba(37, 99, 235, .09);
    --primary-badge: rgba(37, 99, 235, .14);
    --danger: #dc2626;
    --danger-border: rgba(220, 38, 38, .28);
    --danger-bg: rgba(220, 38, 38, .08);
    --success: #16a34a;
    --warn: #d97706;
    --quote-text: #334155;
    --banner-bg: rgba(37, 99, 235, .08);
    --banner-border: rgba(37, 99, 235, .24);
    --banner-text: #1e3a8a;
    --chip-add-bg: #dcfce7; --chip-add-fg: #166534;
    --chip-mod-bg: #dbeafe; --chip-mod-fg: #1e40af;
    --chip-ren-bg: #fef3c7; --chip-ren-fg: #92400e;
    --chip-del-bg: #fee2e2; --chip-del-fg: #991b1b;
    --checker-a: #f1f5f9; --checker-b: #ffffff;
    --shadow-sm: 0 1px 2px rgba(15,23,42,.05);
    --shadow: 0 2px 6px rgba(15,23,42,.04), 0 14px 36px rgba(15,23,42,.07);
    --shadow-lg: 0 8px 24px rgba(15,23,42,.08), 0 24px 60px rgba(15,23,42,.12);
    --ring: 0 0 0 3px rgba(37, 99, 235, .18);
    --brand-ink: #0f172a;
    --brand-accent: #0284c7;
    --radius: 12px;
    --radius-sm: 8px;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  }
  [data-theme="dark"] {
    --bg: #0a0e17;
    --bg-subtle: #0f1522;
    --surface: #121826;
    --surface-2: #192234;
    --surface-glass: rgba(18, 24, 38, .84);
    --border: rgba(148, 163, 184, .13);
    --border-strong: rgba(148, 163, 184, .24);
    --text: #eef2f9;
    --text-2: #cbd5e1;
    --muted: #8b9bb4;
    --primary: #3b82f6;
    --primary-2: #6366f1;
    --primary-hover: #60a5fa;
    --primary-soft: rgba(59, 130, 246, .16);
    --primary-badge: rgba(59, 130, 246, .24);
    --danger: #f87171;
    --danger-border: rgba(248, 113, 113, .32);
    --danger-bg: rgba(248, 113, 113, .12);
    --success: #22c55e;
    --warn: #fbbf24;
    --quote-text: #cbd5e1;
    --banner-bg: rgba(59, 130, 246, .15);
    --banner-border: rgba(96, 165, 250, .35);
    --banner-text: #bfdbfe;
    --chip-add-bg: rgba(34, 197, 94, .18); --chip-add-fg: #86efac;
    --chip-mod-bg: rgba(59, 130, 246, .2); --chip-mod-fg: #93c5fd;
    --chip-ren-bg: rgba(245, 158, 11, .2); --chip-ren-fg: #fde68a;
    --chip-del-bg: rgba(239, 68, 68, .2); --chip-del-fg: #fca5a5;
    --checker-a: #1e293b; --checker-b: #0f172a;
    --shadow-sm: 0 1px 2px rgba(0,0,0,.3);
    --shadow: 0 2px 8px rgba(0,0,0,.35), 0 16px 40px rgba(0,0,0,.45);
    --shadow-lg: 0 12px 32px rgba(0,0,0,.55), 0 28px 64px rgba(0,0,0,.65);
    --ring: 0 0 0 3px rgba(59, 130, 246, .28);
    --brand-ink: #f8fafc;
    --brand-accent: #22d3ee;
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --bg: #0a0e17;
      --bg-subtle: #0f1522;
      --surface: #121826;
      --surface-2: #192234;
      --surface-glass: rgba(18, 24, 38, .84);
      --border: rgba(148, 163, 184, .13);
      --border-strong: rgba(148, 163, 184, .24);
      --text: #eef2f9;
      --text-2: #cbd5e1;
      --muted: #8b9bb4;
      --primary: #3b82f6;
      --primary-2: #6366f1;
      --primary-hover: #60a5fa;
      --primary-soft: rgba(59, 130, 246, .16);
      --primary-badge: rgba(59, 130, 246, .24);
      --danger: #f87171;
      --danger-border: rgba(248, 113, 113, .32);
      --danger-bg: rgba(248, 113, 113, .12);
      --success: #22c55e;
      --warn: #fbbf24;
      --quote-text: #cbd5e1;
      --banner-bg: rgba(59, 130, 246, .15);
      --banner-border: rgba(96, 165, 250, .35);
      --banner-text: #bfdbfe;
      --chip-add-bg: rgba(34, 197, 94, .18); --chip-add-fg: #86efac;
      --chip-mod-bg: rgba(59, 130, 246, .2); --chip-mod-fg: #93c5fd;
      --chip-ren-bg: rgba(245, 158, 11, .2); --chip-ren-fg: #fde68a;
      --chip-del-bg: rgba(239, 68, 68, .2); --chip-del-fg: #fca5a5;
      --checker-a: #1e293b; --checker-b: #0f172a;
      --shadow-sm: 0 1px 2px rgba(0,0,0,.3);
      --shadow: 0 2px 8px rgba(0,0,0,.35), 0 16px 40px rgba(0,0,0,.45);
      --shadow-lg: 0 12px 32px rgba(0,0,0,.55), 0 28px 64px rgba(0,0,0,.65);
      --ring: 0 0 0 3px rgba(59, 130, 246, .28);
      --brand-ink: #f8fafc;
      --brand-accent: #22d3ee;
    }
  }

  * { box-sizing: border-box; }
  ::-webkit-scrollbar { width: 7px; height: 7px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: rgba(148,163,184,.28); border-radius: 99px; }
  ::-webkit-scrollbar-thumb:hover { background: rgba(148,163,184,.48); }

  body {
    margin: 0; font-family: var(--sans); background: var(--bg); color: var(--text);
    font-size: 14px; line-height: 1.6; -webkit-font-smoothing: antialiased;
  }
  button, input, textarea, select { font: inherit; }
  button {
    cursor: pointer; border: 1px solid var(--border); background: var(--surface); color: var(--text);
    border-radius: var(--radius-sm); padding: 6px 12px; transition: all .15s ease;
    display: inline-flex; align-items: center; justify-content: center; gap: 6px; font-weight: 500;
  }
  button:hover { background: var(--surface-2); border-color: var(--border-strong); }
  button:active { transform: translateY(.5px); }
  button.primary {
    background: linear-gradient(135deg, var(--primary), var(--primary-2));
    border-color: transparent; color: #fff; box-shadow: 0 2px 8px rgba(37, 99, 235, .28);
  }
  button.primary:hover { filter: brightness(1.07); box-shadow: 0 4px 12px rgba(37, 99, 235, .36); }
  button.danger { color: var(--danger); border-color: var(--danger-border); background: transparent; }
  button.danger:hover { background: var(--danger-bg); }
  button.ghost { border-color: transparent; background: transparent; color: var(--muted); }
  button.ghost:hover { background: var(--surface-2); color: var(--text); }
  button.sm { padding: 4px 10px; font-size: 12.5px; border-radius: 7px; }
  svg, button svg, .ico { width: 14px; height: 14px; flex-shrink: 0; display: inline-block; vertical-align: -2px; }
  .empty-ico svg { width: 22px; height: 22px; }
  .proj-group-chev svg { width: 13px; height: 13px; }

  input[type=text], input[type=password], textarea, select {
    width: 100%; border: 1px solid var(--border); border-radius: var(--radius-sm);
    padding: 8px 12px; background: var(--surface); color: var(--text); transition: border-color .15s, box-shadow .15s;
  }
  select { width: auto; cursor: pointer; }
  input:focus, textarea:focus, select:focus { outline: none; border-color: var(--primary); box-shadow: var(--ring); }
  .hidden { display: none !important; }

  /* Login screen with ambient gradient backdrop */
  #login-view {
    min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 24px; position: relative;
    background:
      radial-gradient(640px circle at 18% 18%, rgba(59, 130, 246, .14), transparent 60%),
      radial-gradient(560px circle at 84% 82%, rgba(99, 102, 241, .14), transparent 60%),
      var(--bg);
  }
  .login-theme { position: fixed; top: 18px; right: 18px; }
  .login-card {
    width: 100%; max-width: 400px; background: var(--surface); border: 1px solid var(--border);
    border-radius: 18px; padding: 32px; box-shadow: var(--shadow-lg);
  }
  .login-brand { display: flex; align-items: center; gap: 14px; margin-bottom: 24px; }
  .login-brand svg.login-brand-logo { width: 44px; height: 44px; flex-shrink: 0; display: block; }
  .login-brand h1 { margin: 0; font-size: 21px; font-weight: 700; letter-spacing: -.02em; line-height: 1.2; }
  .login-brand p { margin: 3px 0 0; color: var(--muted); font-size: 13px; }
  .field { margin-bottom: 15px; }
  .field label { display: block; font-size: 12px; font-weight: 600; color: var(--muted); margin-bottom: 6px; }
  .err { color: var(--danger); font-size: 12.5px; margin-top: 10px; padding: 8px 10px; border-radius: 7px; background: var(--danger-bg); }

  /* App shell */
  #app-view { display: flex; flex-direction: column; height: 100vh; }
  header {
    height: 58px; background: var(--surface-glass); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
    border-bottom: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; padding: 0 20px; flex-shrink: 0; gap: 14px; z-index: 10;
  }
  .brand { font-weight: 700; font-size: 15.5px; display: flex; align-items: center; gap: 10px; letter-spacing: -.02em; }
  .brand svg.brand-logo { width: 28px; height: 28px; display: block; flex-shrink: 0; }
  .tabs {
    display: flex; gap: 3px; background: var(--surface-2); padding: 4px; border-radius: 10px; border: 1px solid var(--border);
  }
  .tab {
    border: none; background: transparent; padding: 6px 13px; border-radius: 7px; color: var(--muted);
    font-weight: 500; font-size: 13px;
  }
  .tab:hover { color: var(--text); background: transparent; }
  .tab.active {
    background: var(--surface); color: var(--text); font-weight: 600;
    box-shadow: var(--shadow-sm);
  }
  .tab.active svg { color: var(--primary); }
  .user-bar { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--muted); }
  .user-pill {
    display: inline-flex; align-items: center; gap: 7px; padding: 3px 10px 3px 4px;
    border-radius: 99px; background: var(--surface-2); border: 1px solid var(--border); color: var(--text); font-size: 12.5px; font-weight: 500;
  }
  .user-avatar {
    width: 22px; height: 22px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
    background: linear-gradient(135deg, var(--primary), var(--primary-2)); color: #fff; font-size: 11px; font-weight: 700;
  }

  /* Sidebar */
  main { flex: 1; display: flex; overflow: hidden; }
  .sidebar {
    width: 320px; background: var(--surface); border-right: 1px solid var(--border);
    display: flex; flex-direction: column; flex-shrink: 0; overflow: hidden;
  }
  .side-sec { padding: 12px 14px; border-bottom: 1px solid var(--border); }
  .side-title {
    font-size: 11.5px; font-weight: 700; letter-spacing: .03em; color: var(--muted);
    margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; gap: 6px;
  }
  .side-title-left { display: flex; align-items: center; gap: 6px; cursor: pointer; user-select: none; }
  .side-title-left:hover { color: var(--text); }
  .proj-list { max-height: 290px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; padding-right: 2px; }
  .proj-list.collapsed { display: none; }
  .proj-group {
    border: 1px solid var(--border); border-radius: 10px; background: var(--bg-subtle); overflow: hidden;
  }
  .proj-group-hdr {
    display: flex; align-items: center; justify-content: space-between; gap: 6px;
    padding: 7px 10px; cursor: pointer; user-select: none; font-size: 12px; font-weight: 600; color: var(--text-2);
    transition: background .12s;
  }
  .proj-group-hdr:hover { background: var(--surface-2); color: var(--text); }
  .proj-group-left { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .proj-group-chev {
    width: 14px; height: 14px; display: inline-flex; align-items: center; justify-content: center;
    color: var(--muted); transition: transform .15s ease; flex-shrink: 0;
  }
  .proj-group.collapsed .proj-group-chev, .tree-dir.collapsed .proj-group-chev { transform: rotate(-90deg); }
  .proj-group-body { display: flex; flex-direction: column; gap: 3px; padding: 5px; background: var(--surface); border-top: 1px solid var(--border); }
  .proj-group.collapsed .proj-group-body { display: none; }

  .proj-item {
    position: relative; padding: 8px 10px; border-radius: 8px; cursor: pointer;
    display: flex; flex-direction: column; gap: 4px; border: 1px solid transparent; transition: all .12s ease;
  }
  .proj-item:hover { background: var(--surface-2); }
  .proj-item.active {
    background: var(--primary-soft); border-color: var(--primary-badge);
  }
  .proj-item.active::before {
    content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 3px; border-radius: 0 3px 3px 0;
    background: var(--primary);
  }
  .proj-row-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
  .proj-name { font-size: 13.5px; font-weight: 600; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .proj-item.active .proj-name { color: var(--primary); }
  .proj-row-meta { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
  .id-pill {
    display: inline-flex; align-items: center; gap: 4px;
    font-family: var(--mono); font-size: 11px; color: var(--muted); background: var(--surface-2);
    border: 1px solid var(--border); padding: 1px 7px; border-radius: 5px;
    max-width: 210px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; transition: all .12s;
  }
  .id-pill:hover { color: var(--primary); border-color: var(--primary-badge); background: var(--primary-soft); }
  .proj-desc { font-size: 11.5px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .icon-btn {
    border: none; background: transparent; color: var(--muted); padding: 3px 5px; border-radius: 6px; opacity: .7;
  }
  .icon-btn:hover { background: var(--surface-2); color: var(--text); opacity: 1; }
  .badge {
    font-size: 11px; font-weight: 600; padding: 1px 7px; border-radius: 99px;
    background: var(--surface-2); color: var(--muted); flex-shrink: 0;
  }
  .proj-item.active .badge { background: var(--primary-badge); color: var(--primary); }

  /* Search input with icon */
  .search-wrap { position: relative; }
  .search-wrap svg { position: absolute; left: 10px; top: 50%; transform: translateY(-50%); color: var(--muted); pointer-events: none; }
  .search-wrap input { padding: 7px 10px 7px 31px; font-size: 12.5px; background: var(--bg-subtle); border-color: transparent; }
  .search-wrap input:focus { background: var(--surface); border-color: var(--primary); }

  /* Project Overview Dashboard */
  .overview-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin: 18px 0 22px; }
  .stat-box { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
  .stat-label { font-size: 12px; color: var(--muted); margin-bottom: 4px; }
  .stat-val { font-size: 20px; font-weight: 700; color: var(--text); letter-spacing: -.02em; }
  .dir-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; margin-top: 12px; }
  .dir-tile {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 11px 14px; border-radius: 10px; border: 1px solid var(--border); background: var(--surface);
    cursor: pointer; transition: all .14s ease;
  }
  .dir-tile:hover { border-color: var(--primary-badge); background: var(--primary-soft); }
  .dir-tile-left { display: flex; align-items: center; gap: 9px; min-width: 0; }
  .dir-tile-name { font-size: 13.5px; font-weight: 600; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .dir-tile-sub { font-size: 11.5px; color: var(--muted); }
  .tree-branch { padding-left: 12px; }
  .tree-branch.collapsed { display: none; }

  /* File tree */
  .file-tree { flex: 1; overflow-y: auto; padding: 8px 10px 24px; }
  .tree-dir {
    font-size: 12px; font-weight: 600; color: var(--muted); padding: 6px 8px; margin-top: 4px;
    word-break: break-all; cursor: pointer; user-select: none; border-radius: 7px; display: flex; align-items: center; gap: 6px;
  }
  .tree-dir:hover { background: var(--surface-2); color: var(--text); }
  .tree-dir-files { padding-left: 6px; }
  .tree-dir-files.collapsed { display: none; }
  .tree-file {
    padding: 6px 9px; border-radius: 7px; cursor: pointer; display: flex; justify-content: space-between;
    align-items: center; gap: 8px; font-size: 13px; color: var(--text-2); transition: background .12s;
  }
  .tree-file-name { display: flex; align-items: center; gap: 7px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tree-file:hover { background: var(--surface-2); color: var(--text); }
  .tree-file.active { background: var(--primary-soft); color: var(--primary); font-weight: 600; }
  .tree-size { font-size: 11px; color: var(--muted); flex-shrink: 0; font-family: var(--mono); }

  /* Main Content Area */
  .content { flex: 1; display: flex; flex-direction: column; overflow: hidden; background: var(--bg); }
  .cur-proj-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 9px 22px;
    background: var(--bg-subtle); border-bottom: 1px solid var(--border); font-size: 12.5px; color: var(--muted); flex-wrap: wrap;
  }
  .cur-proj-bar strong { color: var(--text); font-size: 13.5px; }
  .group-chip {
    display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; font-weight: 600;
    padding: 2px 9px; border-radius: 99px; background: var(--primary-soft); color: var(--primary);
  }
  .toolbar {
    padding: 10px 22px; background: var(--surface); border-bottom: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  }
  .filepath {
    font-family: var(--mono); font-size: 12.5px; font-weight: 600; color: var(--text-2);
    word-break: break-all; display: flex; align-items: center; gap: 6px;
  }
  .actions { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .seg-toggle {
    display: inline-flex; background: var(--surface-2); border: 1px solid var(--border);
    border-radius: 7px; padding: 2px; gap: 2px;
  }
  .seg-toggle button {
    border: none; background: transparent; padding: 3px 9px; font-size: 12px; border-radius: 5px; color: var(--muted);
  }
  .seg-toggle button.active { background: var(--surface); color: var(--text); font-weight: 600; box-shadow: var(--shadow-sm); }
  .h5-frame { width: 100%; height: calc(100vh - 200px); min-height: 540px; border: none; display: block; background: #ffffff; }
  .viewer { flex: 1; overflow-y: auto; padding: 24px 28px 44px; }
  .card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 28px 34px; max-width: 920px; margin: 0 auto; box-shadow: var(--shadow);
  }
  .empty { text-align: center; color: var(--muted); padding: 72px 24px; display: flex; flex-direction: column; align-items: center; gap: 10px; }
  .empty-ico {
    width: 48px; height: 48px; border-radius: 14px; background: var(--surface-2); border: 1px solid var(--border);
    display: flex; align-items: center; justify-content: center; color: var(--muted);
  }

  /* Refined Markdown Typography */
  .md { font-size: 14.5px; line-height: 1.78; color: var(--text); }
  .md h1 { font-size: 26px; font-weight: 700; letter-spacing: -.02em; border-bottom: 1px solid var(--border); padding-bottom: 10px; margin: 0 0 18px; }
  .md h2 { font-size: 20px; font-weight: 700; letter-spacing: -.015em; margin: 28px 0 12px; padding-bottom: 6px; border-bottom: 1px solid var(--border); }
  .md h3 { font-size: 16.5px; font-weight: 650; margin: 22px 0 8px; }
  .md p { margin: 11px 0; color: var(--text-2); }
  .md ul, .md ol { padding-left: 22px; margin: 10px 0; color: var(--text-2); }
  .md li { margin: 4px 0; }
  .md blockquote {
    margin: 16px 0; padding: 10px 16px; border-left: 3px solid var(--primary);
    background: var(--surface-2); color: var(--quote-text); border-radius: 0 8px 8px 0;
  }
  .md a { color: var(--primary); text-decoration: none; border-bottom: 1px solid transparent; }
  .md a:hover { border-bottom-color: var(--primary); }
  .md code { font-family: var(--mono); font-size: 12.5px; background: var(--surface-2); border: 1px solid var(--border); padding: 1px 6px; border-radius: 5px; }
  .md pre { background: #0d1321; color: #e2e8f0; padding: 16px 18px; border-radius: 10px; overflow-x: auto; font-size: 12.5px; line-height: 1.6; border: 1px solid rgba(255,255,255,.08); }
  .md pre code { background: none; border: none; color: inherit; padding: 0; }
  .md table { width: 100%; border-collapse: separate; border-spacing: 0; margin: 16px 0; font-size: 13px; border: 1px solid var(--border); border-radius: 9px; overflow: hidden; display: block; overflow-x: auto; }
  .md th, .md td { border-bottom: 1px solid var(--border); border-right: 1px solid var(--border); padding: 8px 12px; text-align: left; }
  .md th:last-child, .md td:last-child { border-right: none; }
  .md tr:last-child td { border-bottom: none; }
  .md th { background: var(--surface-2); font-weight: 600; color: var(--text); }
  .md tbody tr:hover { background: var(--bg-subtle); }
  .md img { max-width: 100%; border-radius: 10px; border: 1px solid var(--border); margin: 10px 0; box-shadow: var(--shadow-sm); }
  .code-view { font-family: var(--mono); font-size: 12.5px; white-space: pre-wrap; word-break: break-word; background: #0d1321; color: #e2e8f0; padding: 18px; border-radius: 10px; overflow-x: auto; line-height: 1.6; }
  .img-preview { text-align: center; padding: 24px; }
  .img-preview img { max-width: 100%; max-height: 72vh; border-radius: 10px; border: 1px solid var(--border); background: repeating-conic-gradient(var(--checker-a) 0% 25%, var(--checker-b) 0% 50%) 50%/16px 16px; }
  .editor-area { width: 100%; min-height: 64vh; font-family: var(--mono); font-size: 13px; line-height: 1.65; resize: vertical; padding: 16px; }

  /* Full-page Dashboard Panels (History, Logs, Tokens) */
  .panel { flex: 1; overflow-y: auto; padding: 26px 28px 48px; }
  .panel-inner { max-width: 980px; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }
  .panel-hdr { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 4px; }
  .panel-hdr h2 { margin: 0; font-size: 20px; font-weight: 700; letter-spacing: -.015em; }
  .panel-sub { margin: 2px 0 0; font-size: 13px; color: var(--muted); }
  .row-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 18px 22px; box-shadow: var(--shadow-sm); transition: border-color .15s, box-shadow .15s;
  }
  .row-card:hover { border-color: var(--border-strong); }
  .meta { font-size: 12.5px; color: var(--muted); display: flex; gap: 14px; flex-wrap: wrap; align-items: center; margin-top: 4px; }
  .meta span { display: inline-flex; align-items: center; gap: 5px; }
  .action-pill {
    font-size: 11.5px; font-weight: 600; padding: 2px 8px; border-radius: 6px;
    background: var(--primary-soft); color: var(--primary);
  }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 10px; }
  .chip { font-size: 11.5px; padding: 2px 8px; border-radius: 6px; font-family: var(--mono); font-weight: 500; }
  .chip.add { background: var(--chip-add-bg); color: var(--chip-add-fg); }
  .chip.mod { background: var(--chip-mod-bg); color: var(--chip-mod-fg); }
  .chip.ren { background: var(--chip-ren-bg); color: var(--chip-ren-fg); }
  .chip.del { background: var(--chip-del-bg); color: var(--chip-del-fg); }
  .banner {
    background: var(--banner-bg); border: 1px solid var(--banner-border); color: var(--banner-text);
    border-radius: 10px; padding: 10px 16px; font-size: 13px; display: flex; justify-content: space-between; align-items: center; gap: 10px;
  }
  .token-box { background: #0d1321; color: #86efac; padding: 13px 16px; border-radius: 9px; font-family: var(--mono); font-size: 13px; word-break: break-all; margin: 10px 0; border: 1px solid rgba(134,239,172,.2); }
  .prompt-card {
    border: 1px solid var(--border); border-radius: 11px; padding: 14px 16px; background: var(--bg-subtle);
  }
  .step-num {
    display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px;
    border-radius: 7px; font-size: 11px; font-weight: 700; font-family: var(--mono);
    background: linear-gradient(135deg, var(--primary), var(--primary-2)); color: #fff; margin-right: 6px;
  }
  .grid-2 { display: grid; grid-template-columns: 1fr auto; gap: 10px; align-items: center; }

  /* Modal & Toast */
  .modal-backdrop {
    position: fixed; inset: 0; background: rgba(10, 14, 23, .56); backdrop-filter: blur(4px);
    display: flex; align-items: center; justify-content: center; padding: 16px; z-index: 1000;
  }
  .modal-card {
    width: 100%; max-width: 450px; background: var(--surface); border: 1px solid var(--border);
    border-radius: 16px; padding: 24px 26px; box-shadow: var(--shadow-lg);
  }
  .modal-card h3 { margin: 0 0 16px; font-size: 17px; font-weight: 700; }
  .modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 18px; }
  .toast {
    position: fixed; bottom: 22px; right: 22px; background: #0f172a; color: #f8fafc;
    border: 1px solid rgba(255,255,255,.12); padding: 10px 16px; border-radius: 10px;
    font-size: 13px; font-weight: 500; z-index: 1100; box-shadow: var(--shadow-lg);
    display: inline-flex; align-items: center; gap: 8px;
  }

  @media (max-width: 860px) {
    main { flex-direction: column; }
    .sidebar { width: 100%; max-height: 40vh; border-right: none; border-bottom: 1px solid var(--border); }
    header { height: auto; padding: 10px 14px; flex-wrap: wrap; }
    .viewer { padding: 14px; }
    .card { padding: 18px 20px; }
  }
</style>
</head>
<body>
<div id="login-view" class="hidden">
  <button class="sm login-theme theme-toggle" type="button" title="切换浅色/深色/跟随系统"></button>
  <div class="login-card">
    <div class="login-brand">
      <svg class="login-brand-logo" width="44" height="44" viewBox="0 0 560 560" fill="none" aria-label="SameProject"><g transform="translate(24 24)"><path fill="var(--brand-ink)" d="M 164 0 H 444 A 68 68 0 0 1 512 68 V 144 A 68 68 0 0 1 444 212 H 270 L 204 167 H 444 A 23 23 0 0 0 467 144 V 68 A 23 23 0 0 0 444 45 H 122 V 154 L 406 320 V 402 L 361 441 V 346 L 77 180 V 74 Z"/><polygon fill="var(--brand-ink)" points="0,467 329,467 276,512 0,512"/><rect fill="var(--brand-accent)" x="122" y="77" width="312" height="45"/><path fill="var(--brand-accent)" d="M 45 95 L 0 134 V 220 L 284 389 H 0 V 434 H 328 V 360 L 45 194 Z"/></g></svg>
      <div>
        <h1>SameProject</h1>
        <p id="login-subtitle">私有跨设备项目同步与文档控制台</p>
      </div>
    </div>
    <form id="login-form">
      <div id="cred-fields">
        <div class="field"><label>用户名</label><input id="u-input" type="text" autocomplete="username" placeholder="输入管理员账号"></div>
        <div class="field"><label>密码</label><input id="p-input" type="password" autocomplete="current-password" placeholder="输入密码"></div>
      </div>
      <div id="token-field" class="field hidden">
        <label>访问令牌（SAMEPROJECT_TOKEN）</label>
        <input id="t-input" type="password" placeholder="粘贴令牌登录">
      </div>
      <button type="submit" class="primary" style="width:100%;padding:10px;margin-top:4px">登录控制台</button>
      <div id="login-err" class="err hidden"></div>
    </form>
  </div>
</div>

<div id="app-view" class="hidden">
  <header>
    <div class="brand"><svg class="brand-logo" width="28" height="28" viewBox="0 0 560 560" fill="none" aria-label="SameProject"><g transform="translate(24 24)"><path fill="var(--brand-ink)" d="M 164 0 H 444 A 68 68 0 0 1 512 68 V 144 A 68 68 0 0 1 444 212 H 270 L 204 167 H 444 A 23 23 0 0 0 467 144 V 68 A 23 23 0 0 0 444 45 H 122 V 154 L 406 320 V 402 L 361 441 V 346 L 77 180 V 74 Z"/><polygon fill="var(--brand-ink)" points="0,467 329,467 276,512 0,512"/><rect fill="var(--brand-accent)" x="122" y="77" width="312" height="45"/><path fill="var(--brand-accent)" d="M 45 95 L 0 134 V 220 L 284 389 H 0 V 434 H 328 V 360 L 45 194 Z"/></g></svg> SameProject</div>
    <div class="tabs">
      <button class="tab active" data-tab="files" id="tab-btn-files">文件与阅读</button>
      <button class="tab" data-tab="history" id="tab-btn-history">历史快照</button>
      <button class="tab" data-tab="logs" id="tab-btn-logs">同步日志</button>
      <button class="tab" data-tab="tokens" id="tab-btn-tokens">设备与令牌</button>
    </div>
    <div class="user-bar">
      <button class="sm theme-toggle" type="button" title="切换浅色/深色/跟随系统"></button>
      <span class="user-pill"><span class="user-avatar" id="user-avatar">S</span><span id="whoami"></span></span>
      <button class="sm ghost" id="logout-btn">退出</button>
    </div>
  </header>

  <!-- Files & Reader -->
  <main id="tab-files">
    <aside class="sidebar">
      <div class="side-sec">
        <div class="side-title">
          <span class="side-title-left" id="toggle-proj-panel" title="展开/收起项目列表">
            <span class="proj-group-chev" id="proj-panel-chev"></span>
            <span>项目列表</span>
            <span id="proj-total-badge" class="badge">0</span>
          </span>
          <div style="display:flex;gap:4px">
            <button class="sm ghost" id="toggle-all-groups-btn" title="全部展开或收起分组">收起分组</button>
            <button class="sm primary" id="new-proj-btn">+ 新建</button>
          </div>
        </div>
        <div id="proj-list" class="proj-list"></div>
      </div>
      <div class="side-sec" style="padding:9px 14px;display:flex;gap:6px;align-items:center">
        <div class="search-wrap" style="flex:1">
          <span id="search-ico-slot"></span>
          <input id="file-filter" type="text" placeholder="搜索当前项目文件...">
        </div>
        <button class="sm ghost" id="toggle-tree-dirs-btn" title="展开或收起全部文件夹" style="flex-shrink:0">展开</button>
      </div>
      <div id="file-tree" class="file-tree"></div>
    </aside>

    <section class="content">
      <div id="cur-proj-bar" class="cur-proj-bar hidden">
        <div style="display:flex;align-items:center;gap:9px;flex-wrap:wrap">
          <span class="group-chip" id="cur-proj-group">未分组</span>
          <strong id="cur-proj-title"></strong>
          <span class="id-pill" id="cur-proj-id" title="点击复制项目 ID" style="cursor:pointer"></span>
          <span id="cur-proj-desc"></span>
        </div>
        <button class="sm" id="edit-proj-meta-btn">编辑分组 / 名称</button>
      </div>
      <div id="snapshot-banner" class="banner hidden" style="margin:12px 22px 0">
        <span id="snapshot-banner-text"></span>
        <div style="display:flex;gap:6px">
          <button class="sm primary" id="restore-snap-btn">整项目恢复到此快照</button>
          <button class="sm" id="exit-snap-btn">返回最新版</button>
        </div>
      </div>
      <div class="toolbar">
        <div class="filepath" id="cur-filepath">请选择左侧项目与文件</div>
        <div class="actions">
          <div id="view-mode-toggle" class="seg-toggle hidden">
            <button type="button" id="mode-preview-btn" class="active">预览</button>
            <button type="button" id="mode-source-btn">原文</button>
          </div>
          <button class="sm hidden" id="back-overview-btn">项目概览</button>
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
      <div id="viewer" class="viewer">
        <div class="empty">
          <div class="empty-ico" id="empty-ico-slot"></div>
          <div>从左侧选择一个项目和文件开始阅读或管理</div>
        </div>
      </div>
    </section>
  </main>

  <!-- History & Snapshots -->
  <section id="tab-history" class="panel hidden">
    <div class="panel-inner">
      <div class="panel-hdr">
        <div>
          <h2>版本历史与快照回滚</h2>
          <p class="panel-sub">每次同步均保留不可变快照，可随时预览或一键恢复整项目 / 单文件</p>
        </div>
        <select id="hist-proj-select"></select>
      </div>
      <div id="hist-list" style="display:flex;flex-direction:column;gap:12px"></div>
    </div>
  </section>

  <!-- Sync Logs -->
  <section id="tab-logs" class="panel hidden">
    <div class="panel-inner">
      <div class="panel-hdr">
        <div>
          <h2>全站同步日志</h2>
          <p class="panel-sub">实时追踪各设备与网页端的每一次变更明细</p>
        </div>
        <button class="sm" id="refresh-logs-btn">刷新日志</button>
      </div>
      <div id="logs-list" style="display:flex;flex-direction:column;gap:12px"></div>
    </div>
  </section>

  <!-- Devices & Tokens -->
  <section id="tab-tokens" class="panel hidden">
    <div class="panel-inner">
      <div class="row-card">
        <h3 style="margin:0 0 6px;font-size:16px">小白一键接入（复制发给你的 AI 工具即可）</h3>
        <p style="margin:0 0 14px;color:var(--muted);font-size:13px">不用自己敲命令！把下面对应场景的话复制发给你正在用的 AI 工具（如 <strong>Codex / WorkBuddy / Antigravity / Claude Code</strong> 等），让它直接替你操作：</p>

        <div style="display:flex;flex-direction:column;gap:12px">
          <div class="prompt-card">
            <div class="grid-2" style="margin-bottom:8px">
              <div style="display:flex;align-items:center"><span class="step-num">01</span><strong>首次在这台电脑安装并接入 SameProject</strong></div>
              <button class="sm primary copy-prompt-btn" data-target="prompt-setup">复制提示词</button>
            </div>
            <pre id="prompt-setup" style="margin:0;white-space:pre-wrap;font-family:var(--sans);font-size:13px;line-height:1.65;color:var(--text-2)"></pre>
          </div>

          <div class="prompt-card">
            <div class="grid-2" style="margin-bottom:8px">
              <div style="display:flex;align-items:center"><span class="step-num">02</span><strong>换设备 / 换 AI 后，让新工具接手继续干活</strong></div>
              <button class="sm primary copy-prompt-btn" data-target="prompt-resume">复制提示词</button>
            </div>
            <pre id="prompt-resume" style="margin:0;white-space:pre-wrap;font-family:var(--sans);font-size:13px;line-height:1.65;color:var(--text-2)"></pre>
          </div>

          <div class="prompt-card">
            <div class="grid-2" style="margin-bottom:8px">
              <div style="display:flex;align-items:center"><span class="step-num">03</span><strong>准备下班 / 切换工具前，让当前 AI 做好交接</strong></div>
              <button class="sm primary copy-prompt-btn" data-target="prompt-handoff">复制提示词</button>
            </div>
            <pre id="prompt-handoff" style="margin:0;white-space:pre-wrap;font-family:var(--sans);font-size:13px;line-height:1.65;color:var(--text-2)"></pre>
          </div>
        </div>

        <details style="margin-top:14px">
          <summary style="cursor:pointer;font-size:12.5px;color:var(--muted)">高级：手动命令行参考（开发者用）</summary>
          <pre class="code-view" id="cli-help-box" style="margin:10px 0 0"></pre>
        </details>
      </div>

      <div class="row-card">
        <h3 style="margin:0 0 6px;font-size:16px">设备令牌管理</h3>
        <p style="margin:0 0 12px;color:var(--muted);font-size:13px">客户端可直接通过 <code>sameproject.py login</code> 账密登录自动签发；需要手动配置或更换旧令牌时，可在此签发、一键轮换或吊销。</p>
        <div style="display:flex;gap:8px;max-width:480px;margin-bottom:14px">
          <input id="new-token-label" type="text" placeholder="设备备注名，如：公司 PC / 家里 Mac">
          <button class="primary" id="create-token-btn" style="flex-shrink:0">生成令牌</button>
        </div>
        <div id="issued-token-area" class="hidden" style="margin-bottom:14px">
          <div style="font-size:12.5px;color:var(--warn);font-weight:600">新令牌仅显示这一次，请立即复制保存：</div>
          <div id="issued-token-val" class="token-box"></div>
          <button class="sm primary" id="copy-token-btn">复制令牌</button>
        </div>
        <div id="tokens-list"></div>
      </div>

      <div class="row-card" id="mcp-card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px">
          <h3 style="margin:0;font-size:16px">MCP 远程接入（Streamable HTTP）</h3>
          <span id="mcp-status-pill" class="badge">加载中...</span>
        </div>
        <p style="margin:0 0 12px;color:var(--muted);font-size:13px">支持所有兼容标准 MCP（Streamable HTTP）协议的 AI 工具与远程 Agent，按需自由配置各项目读写权限；每次写入均自动生成不可变快照，随时可一键回滚。</p>
        <div class="banner" style="margin-bottom:14px">
          <span>安全硬防护：<code>.env</code>、<code>*.env</code> 与 <code>secrets/</code> 目录<strong>永久禁止</strong>被 MCP 读取、搜索或修改（不受本地 <code>.env</code> 同步开关影响）。</span>
        </div>

        <div class="prompt-card" style="margin-bottom:14px">
          <div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-bottom:12px">
            <label style="display:inline-flex;align-items:center;gap:7px;font-size:13.5px;font-weight:600;cursor:pointer">
              <input id="mcp-enabled" type="checkbox" style="width:auto;margin:0">
              启用 <code>/mcp</code> 远程端点
            </label>
            <div style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap">
              <span style="font-size:13px;color:var(--muted)">全局默认权限：</span>
              <select id="mcp-default-access" style="width:auto;min-width:210px">
                <option value="write">可读写（查看 / 搜索 / 写入与追加交接）</option>
                <option value="read">仅只读（仅查看 / 搜索，隐藏写入工具）</option>
              </select>
            </div>
          </div>

          <div style="font-size:12.5px;color:var(--muted);margin-bottom:8px;font-weight:600">按项目单独覆盖权限（修改后立即生效，无需重启服务）：</div>
          <div id="mcp-project-rules" style="display:flex;flex-direction:column;gap:6px;margin-bottom:12px"></div>

          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            <button type="button" class="primary" id="save-mcp-btn">保存 MCP 权限</button>
            <span id="mcp-save-msg" style="font-size:12.5px;color:var(--muted)"></span>
          </div>
        </div>

        <div class="prompt-card" style="margin-bottom:14px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
            <div style="display:flex;align-items:center"><span class="step-num">01</span><strong>确认本次 MCP 接入使用的令牌</strong></div>
            <span id="mcp-token-ready-pill" class="badge">未选择明文令牌</span>
          </div>
          <p style="margin:0 0 10px;font-size:12.5px;color:var(--muted)">下方文案阅读时令牌始终用 <code>*</code> 遮罩显示；点击复制时会自动填入你确认的真实明文令牌（仅当前页内存暂存，关闭或刷新页面即清空）。</p>

          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
            <select id="mcp-token-select" style="flex:1;min-width:240px"></select>
          </div>

          <div id="mcp-token-helper" class="hidden" style="margin-bottom:10px;padding:10px 12px;border:1px dashed var(--border);border-radius:9px;background:var(--surface)">
            <div id="mcp-token-helper-tip" style="font-size:12px;color:var(--muted);margin-bottom:8px"></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="mcp-manual-token" type="password" autocomplete="off" placeholder="粘贴该令牌的明文（仅用于本页复制，不在预览区显示）" style="flex:1;min-width:220px">
              <button type="button" class="sm primary" id="mcp-apply-manual-btn">确认使用</button>
              <button type="button" class="sm" id="mcp-rotate-selected-btn">轮换并载入新明文</button>
            </div>
          </div>

          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <input id="mcp-new-token-label" type="text" placeholder="或直接新建专用令牌备注，如：云端 Agent / 外部 AI 客户端" style="flex:1;min-width:220px">
            <button type="button" class="primary" id="mcp-create-token-btn" style="flex-shrink:0">新建令牌并载入</button>
          </div>
        </div>

        <div class="prompt-card" style="display:flex;flex-direction:column;gap:14px">
          <div>
            <div class="grid-2" style="margin-bottom:8px">
              <div style="display:flex;align-items:center"><span class="step-num">02</span><strong>复制发给你的 AI 工具 / Harness（阅读时 <code>*</code> 遮罩，复制时含明文）</strong></div>
              <button type="button" class="sm primary" id="copy-mcp-prompt-btn">复制接入文案</button>
            </div>
            <pre id="mcp-harness-prompt" style="margin:0;white-space:pre-wrap;font-family:var(--sans);font-size:13px;line-height:1.65;color:var(--text-2);background:var(--surface);border:1px solid var(--border);border-radius:9px;padding:12px 14px"></pre>
          </div>

          <div>
            <div class="grid-2" style="margin-bottom:6px">
              <div style="font-size:13px"><strong>MCP 端点地址（Streamable HTTP）</strong></div>
              <button type="button" class="sm" id="copy-mcp-url-btn">复制端点地址</button>
            </div>
            <div id="mcp-endpoint-url" class="token-box" style="margin:0;color:#7dd3fc"></div>
          </div>

          <details>
            <summary style="cursor:pointer;font-size:12.5px;color:var(--muted)">展开标准 MCP JSON 配置（阅读时 <code>*</code> 遮罩，复制时含明文）</summary>
            <div class="grid-2" style="margin:10px 0 6px">
              <span style="font-size:12.5px;color:var(--muted)">适用于支持 JSON 粘贴配置 Remote MCP 的客户端</span>
              <button type="button" class="sm" id="copy-mcp-cfg-btn">复制 JSON 配置</button>
            </div>
            <pre id="mcp-config-snippet" class="code-view" style="margin:0"></pre>
          </details>
        </div>
      </div>

      <div class="row-card" id="password-card">
        <h3 style="margin:0 0 6px;font-size:16px">修改登录密码</h3>
        <p style="margin:0 0 14px;color:var(--muted);font-size:13px">修改后立即生效（持久化保存，重启容器不丢失），其他浏览器会话将自动退出。</p>
        <form id="pwd-form" style="display:grid;gap:10px;max-width:420px">
          <input id="cur-pwd" type="password" autocomplete="current-password" placeholder="当前密码" required>
          <input id="new-pwd" type="password" autocomplete="new-password" placeholder="新密码（至少 8 位）" required minlength="8">
          <input id="new-pwd2" type="password" autocomplete="new-password" placeholder="再次确认新密码" required minlength="8">
          <div style="display:flex;align-items:center;gap:10px;margin-top:2px">
            <button type="submit" class="primary">保存新密码</button>
            <span id="pwd-msg" style="font-size:12.5px"></span>
          </div>
        </form>
      </div>
    </div>
  </section>
</div>

<div id="proj-modal" class="modal-backdrop hidden">
  <div class="modal-card">
    <h3 id="proj-modal-title">编辑项目信息</h3>
    <form id="proj-modal-form">
      <div class="field" id="pm-id-field">
        <label>项目 ID（英文/数字/连字符，如 wolf-activity）</label>
        <input id="pm-id" type="text" placeholder="如：wolf-activity" required>
      </div>
      <div class="field">
        <label>所属大项目 / 分组（如：狼人杀产品工作、测试试点、个人工具）</label>
        <input id="pm-group" type="text" list="pm-group-list" placeholder="留空归入「未分组」">
        <datalist id="pm-group-list"></datalist>
      </div>
      <div class="field">
        <label>项目中文名称（让人一眼看懂这是什么）</label>
        <input id="pm-name" type="text" placeholder="如：活动设计文档与素材">
      </div>
      <div class="field">
        <label>一句话说明（可选）</label>
        <input id="pm-desc" type="text" placeholder="如：存放活动 PRD、排期和配图">
      </div>
      <div class="modal-actions">
        <button type="button" id="pm-cancel">取消</button>
        <button type="submit" class="primary" id="pm-submit">保存</button>
      </div>
    </form>
  </div>
</div>

<div id="toast" class="toast hidden"></div>

<script>
const ICONS = {
  files: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
  history: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/></svg>',
  logs: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
  key: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6"/><path d="m15.5 7.5 3 3L22 7l-3-3"/></svg>',
  chev: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>',
  folder: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"/></svg>',
  doc: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>',
  img: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/></svg>',
  code: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
  search: '<svg width="14" height="14" class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>',
  edit: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/></svg>',
  copy: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>',
  clock: '<svg width="14" height="14" class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
  laptop: '<svg width="14" height="14" class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12" rx="2"/><line x1="2" y1="20" x2="22" y2="20"/></svg>',
  sun: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>',
  moon: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>',
  sys: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>',
};

const ACTION_LABELS = {
  'sync': '设备同步',
  'web-edit': '网页编辑',
  'web-upload': '网页上传',
  'web-rename': '网页重命名',
  'web-delete': '安全删除',
  'web-restore': '网页快照恢复',
  'restore': '快照恢复',
  'mcp-write': 'MCP 写入',
};
function fmtAction(a) { return ACTION_LABELS[a] || a; }

const state = {
  authMode: 'password',
  user: null,
  projects: [],
  project: null,
  version: null,
  headVersion: null,
  files: [],
  file: null,
  loadedFile: null,
  editing: false,
  viewMode: 'preview',
  rawText: '',
  tab: 'files',
};

const $ = (id) => document.getElementById(id);
function mountStaticIcons() {
  $('tab-btn-files').innerHTML = ICONS.files + ' 文件与阅读';
  $('tab-btn-history').innerHTML = ICONS.history + ' 历史快照';
  $('tab-btn-logs').innerHTML = ICONS.logs + ' 同步日志';
  $('tab-btn-tokens').innerHTML = ICONS.key + ' 设备与令牌';
  $('proj-panel-chev').innerHTML = ICONS.chev;
  $('search-ico-slot').innerHTML = ICONS.search;
  $('empty-ico-slot').innerHTML = ICONS.doc;
  $('edit-proj-meta-btn').innerHTML = ICONS.edit + ' 编辑分组 / 名称';
}
mountStaticIcons();

function toast(msg) {
  const el = $('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add('hidden'), 2600);
}

const THEME_ORDER = ['system', 'light', 'dark'];
const THEME_META = {
  system: {ico: ICONS.sys, label: '跟随系统'},
  light: {ico: ICONS.sun, label: '浅色'},
  dark: {ico: ICONS.moon, label: '深色'},
};
function applyTheme(mode) {
  const m = THEME_ORDER.includes(mode) ? mode : 'system';
  if (m === 'system') document.documentElement.removeAttribute('data-theme');
  else document.documentElement.setAttribute('data-theme', m);
  try { localStorage.setItem('sameproject_theme', m); } catch (e) {}
  document.querySelectorAll('.theme-toggle').forEach(btn => {
    btn.innerHTML = THEME_META[m].ico + '<span>' + THEME_META[m].label + '</span>';
  });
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
      toast('主题已切换：' + THEME_META[next].label);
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
  if (n < 1073741824) return (n / 1048576).toFixed(2) + ' MB';
  return (n / 1073741824).toFixed(2) + ' GB';
}
function fmtTime(iso) {
  if (!iso) return '-';
  try { return new Date(iso).toLocaleString('zh-CN', {hour12: false}); } catch { return iso; }
}
function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function fileIcon(path) {
  if (/\.(png|jpe?g|gif|webp|svg|bmp|ico)$/i.test(path)) return ICONS.img;
  if (/\.(py|js|ts|tsx|jsx|json|yaml|yml|toml|html|css|sh|ps1|sql)$/i.test(path)) return ICONS.code;
  return ICONS.doc;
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

const WEB_TEXT_MAX = 2 * 1024 * 1024;
const WEB_HTML_MAX = 10 * 1024 * 1024;
const WEB_IMG_MAX = 15 * 1024 * 1024;
const WEB_PDF_MAX = 25 * 1024 * 1024;
const TAB_ROUTE_ALIASES = {files: 'files', history: 'history', logs: 'logs', tokens: 'tokens', devices: 'tokens'};
const TAB_TO_SLUG = {files: 'files', history: 'history', logs: 'logs', tokens: 'devices'};
let routeSyncing = false;

function parseRoute() {
  const raw = (location.hash || '').replace(/^#\/?/, '');
  if (!raw) return {tab: 'files', project: null, file: null, version: null};
  const [pathPart, queryPart = ''] = raw.split('?');
  const segs = pathPart.split('/').filter(Boolean).map(s => { try { return decodeURIComponent(s); } catch { return s; } });
  const tab = TAB_ROUTE_ALIASES[segs[0]] || 'files';
  const params = new URLSearchParams(queryPart);
  const project = segs[1] || params.get('p') || null;
  const file = params.get('f') || (tab === 'files' && segs.length > 2 ? segs.slice(2).join('/') : null);
  const version = params.get('v') || null;
  return {tab, project, file, version};
}

function buildRouteHash() {
  const slug = TAB_TO_SLUG[state.tab] || 'files';
  if (state.tab === 'logs' || state.tab === 'tokens') return `#/${slug}`;
  if (state.tab === 'history') {
    const p = ($('hist-proj-select') && $('hist-proj-select').value) || state.project;
    return p ? `#/history/${encodeURIComponent(p)}` : '#/history';
  }
  if (!state.project) return '#/files';
  const q = new URLSearchParams();
  if (state.file) q.set('f', state.file);
  if (state.version) q.set('v', state.version);
  const qs = q.toString();
  return `#/files/${encodeURIComponent(state.project)}${qs ? '?' + qs : ''}`;
}

function syncRoute(replace = false) {
  const next = buildRouteHash();
  if (location.hash === next) return;
  routeSyncing = true;
  try {
    if (replace) history.replaceState(null, '', next);
    else history.pushState(null, '', next);
  } catch {
    location.hash = next;
  }
  setTimeout(() => { routeSyncing = false; }, 0);
}

async function activateTab(tabName, {updateHash = true, histProject = null} = {}) {
  const valid = ['files', 'history', 'logs', 'tokens'].includes(tabName) ? tabName : 'files';
  state.tab = valid;
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === valid));
  ['files', 'history', 'logs', 'tokens'].forEach(t => $('tab-' + t).classList.toggle('hidden', t !== valid));
  if (valid === 'history') {
    if (histProject && state.projects.some(p => p.project_id === histProject)) {
      $('hist-proj-select').value = histProject;
    }
    if (updateHash) syncRoute();
    await loadHistory();
  } else if (valid === 'logs') {
    if (updateHash) syncRoute();
    await loadLogs();
  } else if (valid === 'tokens') {
    if (updateHash) syncRoute();
    await loadTokens();
  } else if (updateHash) {
    syncRoute();
  }
}

async function applyRouteFromHash() {
  const route = parseRoute();
  if (route.project && state.projects.some(p => p.project_id === route.project)) {
    state.project = route.project;
    state.file = route.file;
    state.version = route.version;
  } else if (!state.project && state.projects.length) {
    state.project = state.projects[0].project_id;
  }
  if (state.project) {
    await selectProject(state.project, state.version, {preferredFile: state.file, updateHash: false});
  }
  await activateTab(route.tab, {updateHash: false, histProject: route.project});
  syncRoute(true);
}

window.addEventListener('hashchange', () => {
  if (routeSyncing || !state.user) return;
  applyRouteFromHash().catch(err => toast(err.message));
});

async function init() {
  const status = await api('/api/auth/status');
  state.authMode = status.mode;
  if (!status.authenticated) {
    showLogin();
    return;
  }
  state.user = status.user;
  $('whoami').textContent = status.user;
  $('user-avatar').textContent = (status.user || 'S').slice(0, 1).toUpperCase();
  $('login-view').classList.add('hidden');
  $('app-view').classList.remove('hidden');
  $('prompt-setup').textContent =
`请帮我在这台电脑上配置 SameProject 跨工具同步：
1. 如果本机还没有客户端，请从 https://github.com/zacklz/SameProject 下载到 ~/.local/share/sameproject，并运行 sameproject.py harness sync，一键把 SameProject 技能与本机项目索引同步到本机已安装的全部 AI 工具（如 Codex / WorkBuddy / Antigravity / Claude Code / Cursor 等，只需装一次，无需逐个工具重复配置）。
2. 连接到我的私有同步服务：${location.origin}（我会通过账密登录或在控制台签发的设备令牌授权，不要让我在聊天里发密码）。
3. 装好后帮我查看服务端已有哪些项目，并问我要同步到本机哪个文件夹；顺便帮我开启后台静默同步（不要弹窗，Windows 用 daemon start 避免触发开机自启拦截）。`;
  $('prompt-resume').textContent =
`请用 SameProject 同步并接手当前项目：先拉取最新内容，阅读项目里的交接笔记（如 HANDOFF.md 或 notes/progress.md），用几句话告诉我上次做到哪里、定过哪些结论以及下一步待办，确认后我们接着做。`;
  $('prompt-handoff').textContent =
`我准备换一台电脑（或换一个 AI 工具）继续这个项目。请把本轮已经确认的结论、完成的工作、关键文件路径和下一步待办整理写进项目的交接笔记（如 HANDOFF.md 或 notes/progress.md），并用 SameProject 同步上传到服务端，告诉我同步结果。`;
  $('cli-help-box').textContent =
`# 1. 一键同步技能到本机全部已装 AI 工具（WorkBuddy/Claude/Codex/Cursor/AGY 等）
python3 ~/.local/share/sameproject/sameproject.py harness sync

# 2. 账密登录（自动保存设备令牌，无需配环境变量）
python3 ~/.local/share/sameproject/sameproject.py login --server ${location.origin} --label "我的设备"

# 3. 一键接入已有项目（全目录同步）
python3 ~/.local/share/sameproject/sameproject.py join --project <项目ID> --workspace <本地目录> --server ${location.origin}

# 4. 启动零弹窗静默后台守护（Windows 推荐 daemon start 零注册表写入；macOS 可用 daemon install）
python3 ~/.local/share/sameproject/sameproject.py daemon start`;
  $('password-card').classList.toggle('hidden', state.authMode !== 'password');
  const res = await api('/api/projects');
  state.projects = res.projects;
  renderProjects();
  await applyRouteFromHash();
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
  btn.addEventListener('click', () => activateTab(btn.dataset.tab));
});

async function loadProjects() {
  const res = await api('/api/projects');
  state.projects = res.projects;
  renderProjects();
  if (!state.project && state.projects.length) {
    await selectProject(state.projects[0].project_id);
  } else if (state.project) {
    await selectProject(state.project, state.version, {preferredFile: state.file});
  }
}

function loadCollapsedSet(key) {
  try { return new Set(JSON.parse(localStorage.getItem(key) || '[]')); } catch { return new Set(); }
}
function saveCollapsedSet(key, set) {
  try { localStorage.setItem(key, JSON.stringify(Array.from(set))); } catch {}
}
const collapsedGroups = loadCollapsedSet('sp_collapsed_groups');
const expandedDirs = loadCollapsedSet('sp_expanded_dirs');
let projPanelCollapsed = false;
try { projPanelCollapsed = localStorage.getItem('sp_proj_panel_collapsed') === '1'; } catch {}

function projectLabel(p) {
  if (!p) return '';
  return p.display_name ? `${p.display_name} (${p.project_id})` : p.project_id;
}
function findProject(id) {
  return state.projects.find(p => p.project_id === id) || null;
}

function updateProjPanelUI() {
  $('proj-list').classList.toggle('collapsed', projPanelCollapsed);
  $('proj-panel-chev').style.transform = projPanelCollapsed ? 'rotate(-90deg)' : '';
  $('toggle-all-groups-btn').classList.toggle('hidden', projPanelCollapsed);
}
$('toggle-proj-panel').addEventListener('click', () => {
  projPanelCollapsed = !projPanelCollapsed;
  try { localStorage.setItem('sp_proj_panel_collapsed', projPanelCollapsed ? '1' : '0'); } catch {}
  updateProjPanelUI();
});
$('toggle-all-groups-btn').addEventListener('click', () => {
  const names = Array.from(new Set(state.projects.map(p => p.group_name || '未分组')));
  const allCollapsed = names.length > 0 && names.every(n => collapsedGroups.has(n));
  if (allCollapsed) names.forEach(n => collapsedGroups.delete(n));
  else names.forEach(n => collapsedGroups.add(n));
  saveCollapsedSet('sp_collapsed_groups', collapsedGroups);
  renderProjects();
});

let modalMode = 'edit';
let modalProjectId = null;
function openProjectModal(mode, projectObj = null) {
  modalMode = mode;
  modalProjectId = projectObj ? projectObj.project_id : null;
  const groups = Array.from(new Set(state.projects.map(p => p.group_name).filter(Boolean))).sort();
  $('pm-group-list').innerHTML = groups.map(g => `<option value="${esc(g)}"></option>`).join('');
  if (mode === 'create') {
    $('proj-modal-title').textContent = '新建同步项目';
    $('pm-id-field').classList.remove('hidden');
    $('pm-id').required = true;
    $('pm-id').value = '';
    $('pm-group').value = '';
    $('pm-name').value = '';
    $('pm-desc').value = '';
    $('pm-submit').textContent = '创建项目';
  } else {
    $('proj-modal-title').textContent = `编辑项目信息 · ${projectObj.project_id}`;
    $('pm-id-field').classList.add('hidden');
    $('pm-id').required = false;
    $('pm-id').value = projectObj.project_id;
    $('pm-group').value = projectObj.group_name || '';
    $('pm-name').value = projectObj.display_name || '';
    $('pm-desc').value = projectObj.description || '';
    $('pm-submit').textContent = '保存修改';
  }
  $('proj-modal').classList.remove('hidden');
  (mode === 'create' ? $('pm-id') : $('pm-group')).focus();
}
function closeProjectModal() { $('proj-modal').classList.add('hidden'); }
$('pm-cancel').addEventListener('click', closeProjectModal);
$('proj-modal').addEventListener('click', (e) => { if (e.target === $('proj-modal')) closeProjectModal(); });
$('proj-modal-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const group_name = $('pm-group').value.trim();
  const display_name = $('pm-name').value.trim();
  const description = $('pm-desc').value.trim();
  try {
    if (modalMode === 'create') {
      const id = $('pm-id').value.trim();
      if (!id) return;
      const title = display_name || id;
      await api(`/api/projects/${encodeURIComponent(id)}/file`, {
        method: 'PUT', json: {path: 'HANDOFF.md', content: `# ${title}\n\n## 当前进展\n- 项目已创建（ID：\`${id}\`）。\n`},
      });
      await api(`/api/projects/${encodeURIComponent(id)}/meta`, {
        method: 'PUT', json: {group_name, display_name, description},
      });
      state.project = id;
      state.file = 'HANDOFF.md';
      closeProjectModal();
      await loadProjects();
      toast('项目已创建');
    } else {
      await api(`/api/projects/${encodeURIComponent(modalProjectId)}/meta`, {
        method: 'PUT', json: {group_name, display_name, description},
      });
      closeProjectModal();
      await loadProjects();
      toast('项目分组与名称已更新');
    }
  } catch (err) { toast('操作失败：' + err.message); }
});

function renderCurrentProjectBar() {
  const bar = $('cur-proj-bar');
  const p = findProject(state.project);
  if (!p) { bar.classList.add('hidden'); return; }
  bar.classList.remove('hidden');
  $('cur-proj-group').textContent = p.group_name || '未分组';
  $('cur-proj-title').textContent = p.display_name || p.project_id;
  $('cur-proj-id').innerHTML = `ID: ${esc(p.project_id)} ${ICONS.copy}`;
  $('cur-proj-desc').textContent = p.description ? `· ${p.description}` : '';
}
$('cur-proj-id').addEventListener('click', async () => {
  if (!state.project) return;
  await navigator.clipboard.writeText(state.project);
  toast(`已复制项目 ID：${state.project}`);
});
$('edit-proj-meta-btn').addEventListener('click', () => {
  const p = findProject(state.project);
  if (p) openProjectModal('edit', p);
});

function renderProjects() {
  updateProjPanelUI();
  $('proj-total-badge').textContent = String(state.projects.length);
  const list = $('proj-list');
  list.innerHTML = '';
  const sel = $('hist-proj-select');
  sel.innerHTML = '';
  if (!state.projects.length) {
    list.innerHTML = '<div style="color:var(--muted);font-size:12.5px;padding:10px 6px">暂无项目，点右上角「+ 新建」或从客户端同步</div>';
    renderCurrentProjectBar();
    return;
  }

  const groups = new Map();
  for (const p of state.projects) {
    const g = p.group_name || '未分组';
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(p);
  }
  const allCollapsed = Array.from(groups.keys()).every(g => collapsedGroups.has(g));
  $('toggle-all-groups-btn').textContent = allCollapsed ? '展开分组' : '收起分组';

  for (const [gName, items] of groups.entries()) {
    const grp = document.createElement('div');
    const isCollapsed = collapsedGroups.has(gName);
    grp.className = 'proj-group' + (isCollapsed ? ' collapsed' : '');

    const hdr = document.createElement('div');
    hdr.className = 'proj-group-hdr';
    hdr.innerHTML = `
      <span class="proj-group-left">
        <span class="proj-group-chev">${ICONS.chev}</span>
        <span>${esc(gName)}</span>
      </span>
      <span class="badge">${items.length}</span>`;
    hdr.onclick = () => {
      if (collapsedGroups.has(gName)) collapsedGroups.delete(gName);
      else collapsedGroups.add(gName);
      saveCollapsedSet('sp_collapsed_groups', collapsedGroups);
      renderProjects();
    };
    grp.appendChild(hdr);

    const body = document.createElement('div');
    body.className = 'proj-group-body';
    for (const p of items) {
      const div = document.createElement('div');
      div.className = 'proj-item' + (p.project_id === state.project ? ' active' : '');
      const titleText = p.display_name || p.project_id;
      div.innerHTML = `
        <div class="proj-row-top">
          <span class="proj-name" title="${esc(titleText)}">${esc(titleText)}</span>
          <div style="display:flex;align-items:center;gap:4px;flex-shrink:0">
            <span class="badge" title="文件数">${p.file_count}</span>
            <button type="button" class="icon-btn edit-meta-btn" title="编辑分组/名称">${ICONS.edit}</button>
          </div>
        </div>
        <div class="proj-row-meta">
          <span class="id-pill copy-id-pill" title="点击复制项目 ID：${esc(p.project_id)}">ID: ${esc(p.project_id)}</span>
        </div>
        ${p.description ? `<div class="proj-desc" title="${esc(p.description)}">${esc(p.description)}</div>` : ''}`;
      div.onclick = () => selectProject(p.project_id, null);
      div.querySelector('.edit-meta-btn').onclick = (e) => {
        e.stopPropagation();
        openProjectModal('edit', p);
      };
      div.querySelector('.copy-id-pill').onclick = async (e) => {
        e.stopPropagation();
        await navigator.clipboard.writeText(p.project_id);
        toast(`已复制项目 ID：${p.project_id}`);
      };
      body.appendChild(div);

      const opt = document.createElement('option');
      opt.value = p.project_id;
      opt.textContent = `[${gName}] ${projectLabel(p)} · ${p.file_count} 文件`;
      if (p.project_id === state.project) opt.selected = true;
      sel.appendChild(opt);
    }
    grp.appendChild(body);
    list.appendChild(grp);
  }
  renderCurrentProjectBar();
}

function renderProjectOverview({updateHash = true} = {}) {
  state.file = null;
  state.editing = false;
  renderTree();
  const p = findProject(state.project);
  const title = (p && p.display_name) || state.project || '';
  const totalBytes = state.files.reduce((acc, f) => acc + (f.size || 0), 0);
  $('cur-filepath').innerHTML = `${ICONS.folder} <span>${esc(title)} · 项目概览</span>`;
  updateToolbar();
  if (updateHash) syncRoute();

  if (!state.files.length) {
    $('viewer').innerHTML = `<div class="empty"><div class="empty-ico">${ICONS.doc}</div><div>当前项目没有文件，可点击「+ 新建文档」或「上传文件」</div></div>`;
    return;
  }

  // Group top-level folders and root files for clean visual browsing
  const topFolders = new Map();
  const rootFiles = [];
  for (const f of state.files) {
    const slash = f.path.indexOf('/');
    if (slash === -1) {
      rootFiles.push(f);
    } else {
      const top = f.path.slice(0, slash);
      const bucket = topFolders.get(top) || {count: 0, size: 0};
      bucket.count += 1;
      bucket.size += (f.size || 0);
      topFolders.set(top, bucket);
    }
  }

  let html = `<div class="card">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">
      <div>
        <h2 style="margin:0 0 6px;font-size:22px">${esc(title)}</h2>
        <div class="meta">
          <span class="group-chip">${esc((p && p.group_name) || '未分组')}</span>
          <span style="font-family:var(--mono)">ID: ${esc(state.project)}</span>
          ${p && p.description ? `<span>${esc(p.description)}</span>` : ''}
        </div>
      </div>
    </div>
    <div class="overview-grid">
      <div class="stat-box"><div class="stat-label">文件总数</div><div class="stat-val">${state.files.length}</div></div>
      <div class="stat-box"><div class="stat-label">项目总大小</div><div class="stat-val">${fmtSize(totalBytes)}</div></div>
      <div class="stat-box"><div class="stat-label">最近同步时间</div><div class="stat-val" style="font-size:14px;padding-top:4px">${fmtTime(p && p.saved_at)}</div></div>
    </div>`;

  if (topFolders.size) {
    html += `<h3 style="margin:8px 0 4px;font-size:14px;color:var(--muted)">目录导航（点击展开左侧对应目录）</h3><div class="dir-grid">`;
    for (const [name, info] of Array.from(topFolders.entries()).sort((a, b) => a[0].localeCompare(b[0], 'zh-CN'))) {
      html += `<div class="dir-tile" data-open-dir="${esc(name)}">
        <div class="dir-tile-left">${ICONS.folder}<div style="min-width:0"><div class="dir-tile-name" title="${esc(name)}">${esc(name)}</div><div class="dir-tile-sub">${info.count} 文件 · ${fmtSize(info.size)}</div></div></div>
      </div>`;
    }
    html += `</div>`;
  }

  if (rootFiles.length) {
    html += `<h3 style="margin:22px 0 4px;font-size:14px;color:var(--muted)">根目录文件</h3><div class="dir-grid">`;
    for (const f of rootFiles) {
      html += `<div class="dir-tile" data-open-file="${esc(f.path)}">
        <div class="dir-tile-left">${fileIcon(f.path)}<div style="min-width:0"><div class="dir-tile-name" title="${esc(f.path)}">${esc(f.path)}</div><div class="dir-tile-sub">${fmtSize(f.size)}</div></div></div>
      </div>`;
    }
    html += `</div>`;
  }

  html += `</div>`;
  $('viewer').innerHTML = html;
  $('viewer').querySelectorAll('[data-open-dir]').forEach(tile => {
    tile.onclick = () => {
      const dir = tile.dataset.openDir;
      expandedDirs.add(`${state.project}::${dir}`);
      saveCollapsedSet('sp_expanded_dirs', expandedDirs);
      renderTree();
      const el = $('file-tree').querySelector(`[data-dir-path="${CSS.escape(dir)}"]`);
      if (el) el.scrollIntoView({behavior: 'smooth', block: 'nearest'});
    };
  });
  $('viewer').querySelectorAll('[data-open-file]').forEach(tile => {
    tile.onclick = () => openFile(tile.dataset.openFile);
  });
}

async function selectProject(project, version = null, {preferredFile = null, updateHash = true} = {}) {
  const switched = state.project !== project;
  state.project = project;
  state.version = version;
  state.editing = false;
  if (switched && !preferredFile) state.file = null;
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
  const targetFile = preferredFile;
  if (targetFile && state.files.some(f => f.path === targetFile)) {
    // Auto-expand ancestor folders of the deep-linked file
    const parts = targetFile.split('/').slice(0, -1);
    let acc = '';
    for (const part of parts) {
      acc = acc ? `${acc}/${part}` : part;
      expandedDirs.add(`${state.project}::${acc}`);
    }
    renderTree();
    await openFile(targetFile, {updateHash});
  } else {
    renderProjectOverview({updateHash});
  }
}

function buildNestedTree(files, kw) {
  const root = {dirs: new Map(), files: []};
  for (const f of files) {
    if (kw && !f.path.toLowerCase().includes(kw)) continue;
    const parts = f.path.split('/');
    let node = root;
    let prefix = '';
    for (let i = 0; i < parts.length - 1; i++) {
      prefix = prefix ? `${prefix}/${parts[i]}` : parts[i];
      if (!node.dirs.has(parts[i])) node.dirs.set(parts[i], {name: parts[i], path: prefix, dirs: new Map(), files: []});
      node = node.dirs.get(parts[i]);
    }
    node.files.push(f);
  }
  return root;
}

function countTreeFiles(node) {
  let n = node.files.length;
  for (const child of node.dirs.values()) n += countTreeFiles(child);
  return n;
}

function collectAllDirPaths(node, out = []) {
  for (const child of node.dirs.values()) {
    out.push(child.path);
    collectAllDirPaths(child, out);
  }
  return out;
}

function renderTree() {
  const kw = $('file-filter').value.trim().toLowerCase();
  const tree = $('file-tree');
  tree.innerHTML = '';
  const rootNode = buildNestedTree(state.files, kw);
  const allDirs = collectAllDirPaths(rootNode);
  const anyExpanded = allDirs.some(d => expandedDirs.has(`${state.project}::${d}`));
  const toggleBtn = $('toggle-tree-dirs-btn');
  if (toggleBtn) {
    toggleBtn.classList.toggle('hidden', allDirs.length === 0);
    toggleBtn.textContent = anyExpanded ? '收起' : '展开';
  }

  const renderNode = (node, container, depth) => {
    for (const child of Array.from(node.dirs.values()).sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'))) {
      const key = `${state.project}::${child.path}`;
      const isExpanded = Boolean(kw) || expandedDirs.has(key);
      const total = countTreeFiles(child);
      const h = document.createElement('div');
      h.className = 'tree-dir' + (isExpanded ? '' : ' collapsed');
      h.dataset.dirPath = child.path;
      h.innerHTML = `<span class="proj-group-chev">${ICONS.chev}</span>${ICONS.folder}<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(child.path)}">${esc(child.name)}</span><span class="badge" style="margin-left:auto">${total}</span>`;
      h.onclick = () => {
        if (expandedDirs.has(key)) expandedDirs.delete(key);
        else expandedDirs.add(key);
        saveCollapsedSet('sp_expanded_dirs', expandedDirs);
        renderTree();
      };
      container.appendChild(h);
      const branch = document.createElement('div');
      branch.className = 'tree-branch' + (isExpanded ? '' : ' collapsed');
      renderNode(child, branch, depth + 1);
      container.appendChild(branch);
    }
    for (const f of node.files.sort((a, b) => a.path.localeCompare(b.path, 'zh-CN'))) {
      const name = f.path.includes('/') ? f.path.slice(f.path.lastIndexOf('/') + 1) : f.path;
      const el = document.createElement('div');
      el.className = 'tree-file' + (f.path === state.file ? ' active' : '');
      el.innerHTML = `<span class="tree-file-name">${fileIcon(f.path)}<span title="${esc(f.path)}">${esc(name)}</span></span><span class="tree-size">${fmtSize(f.size)}</span>`;
      el.onclick = () => openFile(f.path);
      container.appendChild(el);
    }
  };
  renderNode(rootNode, tree, 0);
}
$('file-filter').addEventListener('input', renderTree);
$('toggle-tree-dirs-btn').addEventListener('click', () => {
  const allDirs = collectAllDirPaths(buildNestedTree(state.files, ''));
  const anyExpanded = allDirs.some(d => expandedDirs.has(`${state.project}::${d}`));
  for (const d of allDirs) {
    const key = `${state.project}::${d}`;
    if (anyExpanded) expandedDirs.delete(key);
    else expandedDirs.add(key);
  }
  saveCollapsedSet('sp_expanded_dirs', expandedDirs);
  renderTree();
});
$('back-overview-btn').addEventListener('click', () => renderProjectOverview());

function isHtmlFile(path) {
  return /\.(html|htm)$/i.test(path);
}
function isMarkdownFile(path) {
  return /\.(md|markdown)$/i.test(path);
}
function isEnvFile(path) {
  return /(^|\/)(\.env(\..+)?|[^/]+\.env)$/i.test(path);
}
function isTextFile(path) {
  return isEnvFile(path) || /\.(md|markdown|txt|json|yaml|yml|toml|py|js|ts|tsx|jsx|html|htm|css|scss|sh|ps1|csv|xml|svg|ini|conf|log)$/i.test(path);
}
function isImageFile(path) {
  return /\.(png|jpe?g|gif|webp|svg|bmp|ico)$/i.test(path);
}

function updateToolbar() {
  const hasFile = Boolean(state.file);
  const info = hasFile ? state.files.find(f => f.path === state.file) : null;
  const size = info && typeof info.size === 'number' ? info.size : 0;
  const inSnap = Boolean(state.version);
  const maxText = hasFile && isHtmlFile(state.file) ? WEB_HTML_MAX : WEB_TEXT_MAX;
  const supportsToggle = hasFile && !state.editing && (isHtmlFile(state.file) || isMarkdownFile(state.file)) && size <= maxText;
  const editable = hasFile && !inSnap && isTextFile(state.file) && size <= WEB_TEXT_MAX;
  $('view-mode-toggle').classList.toggle('hidden', !supportsToggle);
  $('mode-preview-btn').classList.toggle('active', state.viewMode === 'preview');
  $('mode-source-btn').classList.toggle('active', state.viewMode === 'source');
  $('back-overview-btn').classList.toggle('hidden', !hasFile || state.editing);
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

function renderLoadedTextContent() {
  const path = state.file;
  const viewer = $('viewer');
  const text = state.rawText;
  if (isHtmlFile(path) && state.viewMode === 'preview') {
    viewer.innerHTML = `<div class="card" style="padding:0;overflow:hidden;max-width:1280px"><iframe id="h5-preview-frame" class="h5-frame" sandbox="allow-scripts allow-forms allow-popups"></iframe></div>`;
    $('h5-preview-frame').srcdoc = text;
    return;
  }
  if (isMarkdownFile(path) && state.viewMode === 'preview') {
    viewer.innerHTML = `<div class="card md">${renderMarkdown(text, path)}</div>`;
    return;
  }
  viewer.innerHTML = `<div class="card" style="padding:18px"><pre class="code-view" style="margin:0">${esc(text)}</pre></div>`;
}

$('mode-preview-btn').addEventListener('click', () => {
  if (state.viewMode === 'preview') return;
  state.viewMode = 'preview';
  updateToolbar();
  if (state.loadedFile === state.file) renderLoadedTextContent();
});
$('mode-source-btn').addEventListener('click', () => {
  if (state.viewMode === 'source') return;
  state.viewMode = 'source';
  updateToolbar();
  if (state.loadedFile === state.file) renderLoadedTextContent();
});

function renderLocalBrowseCard(path, info, reasonText, dlUrl) {
  const sizeStr = fmtSize(info && info.size);
  return `<div class="card" style="text-align:center;padding:38px 28px">
    <div class="empty-ico" style="margin:0 auto 14px;width:54px;height:54px">${fileIcon(path)}</div>
    <h3 style="margin:0 0 8px;word-break:break-all">${esc(path)}</h3>
    <div style="display:flex;justify-content:center;gap:8px;flex-wrap:wrap;margin-bottom:14px">
      <span class="badge">${esc(sizeStr)}</span>
      <span class="badge" style="font-family:var(--mono)">SHA-256: ${esc((info && info.sha256 || '').slice(0, 12))}…</span>
    </div>
    <p style="color:var(--muted);max-width:520px;margin:0 auto 20px">${esc(reasonText)}</p>
    <div style="display:flex;justify-content:center;gap:10px;flex-wrap:wrap">
      <a href="${dlUrl}" style="text-decoration:none"><button type="button" class="primary">下载到本地查看</button></a>
      <button type="button" id="copy-relpath-btn">复制相对路径</button>
    </div>
  </div>`;
}

async function openFile(path, {updateHash = true} = {}) {
  state.file = path;
  state.loadedFile = null;
  state.rawText = '';
  state.editing = false;
  state.viewMode = 'preview';
  renderTree();
  $('cur-filepath').innerHTML = `${fileIcon(path)} <span>${esc(path)}</span>`;
  updateToolbar();
  if (updateHash) syncRoute();
  const q = new URLSearchParams({path});
  if (state.version) q.set('version', state.version);
  const rawUrl = `/api/projects/${encodeURIComponent(state.project)}/raw?${q.toString()}`;
  const dlQ = new URLSearchParams(q);
  dlQ.set('download', '1');
  const dlUrl = `/api/projects/${encodeURIComponent(state.project)}/raw?${dlQ.toString()}`;
  const viewer = $('viewer');
  const info = state.files.find(f => f.path === path);
  const size = info && typeof info.size === 'number' ? info.size : 0;

  const wireCopyBtn = () => {
    const b = $('copy-relpath-btn');
    if (b) b.onclick = async () => { await navigator.clipboard.writeText(path); toast('已复制相对路径'); };
  };

  if (isImageFile(path)) {
    if (size > WEB_IMG_MAX) {
      viewer.innerHTML = renderLocalBrowseCard(
        path, info,
        `图片文件较大（${fmtSize(size)}，超过网页预览上限 ${fmtSize(WEB_IMG_MAX)}），已同步至两端设备。请直接在本机同步目录中打开浏览，或点击下方下载。`,
        dlUrl,
      );
      wireCopyBtn();
      return;
    }
    viewer.innerHTML = `<div class="card img-preview"><img src="${rawUrl}" alt="${esc(path)}"></div>`;
    return;
  }
  if (/\.pdf$/i.test(path)) {
    if (size > WEB_PDF_MAX) {
      viewer.innerHTML = renderLocalBrowseCard(
        path, info,
        `PDF 文件较大（${fmtSize(size)}，超过网页预览上限 ${fmtSize(WEB_PDF_MAX)}），已同步至两端设备。请直接在本机同步目录中打开浏览，或点击下方下载。`,
        dlUrl,
      );
      wireCopyBtn();
      return;
    }
    viewer.innerHTML = `<div class="card" style="padding:0;overflow:hidden"><iframe src="${rawUrl}" style="width:100%;height:74vh;border:none"></iframe></div>`;
    return;
  }
  if (!isTextFile(path)) {
    viewer.innerHTML = renderLocalBrowseCard(
      path, info,
      '该文件为非网页文本/二进制格式（如表格、数据缓存、压缩包等），已安全同步至两端设备。请直接在本机同步目录中用本地软件打开浏览，或点击下方下载。',
      dlUrl,
    );
    wireCopyBtn();
    return;
  }
  const textLimit = isHtmlFile(path) ? WEB_HTML_MAX : WEB_TEXT_MAX;
  if (size > textLimit) {
    viewer.innerHTML = renderLocalBrowseCard(
      path, info,
      `该文件较大（${fmtSize(size)}，超过网页在线预览上限 ${fmtSize(textLimit)}），为保持浏览器流畅，网页端不加载全文。文件已正常同步至两端设备，请直接在本机同步目录中浏览，或点击下方下载。`,
      dlUrl,
    );
    wireCopyBtn();
    return;
  }
  viewer.innerHTML = `<div class="card" style="padding:28px;text-align:center;color:var(--muted)">正在加载 ${esc(path)} ...</div>`;
  const resp = await fetch(rawUrl, {credentials: 'same-origin'});
  const text = await resp.text();
  if (state.file !== path) return;
  state.rawText = text;
  state.loadedFile = path;
  if (isEnvFile(path)) {
    viewer.innerHTML = `<div class="card" style="text-align:center;padding:38px 28px">
      <div class="empty-ico" style="margin:0 auto 14px;width:54px;height:54px">${ICONS.key}</div>
      <h3 style="margin:0 0 8px;word-break:break-all">${esc(path)}</h3>
      <p style="color:var(--muted);max-width:480px;margin:0 auto 20px">该文件属于敏感环境变量（<code>.env</code>），已安全同步至私有 NAS。为防旁人窥屏，网页端默认遮罩内容。</p>
      <div style="display:flex;gap:10px;justify-content:center">
        <button class="primary" id="reveal-env-btn">显示原文</button>
        <a href="${dlUrl}" style="text-decoration:none"><button type="button">下载到本地</button></a>
      </div>
    </div>`;
    const btn = $('reveal-env-btn');
    if (btn) btn.onclick = () => renderLoadedTextContent();
    return;
  }
  renderLoadedTextContent();
}

$('edit-btn').addEventListener('click', () => {
  state.editing = true;
  updateToolbar();
  $('viewer').innerHTML = `<div class="card" style="padding:18px"><textarea id="editor-box" class="editor-area"></textarea></div>`;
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

$('new-proj-btn').addEventListener('click', () => openProjectModal('create'));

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
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="action-pill">${esc(fmtAction(item.action))}</span>
            <strong style="font-family:var(--mono);font-size:12.5px;color:var(--text-2)">${esc(item.version)}</strong>
          </div>
          <div class="meta">
            <span>${ICONS.clock} ${fmtTime(item.saved_at)}</span>
            <span>${ICONS.laptop} <a href="#" data-dev="${esc(item.device_id)}" class="rename-dev" style="color:var(--primary);text-decoration:none">${esc(item.device_label)}</a></span>
            <span>${ICONS.doc} ${item.file_count} 文件</span>
          </div>
        </div>
        <div style="display:flex;gap:6px">
          <button class="sm" data-view="${esc(item.version)}">预览快照</button>
          <button class="sm primary" data-restore="${esc(item.version)}">恢复此版</button>
        </div>
      </div>
      <div class="chips">${renderSummaryChips(item.summary)}</div>`;
    card.querySelector('[data-view]').onclick = async () => {
      await activateTab('files', {updateHash: false});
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
$('hist-proj-select').addEventListener('change', () => { syncRoute(); loadHistory(); });

async function loadLogs() {
  const data = await api('/api/events?limit=100');
  const list = $('logs-list');
  list.innerHTML = '';
  if (!data.events.length) { list.innerHTML = '<div class="empty">暂无同步日志</div>'; return; }
  for (const ev of data.events) {
    const card = document.createElement('div');
    card.className = 'row-card';
    const projObj = findProject(ev.project);
    const projDisplay = projObj ? projectLabel(projObj) : ev.project;
    card.innerHTML = `
      <div class="meta" style="margin-top:0">
        <strong style="color:var(--text);font-size:13.5px">${esc(projDisplay)}</strong>
        <span class="action-pill">${esc(fmtAction(ev.action))}</span>
        <span>${ICONS.clock} ${fmtTime(ev.created_at)}</span>
        <span>${ICONS.laptop} ${esc(ev.device_label)}</span>
        <span style="font-family:var(--mono);font-size:11.5px">${esc(ev.version)}</span>
      </div>
      <div class="chips">${renderSummaryChips(ev.summary)}</div>`;
    list.appendChild(card);
  }
}
$('refresh-logs-btn').addEventListener('click', loadLogs);

// In-memory only (never persisted): maps token_id -> {token, label}, plus '__manual__'
const mcpTokenSecrets = new Map();
let mcpTokenList = [];
let mcpSelectedTokenKey = '';

async function loadTokens() {
  const [data] = await Promise.all([api('/api/tokens'), loadMcpConfig()]);
  mcpTokenList = data.tokens || [];
  // Prune revoked tokens from in-memory cache
  const aliveIds = new Set(mcpTokenList.map(t => t.token_id));
  for (const k of Array.from(mcpTokenSecrets.keys())) {
    if (k !== '__manual__' && !aliveIds.has(k)) mcpTokenSecrets.delete(k);
  }
  renderMcpTokenSelector();
  const list = $('tokens-list');
  list.innerHTML = '';
  if (!mcpTokenList.length) {
    list.innerHTML = '<div style="color:var(--muted);font-size:13px;padding:6px 0">暂无独立设备令牌（客户端账密登录时会自动签发，也可在上方手动生成）。</div>';
    return;
  }
  for (const t of mcpTokenList) {
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;justify-content:space-between;align-items:center;padding:12px 0;border-top:1px solid var(--border);gap:10px;flex-wrap:wrap';
    row.innerHTML = `
      <div>
        <div style="display:flex;align-items:center;gap:8px"><strong>${esc(t.label)}</strong> <span class="badge" style="font-family:var(--mono)">${esc(t.token_id)}</span></div>
        <div class="meta"><span>创建：${fmtTime(t.created_at)}</span><span>最近使用：${fmtTime(t.last_used_at)}</span></div>
      </div>
      <div style="display:flex;gap:6px">
        <button class="sm" data-rot="${esc(t.token_id)}">更换令牌</button>
        <button class="sm danger" data-rev="${esc(t.token_id)}">吊销</button>
      </div>`;
    row.querySelector('[data-rot]').onclick = async () => {
      if (!confirm(`更换「${t.label}」的令牌？旧令牌将立即失效。`)) return;
      const res = await api(`/api/tokens/${encodeURIComponent(t.token_id)}/rotate`, {method: 'POST'});
      mcpTokenSecrets.delete(t.token_id);
      mcpTokenSecrets.set(res.token_id, {token: res.token, label: res.label});
      if (mcpSelectedTokenKey === t.token_id) mcpSelectedTokenKey = res.token_id;
      showIssuedToken(res.token);
      toast('已更换新令牌，旧令牌已失效');
      await loadTokens();
    };
    row.querySelector('[data-rev]').onclick = async () => {
      if (!confirm(`确定吊销「${t.label}」的令牌？该设备将无法继续同步。`)) return;
      await api(`/api/tokens/${encodeURIComponent(t.token_id)}`, {method: 'DELETE'});
      mcpTokenSecrets.delete(t.token_id);
      if (mcpSelectedTokenKey === t.token_id) mcpSelectedTokenKey = '';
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

function renderMcpStatusPill(cfg) {
  const pill = $('mcp-status-pill');
  if (!cfg.enabled) {
    pill.textContent = '已停用';
    pill.style.background = 'var(--danger-soft)';
    pill.style.color = 'var(--danger)';
    return;
  }
  const hasCustom = Object.keys(cfg.project_rules || {}).length > 0;
  const label = cfg.default_access === 'write' ? '已启用 · 默认可读写' : '已启用 · 默认仅只读';
  pill.textContent = hasCustom ? `${label}（含自定义规则）` : label;
  pill.style.background = 'var(--primary-soft)';
  pill.style.color = 'var(--primary)';
}

function activeMcpSecret() {
  if (!mcpSelectedTokenKey) return null;
  const entry = mcpTokenSecrets.get(mcpSelectedTokenKey);
  if (!entry || !entry.token) return null;
  return entry;
}

function buildMcpJsonText(tokenDisplay) {
  const url = `${location.origin}/mcp`;
  return JSON.stringify({
    mcpServers: {
      sameproject: {
        url,
        headers: {
          Authorization: `Bearer ${tokenDisplay}`,
        },
      },
    },
  }, null, 2);
}

function buildMcpPromptText(tokenDisplay) {
  const url = `${location.origin}/mcp`;
  const cfg = buildMcpJsonText(tokenDisplay);
  return `请通过标准 MCP（Streamable HTTP）协议接入我的私有 SameProject 项目空间，以便读取、搜索项目文档或按授权协同修改：
- MCP 端点地址：${url}
- 鉴权请求头：Authorization: Bearer ${tokenDisplay}
- 如需标准 JSON 配置，请参考：
${cfg}

接入成功后，请先调用 list_projects 查看当前已开放的项目和各自读写权限，再调用 read_handoff 了解当前项目进展后开始工作。`;
}

function renderMcpConnectionSnippet() {
  const url = `${location.origin}/mcp`;
  $('mcp-endpoint-url').textContent = url;
  const active = activeMcpSecret();
  const maskedToken = active ? '************************' : '<请先在步骤 01 选择或新建令牌>';
  $('mcp-harness-prompt').textContent = buildMcpPromptText(maskedToken);
  $('mcp-config-snippet').textContent = buildMcpJsonText(maskedToken);

  const pill = $('mcp-token-ready-pill');
  if (active) {
    pill.textContent = `已确认「${active.label}」· 预览已 * 遮罩，复制含明文`;
    pill.style.background = 'var(--primary-soft)';
    pill.style.color = 'var(--primary)';
  } else {
    pill.textContent = '未确认明文令牌（复制前请先选择或新建）';
    pill.style.background = '';
    pill.style.color = 'var(--muted)';
  }

  const helper = $('mcp-token-helper');
  const tip = $('mcp-token-helper-tip');
  const rotBtn = $('mcp-rotate-selected-btn');
  if (!mcpSelectedTokenKey || active) {
    helper.classList.add('hidden');
  } else if (mcpSelectedTokenKey === '__manual__') {
    helper.classList.remove('hidden');
    rotBtn.classList.add('hidden');
    tip.textContent = '粘贴你之前保存的设备令牌明文并点「确认使用」，预览区仍保持 * 遮罩，复制时自动写入明文：';
  } else {
    const found = mcpTokenList.find(t => t.token_id === mcpSelectedTokenKey);
    helper.classList.remove('hidden');
    rotBtn.classList.remove('hidden');
    tip.textContent = `服务端仅存「${found ? found.label : mcpSelectedTokenKey}」的加密哈希，无法反查旧明文。你可以粘贴原明文，或一键轮换为新明文：`;
  }
}

function renderMcpTokenSelector() {
  const sel = $('mcp-token-select');
  sel.innerHTML = '';
  const defOpt = document.createElement('option');
  defOpt.value = '';
  defOpt.textContent = '-- 请选择已有令牌（或在下方直接新建专用令牌）--';
  sel.appendChild(defOpt);
  for (const t of mcpTokenList) {
    const opt = document.createElement('option');
    opt.value = t.token_id;
    const ready = mcpTokenSecrets.has(t.token_id) ? '（明文已就绪 ✓）' : '（需填入或轮换明文）';
    opt.textContent = `${t.label} [${t.token_id}] ${ready}`;
    sel.appendChild(opt);
  }
  const manOpt = document.createElement('option');
  manOpt.value = '__manual__';
  manOpt.textContent = mcpTokenSecrets.has('__manual__') ? '已手动输入的令牌（明文已就绪 ✓）' : '手动粘贴已有令牌明文...';
  sel.appendChild(manOpt);

  if (mcpSelectedTokenKey && Array.from(sel.options).some(o => o.value === mcpSelectedTokenKey)) {
    sel.value = mcpSelectedTokenKey;
  } else {
    mcpSelectedTokenKey = '';
    sel.value = '';
  }
  renderMcpConnectionSnippet();
}

async function copyMcpWithPlaintext(builder, btn, kindLabel) {
  const active = activeMcpSecret();
  if (!active) {
    toast('请先在步骤 01 新建专用令牌，或选择已有令牌并确认明文后再复制');
    ($('mcp-token-helper').classList.contains('hidden') ? $('mcp-new-token-label') : $('mcp-manual-token')).focus();
    return;
  }
  await navigator.clipboard.writeText(builder(active.token));
  if (btn) {
    const old = btn.textContent;
    btn.textContent = '已复制（含明文）✓';
    setTimeout(() => { btn.textContent = old; }, 1800);
  }
  toast(`已复制${kindLabel}（已填入「${active.label}」明文令牌）`);
}

$('mcp-token-select').addEventListener('change', () => {
  mcpSelectedTokenKey = $('mcp-token-select').value;
  $('mcp-manual-token').value = '';
  renderMcpConnectionSnippet();
});

$('mcp-apply-manual-btn').addEventListener('click', () => {
  const val = $('mcp-manual-token').value.trim();
  if (val.length < 16) {
    toast('请粘贴完整的令牌明文');
    $('mcp-manual-token').focus();
    return;
  }
  const key = mcpSelectedTokenKey || '__manual__';
  const found = mcpTokenList.find(t => t.token_id === key);
  const label = found ? found.label : '手动令牌';
  mcpSelectedTokenKey = key;
  mcpTokenSecrets.set(key, {token: val, label});
  $('mcp-manual-token').value = '';
  renderMcpTokenSelector();
  toast(`已载入「${label}」明文（预览已 * 遮罩，可直接复制）`);
});

$('mcp-rotate-selected-btn').addEventListener('click', async () => {
  const tid = mcpSelectedTokenKey;
  const found = mcpTokenList.find(t => t.token_id === tid);
  if (!found) return;
  if (!confirm(`确认轮换「${found.label}」的令牌并载入新明文？旧令牌将立即失效。`)) return;
  try {
    const res = await api(`/api/tokens/${encodeURIComponent(tid)}/rotate`, {method: 'POST'});
    mcpTokenSecrets.delete(tid);
    mcpTokenSecrets.set(res.token_id, {token: res.token, label: res.label});
    mcpSelectedTokenKey = res.token_id;
    toast(`已为「${res.label}」生成新令牌并就绪，预览已 * 遮罩`);
    await loadTokens();
  } catch (err) {
    toast('轮换失败：' + err.message);
  }
});

$('mcp-create-token-btn').addEventListener('click', async () => {
  const label = $('mcp-new-token-label').value.trim() || 'MCP 远程接入';
  try {
    const res = await api('/api/tokens', {method: 'POST', json: {label}});
    $('mcp-new-token-label').value = '';
    mcpTokenSecrets.set(res.token_id, {token: res.token, label: res.label});
    mcpSelectedTokenKey = res.token_id;
    toast(`已新建「${res.label}」并载入，预览已 * 遮罩，可直接复制`);
    await loadTokens();
  } catch (err) {
    toast('新建令牌失败：' + err.message);
  }
});

async function loadMcpConfig() {
  renderMcpConnectionSnippet();
  const cfg = await api('/api/mcp/config');
  $('mcp-enabled').checked = !!cfg.enabled;
  $('mcp-default-access').value = cfg.default_access === 'read' ? 'read' : 'write';
  renderMcpStatusPill(cfg);
  const rules = cfg.project_rules || {};
  const box = $('mcp-project-rules');
  box.innerHTML = '';
  if (!state.projects.length) {
    box.innerHTML = '<div style="font-size:12.5px;color:var(--muted)">暂无已同步项目，创建或同步项目后可在此按项目细粒度配置权限。</div>';
    return;
  }
  for (const p of state.projects) {
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;justify-content:space-between;align-items:center;gap:10px;padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);flex-wrap:wrap';
    const cur = rules[p.project_id] || 'inherit';
    const grp = p.group_name ? `<span class="group-chip" style="margin-right:4px">${esc(p.group_name)}</span>` : '';
    const title = p.display_name ? `${esc(p.display_name)} <span style="color:var(--muted);font-family:var(--mono);font-size:11.5px">(${esc(p.project_id)})</span>` : `<span style="font-family:var(--mono)">${esc(p.project_id)}</span>`;
    row.innerHTML = `
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:13px">${grp}${title}</div>
      <select class="mcp-rule-sel" data-project="${esc(p.project_id)}" style="width:auto;min-width:165px;padding:5px 9px;font-size:12.5px">
        <option value="inherit">跟随全局默认</option>
        <option value="write">可读写</option>
        <option value="read">仅只读</option>
        <option value="deny">禁止访问（隐藏）</option>
      </select>`;
    row.querySelector('select').value = cur;
    box.appendChild(row);
  }
}

$('save-mcp-btn').addEventListener('click', async () => {
  const msg = $('mcp-save-msg');
  msg.textContent = '';
  const project_rules = {};
  document.querySelectorAll('.mcp-rule-sel').forEach(sel => {
    if (sel.value && sel.value !== 'inherit') project_rules[sel.dataset.project] = sel.value;
  });
  try {
    const saved = await api('/api/mcp/config', {
      method: 'PUT',
      json: {
        enabled: $('mcp-enabled').checked,
        default_access: $('mcp-default-access').value,
        project_rules,
      },
    });
    renderMcpStatusPill(saved);
    msg.style.color = 'var(--success)';
    msg.textContent = `已保存（${fmtTime(saved.updated_at)}）`;
    toast('MCP 权限已保存并立即生效');
  } catch (err) {
    msg.style.color = 'var(--danger)';
    msg.textContent = err.message;
  }
});
$('copy-mcp-prompt-btn').addEventListener('click', () => copyMcpWithPlaintext(buildMcpPromptText, $('copy-mcp-prompt-btn'), '接入文案'));
$('copy-mcp-url-btn').addEventListener('click', async () => {
  await navigator.clipboard.writeText($('mcp-endpoint-url').textContent);
  toast('已复制 MCP 端点地址');
});
$('copy-mcp-cfg-btn').addEventListener('click', () => copyMcpWithPlaintext(buildMcpJsonText, $('copy-mcp-cfg-btn'), 'JSON 配置'));
$('create-token-btn').addEventListener('click', async () => {
  const label = $('new-token-label').value.trim() || '未命名设备';
  const res = await api('/api/tokens', {method: 'POST', json: {label}});
  $('new-token-label').value = '';
  mcpTokenSecrets.set(res.token_id, {token: res.token, label: res.label});
  if (!mcpSelectedTokenKey) mcpSelectedTokenKey = res.token_id;
  showIssuedToken(res.token);
  toast('新令牌已生成');
  await loadTokens();
});
$('copy-token-btn').addEventListener('click', async () => {
  await navigator.clipboard.writeText($('issued-token-val').textContent);
  toast('已复制到剪贴板');
});
document.querySelectorAll('.copy-prompt-btn').forEach(btn => {
  btn.addEventListener('click', async () => {
    const el = $(btn.dataset.target);
    if (!el) return;
    await navigator.clipboard.writeText(el.textContent);
    const old = btn.textContent;
    btn.textContent = '已复制 ✓';
    setTimeout(() => { btn.textContent = old; }, 1600);
    toast('已复制，直接粘贴发给你的 AI 工具即可');
  });
});

init().catch(err => toast(err.message));
</script>
</body>
</html>
"""
