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
  const XMOL_NEWS = q => "https://www.x-mol.com/news/search?pageNo=1&keyWords=" + encodeURIComponent(q || "");
  const XMOL_PAPER = "https://www.x-mol.com/paper";
  const XMOL_ZD = "https://www.x-mol.com/zd";
  const SCMP_SEARCH = q => "https://www.scmp.com/search/" + encodeURIComponent(q || "");
  const SCMP_GNEWS = q => "https://news.google.com/search?q=" + encodeURIComponent("site:scmp.com " + (q || "")) + "&hl=en-US&gl=US&ceid=US:en";
  const xmolLink = i => i.doi ? XMOL_ZD : XMOL_NEWS((i.title || "").slice(0, 60));
  const xmolTip = i => i.doi ? "在 X-MOL 文献直达中查询 DOI：" + i.doi : "在 X-MOL 资讯检索中查找相关中文解读";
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
        <span><button class="link-btn" data-detail="${esc(i.id)}">评分与证据详情</button> · <a href="${esc(i.link)}" target="_blank" rel="noopener">打开原文 ↗</a> · <a href="${esc(xmolLink(i))}" target="_blank" rel="noopener" title="${esc(xmolTip(i))}">X-MOL ↗</a></span>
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
          <a href="${esc(i.link)}" target="_blank" rel="noopener">打开 ↗</a>
          <a href="${esc(xmolLink(i))}" target="_blank" rel="noopener" title="${esc(xmolTip(i))}">X-MOL ↗</a></div>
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
            <a href="${esc(lead.link)}" target="_blank" rel="noopener">打开原文 ↗</a>
            <a href="${esc(xmolLink(lead))}" target="_blank" rel="noopener" title="${esc(xmolTip(lead))}">X-MOL ↗</a></div>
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
    const scmp = ITEMS.filter(i => i.source_id === "scmp");
    if (scmp.length) {
      html += `<div class="group-title">南华早报 · 产业与政策速览 · ${scmp.length}</div><div class="card"><ul class="rest-list">` +
        scmp.slice(0, 10).map(i => `<li class="scmp-rest"><a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a>
          <span class="muted">${esc(fmtDate(i.published_at))}</span>
          <a href="${esc(SCMP_SEARCH((i.title || "").slice(0, 60)))}" target="_blank" rel="noopener" title="在南华早报站内搜索">站内查 ↗</a></li>`).join("") + "</ul></div>";
    }
    const rest = ITEMS.filter(i => !i.selected && i.source_id !== "scmp" && i.relevance >= 40);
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

  /* ---- X-MOL 联动与多维数据分析 ---- */
  const STOPWORDS = new Set("the and for with from that this into via using based study studies novel high new recent research results paper article data analysis method methods properties performance effect effects towards through remarkable efficient enhanced improved synthesis design strategy approach materials material chemistry chemical science journal nature communications applied advanced international edition American chemical society rare earth".split(" "));
  const EXAMPLES = ["rare earth", "perovskite", "electrocatalyst", "solid electrolyte", "Sc", "稀土", "钙钛矿", "高熵合金"];

  function dayKey(s) {
    try {
      const d = new Date(s);
      return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    } catch (_) { return ""; }
  }
  function lastDays(n) {
    const out = [];
    const base = new Date();
    for (let k = n - 1; k >= 0; k--) {
      const d = new Date(base.getFullYear(), base.getMonth(), base.getDate() - k);
      out.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`);
    }
    return out;
  }
  function dailyCounts(list, days) {
    const tot = Object.fromEntries(days.map(d => [d, 0]));
    const sel = Object.fromEntries(days.map(d => [d, 0]));
    list.forEach(i => {
      const k = dayKey(i.published_at);
      if (k in tot) { tot[k]++; if (i.selected) sel[k]++; }
    });
    return { tot: days.map(d => tot[d]), sel: days.map(d => sel[d]) };
  }
  function trendSvg(tot, sel, days) {
    const max = Math.max(1, ...tot);
    const W = 700, H = 148, pad = 14, step = (W - pad * 2) / tot.length;
    const barW = Math.max(4, step * 0.56);
    const bars = tot.map((v, i) => {
      const x = pad + i * step + (step - barW) / 2;
      const h1 = (v / max) * (H - 40), h2 = (sel[i] / max) * (H - 40);
      return `<rect x="${x.toFixed(1)}" y="${(H - 24 - h1).toFixed(1)}" width="${barW.toFixed(1)}" height="${h1.toFixed(1)}" rx="2" fill="var(--accent-soft, #dbeafe)">
        <title>${days[i]} · 收录 ${v} · 精选 ${sel[i]}</title></rect>
        ${sel[i] ? `<rect x="${x.toFixed(1)}" y="${(H - 24 - h2).toFixed(1)}" width="${barW.toFixed(1)}" height="${h2.toFixed(1)}" rx="2" fill="var(--accent)"></rect>` : ""}
        <text x="${(x + barW / 2).toFixed(1)}" y="${H - 7}" text-anchor="middle" font-size="9" fill="var(--muted)">${days[i].slice(5)}</text>`;
    }).join("");
    return `<svg class="trend-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="近 14 天收录与精选趋势">${bars}</svg>`;
  }
  function hBars(rows, max, attrName) {
    const m = Math.max(1, max || 0, ...rows.map(r => r.n));
    return rows.map(r => `<div class="dist-row ${attrName ? "clickable" : ""}" ${attrName ? `${attrName}="${esc(r.key)}" role="button" tabindex="0"` : ""}>
      <span class="dist-name" title="${esc(r.key)}">${esc(r.key)}</span>
      <span class="dist-track"><i style="width:${(r.n / m * 100).toFixed(1)}%"></i></span>
      <span class="dist-val">${r.n}</span></div>`).join("");
  }
  function countBy(list, fn) {
    const m = new Map();
    list.forEach(i => fn(i).forEach(k => { if (k) m.set(k, (m.get(k) || 0) + 1); }));
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }
  function ratioBar(parts) {
    const total = Math.max(1, parts.reduce((s, p) => s + p.n, 0));
    return `<div class="ratio-track">${parts.map(p =>
      `<i style="width:${(p.n / total * 100).toFixed(1)}%;background:${p.color}" title="${esc(p.label)} ${p.n}"></i>`).join("")}</div>
      <div class="ratio-legend">${parts.map(p => `<span><b style="background:${p.color}"></b>${esc(p.label)} ${p.n}</span>`).join("")}</div>`;
  }
  function kwFreq(list) {
    const m = new Map();
    list.forEach(i => {
      const txt = `${i.title || ""} ${i.summary || ""}`;
      const words = new Set((txt.toLowerCase().match(/[a-z][a-z0-9\-]{4,}/g) || []).filter(w => !STOPWORDS.has(w) && !/^\d+$/.test(w)));
      words.forEach(w => m.set(w, (m.get(w) || 0) + 1));
    });
    return [...m.entries()].sort((a, b) => b[1] - a[1]).slice(0, 18);
  }

  function renderTopic() {
    const box = $("#xmol-topic");
    if (!box) return;
    const q = ($("#xmol-q") && $("#xmol-q").value || "").trim();
    const scmpAll = ITEMS.filter(i => i.source_id === "scmp");
    const stat = $("#scmp-stat");
    if (stat) stat.textContent = "南华早报已收录 " + scmpAll.length + " 条";
    if (!q) {
      box.innerHTML = `<p class="muted" style="margin:12px 0 8px">输入主题词后，这里即时给出本站命中统计；或者直接试：</p>
        <div class="kw-list">${EXAMPLES.map(w => `<button class="kw-chip" data-example="${esc(w)}">${esc(w)}</button>`).join("")}</div>`;
      return;
    }
    const low = q.toLowerCase();
    const hits = ITEMS.filter(i => (i.title + " " + i.summary + " " + i.source + " " + (i.doi || "") + " " + JSON.stringify(i.entities || {})).toLowerCase().includes(low));
    const sel = hits.filter(i => i.selected);
    const avg = hits.length ? hits.reduce((s, i) => s + (i.score || 0), 0) / hits.length : 0;
    const days = lastDays(14);
    const dc = dailyCounts(hits, days);
    const els = countBy(hits, i => (i.entities && i.entities.elements) || []).slice(0, 6);
    const srcs = countBy(hits, i => [i.source]).slice(0, 6);
    const scmpHits = hits.filter(i => i.source_id === "scmp");
    const newsUrl = /^10\.\d{4,9}\//i.test(q) ? XMOL_ZD : XMOL_NEWS(q);
    box.innerHTML = `
      <div class="topic-head"><div><b>「${esc(q)}」本站命中 ${hits.length} 条</b>
        <span class="muted">精选 ${sel.length} · 均分 ${avg.toFixed(1)} · 含 DOI ${hits.filter(i => i.doi).length} 条 · 南华早报 ${scmpHits.length} 条</span></div>
        <span><a class="link-btn" href="${esc(newsUrl)}" target="_blank" rel="noopener">X-MOL ↗</a>
          <a class="link-btn" href="${esc(SCMP_SEARCH(q))}" target="_blank" rel="noopener">南华早报 ↗</a></span></div>
      ${hits.length ? `<div class="topic-grid">
        <div><div class="mini-title">近 14 天命中趋势</div>${trendSvg(dc.tot, dc.sel, days)}</div>
        <div><div class="mini-title">关联元素</div>${els.length ? hBars(els.map(([k, n]) => ({ key: k, n })), 0) : '<p class="muted">无</p>'}
          <div class="mini-title" style="margin-top:12px">主要信源</div>${hBars(srcs.map(([k, n]) => ({ key: k, n })), 0)}</div>
      </div>
      ${scmpHits.length ? `<div class="mini-title">南华早报相关报道 · ${scmpHits.length} 条</div>
      <ul class="topic-hits">${scmpHits.slice(0, 5).map(i =>
        `<li><a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a>
          <span class="muted">${esc(fmtDate(i.published_at))}</span>
          <a href="${esc(SCMP_SEARCH((i.title || "").slice(0, 60)))}" target="_blank" rel="noopener">站内查 ↗</a></li>`).join("")}</ul>` : ""}
      <div class="mini-title">代表条目（按评分）</div>
      <ul class="topic-hits">${hits.slice().sort((a, b) => (b.score || 0) - (a.score || 0)).slice(0, 6).map(i =>
        `<li><a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a>
          <span class="muted">${esc(i.source)} · ${Number(i.score || 0).toFixed(0)} 分</span>
          <a href="${esc(xmolLink(i))}" target="_blank" rel="noopener" title="${esc(xmolTip(i))}">X-MOL ↗</a></li>`).join("")}</ul>`
        : '<p class="muted">本站暂无命中；可点击右上角直接到 X-MOL 或南华早报检索。</p>'}`;
  }

  function renderAnalysis() {
    const days = lastDays(14);
    const dc = dailyCounts(ITEMS, days);
    const c = D.counts || {};
    const doiCount = ITEMS.filter(i => i.doi).length;
    const recent7 = ITEMS.filter(i => (Date.now() - new Date(i.published_at).getTime()) <= 7 * 86400000).length;
    const kpis = [
      [ITEMS.length, "收录条目"], [SELECTED.length, "精选"],
      [ITEMS.length ? (SELECTED.length / ITEMS.length * 100).toFixed(1) + "%" : "0%", "精选率"],
      [recent7, "近 7 天新增"], [doiCount, "带 DOI"], [c.channels || 17, "启用通道"]
    ];
    const srcTop = countBy(ITEMS, i => [i.source]).slice(0, 10).map(([k, n]) => ({ key: k, n }));
    const srcRows = ITEMS.filter(i => srcTop.some(r => r.key === i.source));
    const catCounts = countBy(ITEMS, i => [CATEGORY_ZH[i.category] || i.category]);
    const regionCounts = countBy(ITEMS, i => [i.region === "domestic" ? "国内" : "海外"]);
    const langCounts = countBy(ITEMS, i => [i.lang === "zh" ? "中文" : "English"]);
    const scoreBuckets = [[0, 50, "<50"], [50, 60, "50–59"], [60, 70, "60–69"], [70, 80, "70–79"], [80, 999, "≥80"]]
      .map(([lo, hi, label]) => ({ key: label, n: ITEMS.filter(i => (i.score || 0) >= lo && (i.score || 0) < hi).length }));
    const kws = kwFreq(ITEMS);
    const entityCols = ["element", "material", "mechanism"].map(cat =>
      `<div class="ana-col"><div class="mini-title">${esc(CUM_LABELS[cat] || cat)} TOP 8</div>` +
      (hBars((CUM[cat] || []).slice(0, 8).map(r => ({ key: r.name, n: r.reports })), 0, "data-ana-cum") ||
        (hBars(countBy(ITEMS, i => (i.entities && i.entities[cat]) || []).slice(0, 8).map(([k, n]) => ({ key: k, n })), 0, "data-ana-cum"))) +
      `</div>`).join("");

    $("#analysis-body").innerHTML = `
      <div class="kpi-row">${kpis.map(([n, l]) => `<div class="stat-card"><b>${esc(n)}</b><span>${esc(l)}</span></div>`).join("")}</div>
      <div class="ana-card"><div class="ana-head"><h3>近 14 天收录与精选趋势</h3><span class="muted">浅色=收录 · 深色=精选 · 悬停查看当日</span></div>
        ${trendSvg(dc.tot, dc.sel, days)}</div>
      <div class="ana-two">
        <div class="ana-card"><div class="ana-head"><h3>信源分布 TOP 10</h3><span class="muted">点击查看来源合集</span></div>
          ${hBars(srcTop, 0, "data-ana-src")}</div>
        <div class="ana-card"><div class="ana-head"><h3>类别 / 区域 / 语种 / 评分</h3></div>
          <div class="mini-title">类别</div>${ratioBar(catCounts.map(([k, n], idx) => ({ label: k, n, color: ["var(--accent)", "var(--teal)", "#d97706", "#7c3aed", "#0891b2", "#64748b", "#db2777"][idx % 7] })))}
          <div class="mini-title">区域与语种</div>${ratioBar(regionCounts.map(([k, n], idx) => ({ label: k, n, color: idx ? "var(--accent)" : "var(--teal)" })))}
          ${ratioBar(langCounts.map(([k, n], idx) => ({ label: k, n, color: idx ? "#7c3aed" : "var(--teal)" })))}
          <div class="mini-title">评分分布</div>${hBars(scoreBuckets, 0)}</div>
      </div>
      <div class="ana-card"><div class="ana-head"><h3>元素 / 材料 / 机理热度分布</h3><span class="muted">点击任一行查看原文链接合集</span></div>
        <div class="ana-three">${entityCols}</div></div>
      <div class="ana-card"><div class="ana-head"><h3>高频主题词</h3><span class="muted">点击填入 X-MOL 检索台并分析本站命中</span></div>
        <div class="kw-list">${kws.map(([w, n]) => `<button class="kw-chip" data-example="${esc(w)}">${esc(w)} <small>${n}</small></button>`).join("") || '<span class="muted">暂无</span>'}</div></div>`;

    const body = $("#analysis-body");
    body.onclick = e => {
      const el = e.target.closest("[data-example]");
      if (el) { $("#xmol-q").value = el.dataset.example; renderTopic(); $("#xmol-topic").scrollIntoView({ behavior: "smooth", block: "center" }); return; }
      const cum = e.target.closest("[data-ana-cum]");
      if (cum) {
        const name = cum.dataset.anaCum;
        for (const cat of ["element", "material", "mechanism"]) {
          if ((CUM[cat] || []).some(r => r.name === name)) { showCollection(cat, name); return; }
        }
        return;
      }
      const sr = e.target.closest("[data-ana-src]");
      if (sr) {
        const src = sr.dataset.anaSrc;
        showSourceModal("信源", src, `${src} 的全部收录条目，点击标题直达原文`, srcRows.filter(i => i.source === src));
      }
    };
    body.onkeydown = e => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const el = e.target.closest("[data-ana-cum],[data-ana-src]");
      if (el) { e.preventDefault(); el.click(); }
    };
    renderTopic();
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
      ["授权 RSS 桥", "微信公众号（含 X-MOL资讯）、X 白名单 List 通过自有/授权桥接入，令牌只存 .env。",
       "python -m src bridge --check\n详见 docs/rss-bridges.md"],
      ["X-MOL 题录导入", "从 X-MOL 登录态导出 DOI / BibTeX / CSV，导入后参与评分、热度与数据分析。",
       "python -m src import-xmol --file my-dois.txt\n详见 docs/xmol-integration.md"]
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
        <span><a href="${esc(i.link)}" target="_blank" rel="noopener">打开原文 ↗</a> ·
        <a href="${esc(xmolLink(i))}" target="_blank" rel="noopener" title="${esc(xmolTip(i))}">X-MOL ↗</a></span>
      </div>`;
    $("#modal").hidden = false;
  }

  const VIEW_TITLES = {
    daily: "精选", hot: "热点榜", cumulative: "累积热度", elements: "元素追踪",
    analysis: "X-MOL · 数据分析", api: "开放接口", sources: "信源注册表"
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
    if (view === "analysis") renderAnalysis();
    if (view === "daily") renderDaily();
    try { history.replaceState(null, "", "#" + view); } catch (_) {}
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
    let xtimer = null;
    $("#xmol-q").addEventListener("input", () => {
      clearTimeout(xtimer);
      xtimer = setTimeout(renderTopic, 150);
    });
    $("#xmol-news").onclick = () => {
      const q = ($("#xmol-q").value || "").trim();
      const url = /^10\.\d{4,9}\//i.test(q) ? XMOL_ZD : XMOL_NEWS(q);
      window.open(url, "_blank", "noopener");
    };
    $("#xmol-paper").onclick = () => window.open(XMOL_PAPER, "_blank", "noopener");
    $("#xmol-zd").onclick = () => window.open(XMOL_ZD, "_blank", "noopener");
    $("#scmp-search").onclick = () => {
      const q = ($("#xmol-q").value || "").trim() || "rare earth";
      window.open(SCMP_SEARCH(q), "_blank", "noopener");
    };
    $("#scmp-news").onclick = () => {
      const q = ($("#xmol-q").value || "").trim() || "rare earth";
      window.open(SCMP_GNEWS(q), "_blank", "noopener");
    };
    $("#xmol-topic").addEventListener("click", e => {
      const ex = e.target.closest("[data-example]");
      if (ex) { $("#xmol-q").value = ex.dataset.example; renderTopic(); }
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

    renderHero(); renderDaily(); renderHot(); renderCum(); renderElements(); renderAnalysis(); renderApi();
    const startView = (location.hash || "").replace("#", "");
    if (startView && $("#view-" + startView)) switchView(startView);
  }
  init();
})();
