/* CMR Frontier Insights 静态前端：零依赖，直接读取 data/bundle.js */
(function () {
  "use strict";
  const D = window.CMR_DATA || { generatedAt: "", date: "", counts: {}, items: [], hot: {}, cumulative: {}, daily: "", sources: [] };
  const ITEMS = D.items || [];
  const SELECTED = ITEMS.filter(i => i.selected).sort((a, b) => b.score - a.score);
  const HOT = D.hot || { realtime: [], weekly: [], monthly: [] };
  const CUM = D.cumulative || {};
  const CUM_LABELS = {
    element: "元素", material: "材料体系", mechanism: "机理", institution: "机构",
    policy: "政策", company: "企业", price_target: "价格标的"
  };
  const ELEMENT_NAMES = {
    La: "镧", Ce: "铈", Pr: "镨", Nd: "钕", Pm: "钷", Sm: "钐", Eu: "铕", Gd: "钆",
    Tb: "铽", Dy: "镝", Ho: "钬", Er: "铒", Tm: "铥", Yb: "镱", Lu: "镥", Sc: "钪", Y: "钇"
  };
  const GROUPS = [
    ["论文与预印本", i => ["paper", "preprint"].includes(i.category)],
    ["政策与指标", i => i.category === "policy"],
    ["产业与行情", i => i.category === "industry"],
    ["科研 · 社区 · 会议", i => ["news", "social", "conference"].includes(i.category)]
  ];
  const CATEGORY_ZH = {
    paper: "论文", preprint: "预印本", policy: "政策", industry: "产业行情",
    news: "科研资讯", social: "社区社媒", conference: "会议"
  };
  const METHOD_ZH = {
    heuristic: "规则启发式", llm_dual: "LLM 双次独立打分", llm_dual_arbitrated: "LLM 双评 + 分歧仲裁",
    llm_single: "LLM 单次（已标待核查）", llm_fallback_heuristic: "LLM 不可用 · 降级"
  };
  const state = { view: "daily", category: "all", hotBoard: "realtime", cumCategory: "element", element: "", q: "" };

  const $ = s => document.querySelector(s);
  const esc = v => String(v == null ? "" : v).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtDate = s => { try { return new Date(s).toLocaleString("zh-CN", { hour12: false, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }); } catch (_) { return s || ""; } };
  const fmtDay = s => { try { return new Date(s).toLocaleDateString("zh-CN", { year: "numeric", month: "long", day: "numeric" }); } catch (_) { return s || ""; } };

  function chips(i) {
    const c = [`<span class="chip blue">${esc(CATEGORY_ZH[i.category] || i.category)}</span>`,
               `<span class="chip">${esc(i.source)}</span>`,
               `<span class="chip">评分 ${Number(i.score || 0).toFixed(0)}</span>`];
    if (i.needs_verification) c.push('<span class="chip amber">待核查</span>');
    (i.entities && i.entities.elements || []).slice(0, 5).forEach(e => c.push(`<span class="chip teal">${esc(e)}</span>`));
    (i.entities && i.entities.materials || []).slice(0, 2).forEach(m => c.push(`<span class="chip">${esc(m)}</span>`));
    return c.join("");
  }

  function card(i, lead) {
    return `<article class="card ${lead ? "lead" : ""}">
      ${lead ? '<div class="lead-label">今日头条 · TOP STORY</div>' : ""}
      <h3><a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a></h3>
      <div class="meta">${chips(i)}<span>${esc(fmtDate(i.published_at))}</span></div>
      <p class="summary">${esc((i.summary || "").slice(0, 420))}</p>
      ${i.recommendation_reason ? `<p class="reason">推荐理由：${esc(i.recommendation_reason)}</p>` : ""}
      <div class="card-foot">
        <span class="muted">${esc(i.evidence_level || "未分级")} · ${esc(i.lang || "")}</span>
        <span><button class="link-btn" data-detail="${esc(i.id)}">评分与证据详情</button> · <a href="${esc(i.link)}" target="_blank" rel="noopener">打开原文 ↗</a></span>
      </div>
    </article>`;
  }

  function renderHero() {
    const dayText = fmtDay(D.date || D.generatedAt);
    const el = $("#hero-date-main"); if (el) el.textContent = dayText;
    const c = D.counts || { items: ITEMS.length, selected: SELECTED.length, hot: (HOT.realtime || []).length };
    const channels = c.channels != null ? c.channels : (D.sources || []).filter(s => s.enabled).length;
    $("#topbar-stats").textContent = `收录 ${c.items} · 精选 ${c.selected} · 热点 ${c.hot} · 通道 ${channels}`;
    $("#cat-tabs").innerHTML = ['<button class="tab active" data-cat="all">全部</button>'].concat(
      ["论文", "政策", "产业", "社区"].map((label, idx) =>
        `<button class="tab" data-cat="${idx}">${esc(label)}</button>`)).join("");
  }

  function feedCard(i) {
    const els = (i.entities && i.entities.elements || []).slice(0, 4);
    return `<article class="feed-card" id="item-${esc(i.id)}">
      <div class="feed-score"><b>${Number(i.score || 0).toFixed(1)}</b>
        <span class="chip">${esc(CATEGORY_ZH[i.category] || i.category)}</span></div>
      <div class="feed-main">
        <h3><a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a></h3>
        <p class="summary">${esc((i.summary || "").slice(0, 360))}</p>
        ${i.recommendation_reason ? `<p class="reason">推荐理由：${esc(i.recommendation_reason)}</p>` : ""}
      </div>
      <div class="feed-side">
        <div class="chips"><span class="chip">${esc(i.source)}</span>${els.map(e => `<span class="chip teal">${esc(e)}</span>`).join("")}
          ${i.needs_verification ? '<span class="chip amber">待核查</span>' : ""}</div>
        <div class="meta">${esc(fmtDate(i.published_at))} · ${esc(i.evidence_level || "未分级")}</div>
        <div class="actions"><button class="link-btn" data-detail="${esc(i.id)}">评分详情</button>
          <a href="${esc(i.link)}" target="_blank" rel="noopener">打开 ↗</a></div>
      </div>
    </article>`;
  }

  function renderDaily() {
    const box = $("#daily-content");
    let html = "";
    if (state.q || state.element) {
      let res = ITEMS;
      if (state.q) {
        const q = state.q.toLowerCase();
        res = res.filter(i => (i.title + " " + i.summary + " " + i.source + " " + JSON.stringify(i.entities || {})).toLowerCase().includes(q));
      }
      if (state.element) res = res.filter(i => (i.entities && i.entities.elements || []).includes(state.element));
      res = res.sort((a, b) => (b.score || 0) - (a.score || 0));
      html += `<div class="section-head"><div><h2>检索结果 · ${res.length} 条</h2>
        <p class="muted">${state.q ? "关键词：" + esc(state.q) : ""} ${state.element ? "元素：" + esc(state.element) : ""}
        <button class="link-btn" id="clear-filter">清除筛选</button></p></div></div>`;
      html += res.slice(0, 40).map(feedCard).join("") || '<div class="card muted">没有匹配条目</div>';
      box.innerHTML = html;
      const clr = $("#clear-filter");
      if (clr) clr.onclick = () => { state.q = ""; state.element = ""; $("#search").value = ""; renderDaily(); };
      return;
    }
    // 精选速览 Top5
    if (SELECTED.length) {
      html += `<div class="digest-card"><div class="digest-head"><h2>精选</h2><span class="muted">TOP 5 · 点击定位原文卡片</span></div>
        <div class="digest-list">${SELECTED.slice(0, 5).map((i, idx) => `
          <div class="digest-row" data-goto="${esc(i.id)}">
            <span class="digest-num">${String(idx + 1).padStart(2, "0")}</span>
            <span class="digest-title">${esc(i.title)}</span>
            <span class="digest-score">${Number(i.score || 0).toFixed(1)}</span>
            <span class="digest-arrow">›</span>
          </div>`).join("")}</div></div>`;
    }
    // 今日头条横幅
    if (SELECTED.length) {
      const lead = SELECTED[0];
      const glyph = (lead.entities && lead.entities.elements || [])[0] || "CMR";
      html += `<div class="lead-banner">
        <div class="lead-visual"><span class="vis-tag">TOP STORY · 今日头条</span>
          <span class="vis-glyph">${esc(glyph)}</span>
          <span class="vis-foot">${esc(CATEGORY_ZH[lead.category] || lead.category)} · ${esc(lead.source)}</span></div>
        <div class="lead-body"><div class="lead-label">头条精选</div>
          <h3><a href="${esc(lead.link)}" target="_blank" rel="noopener">${esc(lead.title)}</a></h3>
          <p class="summary">${esc((lead.summary || "").slice(0, 240))}</p>
          <div class="meta"><span class="chip blue">评分 ${Number(lead.score || 0).toFixed(1)}</span>
            <span class="chip">${esc(lead.source)}</span><span>${esc(fmtDate(lead.published_at))}</span>
            <button class="link-btn" data-detail="${esc(lead.id)}">评分详情</button>
            <a href="${esc(lead.link)}" target="_blank" rel="noopener">打开原文 ↗</a></div>
        </div></div>`;
    }
    // 按日期分组的信息流
    let list = SELECTED;
    if (state.category !== "all" && GROUPS[Number(state.category)]) {
      const pred = GROUPS[Number(state.category)][1];
      list = list.filter(pred);
    }
    html += `<div class="feed-day">${esc(fmtDay(D.date || D.generatedAt))}<small>精选 ${list.length} 条 · 五维评分排序</small></div>`;
    html += list.map(feedCard).join("") || '<div class="card muted">当前暂无精选条目</div>';
    const rest = ITEMS.filter(i => !i.selected && i.relevance >= 40);
    if (rest.length) {
      html += `<div class="group-title">其余动态一览 · ${rest.length}</div><div class="card"><ul class="rest-list">` +
        rest.slice(0, 40).map(i => `<li><a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a> · <span class="muted">${esc(i.source)}</span></li>`).join("") + "</ul></div>";
    }
    html += `<details class="report-box"><summary>展开完整日报 Markdown（${esc(D.date || "")}）</summary><div class="markdown">${esc(D.daily || "")}</div></details>`;
    box.innerHTML = html;
    box.onclick = e => {
      const row = e.target.closest("[data-goto]");
      if (!row) return;
      const target = document.getElementById("item-" + row.dataset.goto);
      if (!target) return;
      target.scrollIntoView({ behavior: "smooth", block: "center" });
      target.classList.add("flash");
      setTimeout(() => target.classList.remove("flash"), 1600);
    };
  }

  const langChip = l => l ? `<span class="chip teal">${l === "zh" ? "中文" : "English"}</span>` : "";

  function showSourceModal(label, title, sub, list) {
    const itemsHtml = (list || []).map((it, idx) => `
      <li class="source-item">
        <div class="source-item-top">
          <span class="src-idx">${String(idx + 1).padStart(2, "0")}</span>
          <a href="${esc(it.link)}" target="_blank" rel="noopener">${esc(it.title)}</a>
        </div>
        <div class="meta">
          <span class="chip">${esc(it.source)}</span>
          <span class="chip blue">评分 ${Number(it.score || 0).toFixed(0)}</span>
          ${langChip(it.lang)}
          <span>${esc(fmtDate(it.published_at))}</span>
          <a class="link-btn" href="${esc(it.link)}" target="_blank" rel="noopener" style="margin-left:auto">打开原文 ↗</a>
        </div>
      </li>`).join("") || '<li class="muted">暂无来源明细</li>';
    $("#modal-body").innerHTML = `
      <div class="lead-label">来源合集 · ${esc(label)}</div>
      <h2 style="margin:6px 0 4px;font-size:21px">${esc(title)}
        <span class="muted" style="font-size:13px;font-weight:400">${(list || []).length} 条</span></h2>
      <p class="muted">${esc(sub)}</p>
      <ol class="source-collection">${itemsHtml}</ol>`;
    $("#modal").hidden = false;
  }
  function showEventCollection(board, idx) {
    const e = (HOT[board] || [])[idx];
    if (!e) return;
    const boardLabel = { realtime: "实时 48h", weekly: "周榜", monthly: "月榜" }[board] || board;
    showSourceModal(boardLabel, e.title,
      `${e.source_count || (e.items || []).length} 个独立信源 · 热度 ${Number(e.heat).toFixed(1)} · 点击标题直达原文`,
      e.items);
  }

  function renderHot() {
    const rows = HOT[state.hotBoard] || [];
    const max = Math.max(1, ...rows.map(r => r.heat));
    const box = $("#hot-list");
    box.innerHTML = rows.map((e, idx) => `
      <div class="bar-row hot-bar" data-hot-idx="${idx}" role="button" tabindex="0"
           title="点击查看该热点事件的全部来源链接">
        <div class="bar-name"><span class="bar-rank">${String(idx + 1).padStart(2, "0")}</span>${esc(e.title)}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${(e.heat / max * 100).toFixed(1)}%"></div></div>
        <div class="bar-val">${Number(e.heat).toFixed(1)} · ${e.source_count} 源 <span class="bar-more">查看 ↗</span></div>
      </div>`).join("") || '<div class="card muted">暂无热点事件（需 ≥2 个独立信源）</div>';
    box.onclick = e => {
      const row = e.target.closest("[data-hot-idx]");
      if (row) showEventCollection(state.hotBoard, Number(row.dataset.hotIdx));
    };
    box.onkeydown = e => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const row = e.target.closest("[data-hot-idx]");
      if (row) { e.preventDefault(); showEventCollection(state.hotBoard, Number(row.dataset.hotIdx)); }
    };
  }

  function showCollection(cat, name) {
    const row = (CUM[cat] || []).find(r => r.name === name);
    if (!row) return;
    showSourceModal(CUM_LABELS[cat] || cat, name,
      `近 7 天与「${name}」相关的全部收录条目，点击标题直达原文 · 热度 ${Number(row.heat).toFixed(1)}`,
      row.items);
  }

  function renderCum() {
    const rows = CUM[state.cumCategory] || [];
    const max = Math.max(1, ...rows.map(r => r.heat));
    const box = $("#cum-list");
    box.innerHTML = rows.map((r, idx) => `
      <div class="bar-row" data-cum-name="${esc(r.name)}" role="button" tabindex="0"
           title="点击查看 ${esc(r.name)} 的来源链接合集">
        <div class="bar-name">${String(idx + 1).padStart(2, "0")} · ${esc(r.name)}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${(r.heat / max * 100).toFixed(1)}%"></div></div>
        <div class="bar-val">${Number(r.heat).toFixed(1)} · ${r.reports} 条 <span class="bar-more">查看 ↗</span></div>
      </div>`).join("") || '<div class="card muted">暂无累积数据</div>';
    box.onclick = e => {
      const row = e.target.closest("[data-cum-name]");
      if (row) showCollection(state.cumCategory, row.dataset.cumName);
    };
    box.onkeydown = e => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const row = e.target.closest("[data-cum-name]");
      if (row) { e.preventDefault(); showCollection(state.cumCategory, row.dataset.cumName); }
    };
  }

  function renderElements() {
    const ranks = CUM.element || [];
    const byName = Object.fromEntries(ranks.map(r => [r.name, r]));
    const max = Math.max(1, ...ranks.map(r => r.heat));
    $("#element-grid").innerHTML = Object.keys(ELEMENT_NAMES).map(sym => {
      const r = byName[sym] || { heat: 0, reports: 0 };
      return `<div class="el-card ${state.element === sym ? "active" : ""}" data-el="${sym}" title="点击查看 ${sym} 相关条目">
        <div class="el-sym">${sym}</div><div class="el-name">${ELEMENT_NAMES[sym]}</div>
        <div class="el-bar"><i style="width:${(r.heat / max * 100).toFixed(1)}%"></i></div>
        <div class="el-stat">热度 ${Number(r.heat).toFixed(1)} · ${r.reports} 条</div>
      </div>`;
    }).join("");
    $("#element-items").innerHTML = state.element
      ? `<div class="group-title">${esc(state.element)} · ${ELEMENT_NAMES[state.element]} 相关条目</div>` +
        ITEMS.filter(i => (i.entities && i.entities.elements || []).includes(state.element)).slice(0, 20).map(i => card(i, false)).join("")
      : "";
  }

  function renderSources() {
    const rows = window.CMR_REGISTRY || [];
    const table = $("#source-table");
    if (!table) return;
    table.innerHTML = `<thead><tr><th>ID</th><th>名称</th><th>区域</th><th>类型</th><th>权重</th><th>状态</th><th>合规口径</th></tr></thead><tbody>` +
      rows.map(s => `<tr><td><code>${esc(s.id)}</code></td><td>${esc(s.name)}</td>
        <td>${s.region === "domestic" ? "国内" : "海外"}</td><td>${esc(s.kind)}</td>
        <td>${Number(s.weight || 1).toFixed(1)}</td>
        <td>${s.enabled ? '<span class="chip teal">启用</span>' : '<span class="chip">待授权/停用</span>'}</td>
        <td>${esc(s.compliance || "公开来源")}</td></tr>`).join("") + "</tbody>";
  }

  /* ---- 仅站主可见：信源注册表（默认隐藏入口与 DOM，口令解锁后按需加载） ---- */
  const OWNER_HASH = "e0ae4eda";
  function ownerHash(s) {
    let h = 0x811c9dc5;
    const t = "cmr-owner::" + s;
    for (let i = 0; i < t.length; i++) {
      h ^= t.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return h.toString(16).padStart(8, "0");
  }
  let ownerUnlocked = false;
  let registryLoading = false;

  function injectOwnerUI() {
    if ($("#view-sources")) { renderSources(); return; }
    const nav = $("#nav");
    const apiBtn = nav.querySelector('[data-view="api"]');
    const btn = document.createElement("button");
    btn.className = "nav-btn";
    btn.dataset.view = "sources";
    btn.title = "信源注册表（仅本人）";
    btn.innerHTML = '<span class="nav-ico">☷</span><span class="nav-txt">信源</span><span class="owner-tag">仅本人</span>';
    if (apiBtn && apiBtn.parentNode) apiBtn.parentNode.insertBefore(btn, apiBtn);
    else nav.appendChild(btn);

    const sec = document.createElement("section");
    sec.id = "view-sources";
    sec.className = "view";
    sec.innerHTML = `<div class="section-head"><div>
        <h2>信源注册表</h2>
        <p class="muted">来自 <code>config/sources.yaml</code> · 授权桥凭据不入库 ·
        <button class="link-btn" id="owner-lock">隐藏并锁定</button></p>
      </div></div><div class="table-wrap"><table id="source-table"></table></div>`;
    const apiView = $("#view-api");
    if (apiView && apiView.parentNode) apiView.parentNode.insertBefore(sec, apiView);
    else $(".container").appendChild(sec);

    $("#owner-lock").onclick = lockOwner;
    if (!registryLoading && !window.CMR_REGISTRY) {
      registryLoading = true;
      const s = document.createElement("script");
      s.src = "data/registry.js";
      s.onload = () => { registryLoading = false; renderSources(); };
      s.onerror = () => { registryLoading = false; };
      document.head.appendChild(s);
    } else {
      renderSources();
    }
  }

  function unlockOwner() {
    ownerUnlocked = true;
    try { sessionStorage.setItem("cmr-owner", "1"); } catch (_) {}
    $("#owner-modal").hidden = true;
    $("#owner-pass").value = "";
    $("#owner-error").textContent = "";
    injectOwnerUI();
    switchView("sources");
  }

  function lockOwner() {
    ownerUnlocked = false;
    try { sessionStorage.removeItem("cmr-owner"); } catch (_) {}
    const btn = $('#nav [data-view="sources"]');
    if (btn) btn.remove();
    const sec = $("#view-sources");
    if (sec) sec.remove();
    switchView("daily");
  }

  function openOwnerModal() {
    $("#owner-modal").hidden = false;
    $("#owner-error").textContent = "";
    setTimeout(() => $("#owner-pass").focus(), 30);
  }

  function renderApi() {
    $("#api-grid").innerHTML = [
      ["REST API v1", "同一份数据通过只读 JSON 接口开放，可直接接入 BI 或脚本。",
       "python -m src serve --port 8765\nGET /api/v1/items?mode=selected&window=7d\nGET /api/v1/hot-topics\nGET /api/v1/dailies/latest\nGET /llms.txt"],
      ["MCP Server", "stdio JSON-RPC，暴露 6 个工具与 5 个资源，供 Claude / Cursor / WorkBuddy 直接调用。",
       '{"mcpServers":{"cmr-frontier-insights":{\n  "command":"python","args":["-m","src","mcp"]\n}}}'],
      ["定时成刊", "GitHub Actions 每 2 小时采集，每日北京时间 08:00 出日报并推送 Top5 到飞书。",
       ".github/workflows/ingest.yml\n.github/workflows/daily.yml\npython -m src pipeline --hours 72"],
      ["授权 RSS 桥", "微信公众号与 X 白名单 List 通过自有/授权桥接入，令牌只存 .env。",
       "python -m src bridge --check\n详见 docs/rss-bridges.md"]
    ].map(([t, d, code]) => `<div class="api-card"><h3>${esc(t)}</h3><p class="muted">${esc(d)}</p><pre>${esc(code)}</pre></div>`).join("");
  }

  function showDetail(id) {
    const i = ITEMS.find(x => x.id === id);
    if (!i) return;
    const dims = (i.score_details && i.score_details.dimensions) || {};
    const DIM = { substance: "实质份量", novelty: "信息增量", evidence: "证据强度", mechanism: "机制信息量", transferability: "可迁移性" };
    const dimHtml = Object.keys(DIM).map(k => `<div class="dim-row"><span>${DIM[k]}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${Number(dims[k] || 0)}%"></div></div><b>${Number(dims[k] || 0).toFixed(0)}</b></div>`).join("");
    const ents = Object.entries(i.entities || {}).filter(([, v]) => v && v.length)
      .map(([k, v]) => `<div class="meta"><b>${esc(k)}</b> ${v.map(esc).join(" · ")}</div>`).join("");
    $("#modal-body").innerHTML = `
      <div class="lead-label">条目详情 · ${esc(i.id.slice(0, 10))}</div>
      <h2 style="margin:6px 0 10px;font-size:20px">${esc(i.title)}</h2>
      <div class="meta">${chips(i)}<span>${esc(fmtDate(i.published_at))}</span></div>
      <p class="summary">${esc(i.summary)}</p>
      ${i.recommendation_reason ? `<p class="reason">推荐理由：${esc(i.recommendation_reason)}</p>` : ""}
      <div class="group-title">五维评分 · 总分 ${Number(i.score || 0).toFixed(1)}</div>${dimHtml}
      <p class="muted">评分方法：${esc(METHOD_ZH[(i.score_details || {}).method] || (i.score_details || {}).method || "—")}
      ${(i.score_details || {}).delta != null ? " · 双评分歧 " + Number(i.score_details.delta).toFixed(1) : ""}</p>
      <div class="group-title">命中实体</div>${ents || '<p class="muted">无</p>'}
      <div class="card-foot" style="margin-top:16px">
        <span class="muted">DOI：${esc(i.doi || "—")} · 事件键：${esc((i.event_key || "").slice(0, 20))}</span>
        <a href="${esc(i.link)}" target="_blank" rel="noopener">打开原文 ↗</a>
      </div>`;
    $("#modal").hidden = false;
  }

  const VIEW_TITLES = {
    daily: "精选", hot: "热点榜", cumulative: "累积热度", elements: "元素追踪",
    api: "开放接口", sources: "信源注册表"
  };

  function switchView(view) {
    state.view = view;
    document.querySelectorAll(".view").forEach(s => s.classList.toggle("active", s.id === "view-" + view));
    document.querySelectorAll(".nav-btn").forEach(b => b.classList.toggle("active", b.dataset.view === view));
    $("#page-title").textContent = VIEW_TITLES[view] || "精选";
    const catTabs = $("#cat-tabs");
    if (catTabs) catTabs.style.display = view === "daily" ? "" : "none";
    if (view === "hot") renderHot();
    if (view === "cumulative") renderCum();
    if (view === "elements") renderElements();
    if (view === "daily") renderDaily();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function init() {
    const saved = localStorage.getItem("cmr-theme");
    if (saved) document.documentElement.setAttribute("data-theme", saved);
    $("#theme").onclick = () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("cmr-theme", next);
    };
    $("#nav").addEventListener("click", e => {
      const b = e.target.closest("[data-view]"); if (b) switchView(b.dataset.view);
    });
    document.querySelector(".brand").addEventListener("click", e => { e.preventDefault(); switchView("daily"); });
    $("#cat-tabs").addEventListener("click", e => {
      const b = e.target.closest("[data-cat]"); if (!b) return;
      state.category = b.dataset.cat;
      $("#cat-tabs").querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t === b));
      renderDaily();
    });
    $("#hot-tabs").addEventListener("click", e => {
      const b = e.target.closest("[data-board]"); if (!b) return;
      state.hotBoard = b.dataset.board;
      $("#hot-tabs").querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t === b));
      renderHot();
    });
    $("#cum-tabs").innerHTML = Object.keys(CUM_LABELS).map(k =>
      `<button class="tab ${k === state.cumCategory ? "active" : ""}" data-cum="${k}">${CUM_LABELS[k]}</button>`).join("");
    $("#cum-tabs").addEventListener("click", e => {
      const b = e.target.closest("[data-cum]"); if (!b) return;
      state.cumCategory = b.dataset.cum;
      $("#cum-tabs").querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t === b));
      renderCum();
    });
    $("#element-grid").addEventListener("click", e => {
      const c = e.target.closest("[data-el]"); if (!c) return;
      state.element = state.element === c.dataset.el ? "" : c.dataset.el;
      renderElements();
      if (state.element) { switchView("elements"); }
    });
    let timer = null;
    $("#search").addEventListener("input", e => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        state.q = e.target.value.trim();
        switchView("daily");
        renderDaily();
      }, 180);
    });
    document.addEventListener("click", e => {
      const d = e.target.closest("[data-detail]"); if (d) showDetail(d.dataset.detail);
    });
    $("#modal-close").onclick = () => { $("#modal").hidden = true; };
    $("#modal").addEventListener("click", e => { if (e.target === $("#modal")) $("#modal").hidden = true; });
    document.addEventListener("keydown", e => {
      if (e.key === "Escape") { $("#modal").hidden = true; $("#owner-modal").hidden = true; }
      if (e.key === "/" && !/^(INPUT|TEXTAREA)$/.test(document.activeElement.tagName)) {
        e.preventDefault(); $("#search").focus();
      }
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "o") {
        e.preventDefault();
        ownerUnlocked ? switchView("sources") : openOwnerModal();
      }
    });

    $("#owner-close").onclick = () => { $("#owner-modal").hidden = true; };
    $("#owner-modal").addEventListener("click", e => { if (e.target === $("#owner-modal")) $("#owner-modal").hidden = true; });
    $("#owner-form").addEventListener("submit", e => {
      e.preventDefault();
      if (ownerHash($("#owner-pass").value.trim()) === OWNER_HASH) unlockOwner();
      else { $("#owner-error").textContent = "口令不正确"; $("#owner-pass").select(); }
    });
    try { ownerUnlocked = sessionStorage.getItem("cmr-owner") === "1"; } catch (_) {}
    const ownerParam = new URLSearchParams(location.search).get("owner");
    if (ownerUnlocked || (ownerParam && ownerHash(ownerParam) === OWNER_HASH)) unlockOwner();
    else if (ownerParam === "1") openOwnerModal();

    renderHero(); renderDaily(); renderHot(); renderCum(); renderElements(); renderApi();
  }
  init();
})();
