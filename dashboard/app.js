"use strict";

const TOKEN = document.querySelector('meta[name="dash-token"]').content;
const $ = (id) => document.getElementById(id);

/* ================= DOM helpers ================= */
function el(tag, props, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "value" || k === "checked" || k === "disabled") n[k] = v;
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) n.append(c);
  return n;
}

const ICONS = {
  home: "M2 7.5L8 2.5l6 5M3.5 6.5V14h3.5V9.5h2V14h3.5V6.5",
  globe: "M8 1.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM1.5 8h13M8 1.5c2 2 2.8 4 2.8 6.5S10 12.5 8 14.5M8 1.5C6 3.5 5.2 5.5 5.2 8S6 12.5 8 14.5",
  play: "M8 1.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM6.5 5.5l4 2.5-4 2.5z",
  list: "M3 4h10M3 8h10M3 12h6",
  link: "M6.5 9.5l3-3M5 8L3.5 9.5a2.1 2.1 0 003 3L8 11M8 5l1.5-1.5a2.1 2.1 0 013 3L11 8",
  refresh: "M13 8a5 5 0 11-1.5-3.5M13 2.5v3h-3",
  search: "M7 12a5 5 0 100-10 5 5 0 000 10zM14 14l-3.5-3.5",
  download: "M8 2v8M4.5 7L8 10.5 11.5 7M3 13.5h10",
  trash: "M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.5 9h6l.5-9",
  plus: "M8 3v10M3 8h10",
  close: "M3.5 3.5l9 9M12.5 3.5l-9 9",
  check: "M3 8.5l3.5 3.5L13 4.5",
  open: "M9 2.5h4.5V7M13.5 2.5L7.5 8.5M11 9.5v3.5H3V5h3.5",
  warn: "M8 2L1.5 13.5h13zM8 6.5v3.5M8 12v.01",
  eye: "M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8zM8 10a2 2 0 100-4 2 2 0 000 4z",
};
function icon(name, size = 16) {
  const ns = "http://www.w3.org/2000/svg";
  const s = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 16 16", width: size, height: size, fill: "none", stroke: "currentColor", "stroke-width": "1.25", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) s.setAttribute(k, v);
  const p = document.createElementNS(ns, "path");
  p.setAttribute("d", ICONS[name]);
  s.append(p);
  return s;
}
function btn(label, o = {}) {
  return el("button", { type: "button", class: "btn " + (o.kind || "") + (label ? "" : " icon-only"), title: o.title, "aria-label": o.aria || o.title || label, disabled: o.disabled, onclick: o.onclick },
    o.icon ? icon(o.icon) : null, label ? el("span", {}, label) : null);
}
const dot = (tone) => el("span", { class: "dot " + (tone || "") });
const safeUrl = (u) => (typeof u === "string" && /^https:\/\//.test(u) ? u : null);

/* ================= time ================= */
const pad = (n) => String(n).padStart(2, "0");
const toDate = (s) => (s ? new Date(s) : null);
function fmtDT(s) { const d = toDate(s); return d ? `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}` : "—"; }
function fmtFull(s) { const d = toDate(s); return d ? `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}` : ""; }
function rel(s) {
  const d = toDate(s); if (!d) return "";
  const m = Math.round((Date.now() - d.getTime()) / 60000);
  if (m < 1) return "방금 전"; if (m < 60) return m + "분 전";
  const h = Math.round(m / 60); if (h < 24) return h + "시간 전";
  return Math.round(h / 24) + "일 전";
}
const timeCell = (s) => el("span", { class: "nowrap", title: fmtFull(s) }, fmtDT(s), s ? el("span", { class: "faint" }, " · " + rel(s)) : null);

/* ================= safe markdown ================= */
function inlineMd(text) {
  const frag = document.createDocumentFragment();
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https:\/\/[^)\s]+\))/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) frag.append(text.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith("**")) frag.append(el("strong", {}, tok.slice(2, -2)));
    else if (tok.startsWith("`")) frag.append(el("code", {}, tok.slice(1, -1)));
    else { const mm = /^\[([^\]]+)\]\((https:\/\/[^)\s]+)\)$/.exec(tok); frag.append(el("a", { href: mm[2], target: "_blank", rel: "noopener noreferrer" }, mm[1])); }
    last = m.index + tok.length;
  }
  if (last < text.length) frag.append(text.slice(last));
  return frag;
}
function renderMarkdown(src) {
  const root = el("div", { class: "md" });
  const lines = src.replace(/\r\n/g, "\n").split("\n");
  const LIST = /^\s*([-*]|\d+\.)\s+/;
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^```/.test(line)) { const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++; root.append(el("pre", {}, el("code", {}, buf.join("\n")))); continue; }
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    if (h) { root.append(el("h" + (h[1].length + 1), {}, inlineMd(h[2]))); i++; continue; }
    if (LIST.test(line)) {
      const list = el(/^\s*\d+\./.test(line) ? "ol" : "ul");
      while (i < lines.length && LIST.test(lines[i])) { list.append(el("li", {}, inlineMd(lines[i].replace(LIST, "")))); i++; }
      root.append(list); continue;
    }
    if (/^\|.*\|\s*$/.test(line) && i + 1 < lines.length && /^\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
      const cells = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((s) => s.trim());
      const head = cells(line); i += 2;
      const tbody = el("tbody");
      while (i < lines.length && /^\|.*\|\s*$/.test(lines[i])) { tbody.append(el("tr", {}, cells(lines[i]).map((c) => el("td", {}, inlineMd(c))))); i++; }
      root.append(el("div", { class: "md-table" }, el("table", {}, el("thead", {}, el("tr", {}, head.map((c) => el("th", {}, inlineMd(c))))), tbody)));
      continue;
    }
    if (/^>\s?/.test(line)) { const buf = []; while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, "")); root.append(el("blockquote", {}, inlineMd(buf.join(" ")))); continue; }
    if (/^---+\s*$/.test(line)) { root.append(el("hr")); i++; continue; }
    if (!line.trim()) { i++; continue; }
    const buf = [line]; i++;
    while (i < lines.length && lines[i].trim() && !/^(```|#{1,4}\s|>|\|)/.test(lines[i]) && !LIST.test(lines[i])) buf.push(lines[i++]);
    root.append(el("p", {}, inlineMd(buf.join(" "))));
  }
  return root;
}

/* ================= constants ================= */
const STATUS = {
  unverified: ["미검증", "warn"], pending_dns: ["DNS 검증 중", "info"], verified: ["검증됨", "ok"],
  excluded: ["제외됨", ""], out_of_scope: ["범위 밖", ""],
};
const SESSION_STATUS = { running: ["진행 중", "info"], succeeded: ["완료", "ok"], failed: ["실패", "bad"], notStarted: ["대기", ""] };
const DETAIL = { inProgress: "진행 중", completed: "완료", stopped: "중지됨" };
const isAuto = () => !!S && S.config.action_approval === "not-required";
const waitLabel = () => (isAuto() ? "입력 대기" : "계획 승인 대기");
const detailLabel = (d) => (d === "waitingForInput" ? waitLabel() : DETAIL[d] || d || "—");
const APPROVAL_LABEL = { required: "수동 승인 (required)", "not-required": "자동 모드 (not-required)" };
const ORIGIN = { "easm-high-risk": "EASM 고위험", "easm-inventory": "EASM 인벤토리", manual: "수동 등록" };
const ACTION = { check: "연결 확인", sync: "EASM 동기화", add_target: "수동 등록", export_csv: "CSV 내보내기", verify_target: "검증 처리", exclude_target: "제외", delete_target: "삭제", reset_target: "복원", plan_run: "실행 계획 확인", start_run: "세션 시작", poll: "상태 확인" };
const SVC_CLASS = { "Defender EASM API": "svc-easm", "Perception MCP": "svc-mcp", "Microsoft Entra ID": "svc-entra", DNS: "svc-dns" };
const STAGES = ["발견", "범위 확인", "소유권 검증", "모의침투", "결과 검토"];
const CVE_RE = /CVE-\d{4}-\d{4,}/g;
const SYNC_MODES = { "high-risk": "고위험 필터", inventory: "인벤토리 (허가 범위 전체)", both: "둘 다" };

/* ================= state ================= */
let S = null;
let busy = 0;
const ui = {
  view: "overview", selected: new Set(), q: "", fStatus: "", fOrigin: "", onlyHigh: false, sort: { key: "risk", dir: -1 },
  syncMode: "high-risk", flyout: null, sq: "", sStatus: "", aAction: "", aFailed: false, expanded: new Set(), reports: {},
};

async function http(path, opts = {}) {
  const res = await fetch(path, { ...opts, headers: { "X-Dash-Token": TOKEN, ...(opts.headers || {}) } });
  const data = await res.json();
  if (!data.ok) throw new Error(data.error || "요청 실패");
  return data;
}
async function act(action, params = {}, label = "") {
  busy++; document.body.classList.add("busy"); $("progress").hidden = false;
  $("busyText").textContent = (label || "처리") + " 중…";
  try { return (await http("/api/action", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action, ...params }) })).result; }
  finally { busy--; if (!busy) { document.body.classList.remove("busy"); $("progress").hidden = true; $("busyText").textContent = ""; } }
}
async function refresh() { S = (await http("/api/state")).state; renderAll(); }
async function run(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(typeof okMsg === "function" ? okMsg(r) : okMsg); await refresh(); return r; }
  catch (e) { toast(e.message, true); await refresh().catch(() => {}); }
}
function toast(msg, isError) {
  const t = el("div", { class: "toast" + (isError ? " error" : ""), role: isError ? "alert" : "status" },
    el("div", { class: "grow" }, msg), btn("", { kind: "subtle sm", icon: "close", title: "닫기", onclick: () => t.remove() }));
  $("toasts").append(t);
  setTimeout(() => t.remove(), isError ? 10000 : 5000);
}

/* ================= derived data ================= */
const sessionsOf = (host) => S.sessions.filter((s) => s.hostname === host);
const isActive = (s) => s.status === "running" || s.status === "notStarted";
const hostActive = (host) => sessionsOf(host).some(isActive);
const cvesOf = (t) => [...new Set(t.findings.flatMap((f) => f.title.match(CVE_RE) || []))];

function progressOf(t) {
  const ss = sessionsOf(t.hostname);
  if (t.status === "out_of_scope") return { filled: 1, live: false, label: "허가 범위 밖" };
  if (t.status === "excluded") return { filled: 0, live: false, label: "제외됨" };
  if (ss.some((s) => s.status === "succeeded")) return { filled: 5, live: false, label: "결과 검토" };
  if (ss.some(isActive)) return { filled: 3, live: true, label: ss.some((s) => s.status_detail === "waitingForInput") ? waitLabel() : "모의침투 진행" };
  if (t.status === "verified") return { filled: 3, live: false, label: "세션 시작 대기" };
  if (t.status === "pending_dns") return { filled: 2, live: true, label: "소유권 검증 중" };
  return { filled: 2, live: false, label: "소유권 검증 대기" };
}
function stepsBar(p) {
  return el("span", { class: "steps", title: STAGES.join(" → ") }, STAGES.map((_, i) => el("i", { class: i < p.filled ? "on" : i === p.filled && p.live ? "live" : "" })));
}
function metrics() {
  const tracked = S.targets.filter((t) => !["out_of_scope", "excluded"].includes(t.status));
  const tested = new Set(S.sessions.map((s) => s.hostname));
  const reviewed = new Set(S.sessions.filter((s) => s.status === "succeeded").map((s) => s.hostname));
  const verifiedSet = new Set([...tracked.filter((t) => t.status === "verified").map((t) => t.hostname), ...tested]);
  return {
    total: S.targets.length, inScope: S.targets.filter((t) => t.status !== "out_of_scope").length, tracked: tracked.length,
    high: tracked.filter((t) => t.high_risk_count > 0).length,
    awaiting: tracked.filter((t) => t.status === "unverified" || t.status === "pending_dns").length,
    verified: tracked.filter((t) => t.status === "verified").length,
    active: S.sessions.filter(isActive).length,
    approvals: S.sessions.filter((s) => s.status_detail === "waitingForInput").length,
    failed: S.sessions.filter((s) => s.status === "failed").length,
    verifiedAny: verifiedSet.size, tested: tested.size, reviewed: reviewed.size,
  };
}
function nextAction(t) {
  const act_ = sessionsOf(t.hostname).find(isActive);
  if (act_) return { label: "세션 보기", run: () => openFlyout("session", act_.session_id) };
  if (t.status === "unverified" || t.status === "pending_dns") return { label: "검증 처리", run: () => openVerifyDialog([t.hostname]) };
  if (t.status === "verified") return { label: sessionsOf(t.hostname).length ? "다시 실행" : "세션 시작", kind: "primary", run: () => openStartDialog(t.hostname) };
  if (t.status === "excluded") return { label: "복원", run: () => run(() => act("reset_target", { hostname: t.hostname }, "복원"), "복원했습니다.") };
  return null;
}

/* ================= shared view pieces ================= */
function pageHead(title, sub, right) { return el("div", { class: "page-head" }, el("div", {}, el("h1", {}, title), sub ? el("p", {}, sub) : null), right || null); }
function panel(title, body, right, pad) { return el("section", { class: "panel" }, el("div", { class: "panel-head" }, el("h2", {}, title), right || null), el("div", { class: "panel-body" + (pad ? " pad" : "") }, body)); }
function statusCell(status) { const [label, tone] = STATUS[status] || [status, ""]; return el("span", { class: "status" }, dot(tone), label); }
function sevCell(t) { return t.high_risk_count > 0 ? el("span", { class: "sev high", title: "High Severity 인사이트 " + t.high_risk_count + "건" }, "높음") : el("span", { class: "sev none", title: "High Severity 인사이트 없음" }, "—"); }
function originTags(t) { return t.origins.length ? el("span", { class: "sub" }, t.origins.map((o) => el("span", { class: "tag" }, ORIGIN[o] || o))) : "—"; }
function sessionStatusCell(s) {
  if (s.status_detail === "waitingForInput") return el("span", { class: "status" }, dot("warn"), waitLabel());
  const [label, tone] = SESSION_STATUS[s.status] || [s.status, ""];
  return el("span", { class: "status" }, dot(tone), label);
}
function emptyState(title, text, action) { return el("div", { class: "empty" }, el("strong", {}, title), text, action ? el("div", { class: "empty-action" }, action) : null); }
function option(value, label, cur) { return el("option", { value, selected: value === cur }, label); }

/* ================= navigation ================= */
const VIEWS = [
  { id: "overview", label: "개요", icon: "home" },
  { id: "assets", label: "노출 자산", icon: "globe" },
  { id: "sessions", label: "검증 세션", icon: "play" },
  { id: "audit", label: "활동 로그", icon: "list" },
  { id: "connections", label: "연결 및 정책", icon: "link" },
];
function go(view) { ui.view = view; if (location.hash !== "#/" + view) location.hash = "#/" + view; mountView(); }
function renderNav() {
  const m = metrics(); const nav = $("nav"); nav.replaceChildren();
  VIEWS.forEach((v, i) => {
    if (i === 3) nav.append(el("div", { class: "nav-sep" }));
    let badge = null;
    if (v.id === "assets") badge = el("span", { class: "badge", title: "추적 중 자산" }, String(m.tracked));
    if (v.id === "sessions" && (m.approvals || m.active)) badge = el("span", { class: "badge" + (m.approvals ? " warn" : ""), title: m.approvals ? "승인 필요" : "진행 중" }, String(m.approvals || m.active));
    nav.append(el("button", { type: "button", class: "nav-item", "aria-current": ui.view === v.id ? "page" : null, onclick: () => go(v.id) }, icon(v.icon), el("span", {}, v.label), badge));
  });
}
function renderTop() {
  const c = S.config, k = S.last_check;
  $("envChip").textContent = `${c.easm_workspace} · ${c.easm_region}`;
  const conn = $("connChip"); conn.replaceChildren();
  if (!k) conn.append(el("span", { class: "conn" }, dot(""), "연결 미확인"));
  else if (k.perception.setup_status === "ready") conn.append(el("span", { class: "conn", title: "마지막 확인 " + fmtFull(k.checked_at) }, dot("ok"), "Perception 준비됨"));
  else conn.append(el("span", { class: "conn", title: "Defender 포털에서 에이전트 설정을 확인하세요" }, dot("bad"), "Perception " + k.perception.setup_status));
}
function renderMsgbar() {
  const bar = $("msgbar"); bar.replaceChildren();
  const waiting = S.sessions.filter((s) => s.status_detail === "waitingForInput");
  if (!waiting.length) return;
  const s = waiting[0], u = safeUrl(s.web_url);
  bar.append(el("div", { class: "msgbar warn", role: "alert" }, icon("warn"),
    el("div", { class: "grow" }, el("strong", {}, isAuto() ? "에이전트가 입력을 기다리고 있습니다. " : "테스트 계획 승인이 필요합니다. "), waiting.length > 1 ? `${waiting.length}개 세션이 대기 중입니다.` : `${s.hostname} 세션이 ${isAuto() ? "입력" : "계획 승인"}을 기다리고 있습니다.`),
    btn("세션 보기", { onclick: () => { go("sessions"); openFlyout("session", s.session_id); } }),
    u ? el("a", { class: "btn primary", href: u, target: "_blank", rel: "noopener noreferrer" }, icon("open"), el("span", {}, isAuto() ? "포털에서 확인" : "포털에서 승인")) : null));
}

/* ================= view: overview ================= */
const Overview = {
  mount(root) {
    root.replaceChildren(
      pageHead("개요", "EASM이 발견한 외부 노출 자산을 허가 범위 안에서 검증하고, 웹 앱 모의침투 세션과 결과까지 추적합니다.", btn("새로고침", { icon: "refresh", onclick: () => run(async () => { if (S.sessions.some(isActive)) await act("poll", {}, "세션 상태 확인"); }, null) })),
      (this.kpis = el("div", { class: "kpis" })),
      el("div", { class: "cols" },
        el("div", { class: "col" }, (this.todo = el("div")), (this.recent = el("div"))),
        el("div", { class: "col" }, (this.funnel = el("div")), (this.activity = el("div")))));
  },
  update() {
    const m = metrics();
    const tile = (n, l, cls, onclick) => el("button", { type: "button", class: "kpi " + (cls || ""), onclick }, el("div", { class: "n" }, String(n)), el("div", { class: "l" }, l));
    const toAssets = (f) => () => { Object.assign(ui, { q: "", fStatus: "", fOrigin: "", onlyHigh: false, ...f }); go("assets"); };
    this.kpis.replaceChildren(
      tile(m.tracked, "추적 중 자산", "", toAssets({})),
      tile(m.high, "고위험 자산", m.high ? "danger" : "", toAssets({ onlyHigh: true })),
      tile(m.awaiting, "소유권 검증 대기", "", toAssets({ fStatus: "awaiting" })),
      tile(m.verified, "검증됨 · 시작 가능", "", toAssets({ fStatus: "verified" })),
      tile(m.active, "진행 중 세션", "", () => go("sessions")),
      tile(m.approvals, isAuto() ? "입력 필요" : "계획 승인 필요", m.approvals ? "alert" : "", () => go("sessions")));

    const rows = [];
    S.sessions.filter((s) => s.status_detail === "waitingForInput").forEach((s) => {
      const u = safeUrl(s.web_url);
      rows.push(todoRow("warn", `${isAuto() ? "입력 필요" : "계획 승인 필요"} — ${s.hostname}`, isAuto() ? "자동 모드로 진행 중이지만 에이전트가 추가 입력을 기다리고 있습니다. 포털에서 확인하세요." : "Defender 포털에서 테스트 계획을 검토하고 승인해야 능동 테스트가 시작됩니다.", u ? el("a", { class: "btn sm primary", href: u, target: "_blank", rel: "noopener noreferrer" }, isAuto() ? "포털에서 확인" : "포털에서 승인") : btn("세션 보기", { kind: "sm", onclick: () => openFlyout("session", s.session_id) })));
    });
    if (m.failed) rows.push(todoRow("bad", `실패한 세션 ${m.failed}건`, "세션 상세에서 원인을 확인하세요.", btn("세션 보기", { kind: "sm", onclick: () => go("sessions") })));
    const highAwaiting = S.targets.filter((t) => t.high_risk_count > 0 && (t.status === "unverified" || t.status === "pending_dns"));
    if (highAwaiting.length) rows.push(todoRow("bad", `고위험 자산 ${highAwaiting.length}개가 소유권 검증 전입니다`, "Approved targets 등록과 DNS 검증이 끝나야 모의침투를 시작할 수 있습니다.", btn("자산 보기", { kind: "sm", onclick: () => { Object.assign(ui, { q: "", fStatus: "awaiting", fOrigin: "", onlyHigh: true }); go("assets"); } })));
    else if (m.awaiting) rows.push(todoRow("warn", `소유권 검증 대기 ${m.awaiting}개`, "CSV로 내보내 포털에 등록하고 DNS 검증을 진행하세요.", btn("자산 보기", { kind: "sm", onclick: () => { Object.assign(ui, { q: "", fStatus: "awaiting", fOrigin: "", onlyHigh: false }); go("assets"); } })));
    const startable = S.targets.filter((t) => t.status === "verified" && !hostActive(t.hostname) && !sessionsOf(t.hostname).length);
    if (startable.length) rows.push(todoRow("ok", `세션을 시작할 수 있는 자산 ${startable.length}개`, "검증이 끝났고 아직 모의침투를 실행하지 않았습니다.", btn("자산 보기", { kind: "sm", onclick: () => { Object.assign(ui, { q: "", fStatus: "verified", fOrigin: "", onlyHigh: false }); go("assets"); } })));
    const k = S.last_check;
    if (k && k.perception.setup_status !== "ready") rows.push(todoRow("bad", "Perception 에이전트가 준비되지 않았습니다", `playbook 상태: ${k.perception.setup_status}`, btn("연결 확인", { kind: "sm", onclick: () => go("connections") })));
    if (!S.config.authorized_domains.length) rows.push(todoRow("warn", "허가 범위가 비어 있습니다", "설정 파일의 authorization.authorized_domains에 소유·승인된 도메인을 등록하세요.", btn("정책 보기", { kind: "sm", onclick: () => go("connections") })));
    this.todo.replaceChildren(panel("처리 필요", rows.length ? rows : emptyState("처리가 필요한 항목이 없습니다", "새 노출 자산이 발견되면 이곳에 표시됩니다.")));

    const sess = S.sessions.slice(0, 5);
    this.recent.replaceChildren(panel("최근 세션", sess.length ? el("table", { class: "grid" }, el("tbody", {}, sess.map((s) =>
      el("tr", { onclick: () => openFlyout("session", s.session_id) }, el("td", {}, el("div", { class: "host" }, s.hostname), el("div", { class: "small faint mono" }, s.session_id.slice(0, 8))), el("td", {}, sessionStatusCell(s)), el("td", { class: "small" }, timeCell(s.updated_at)))))) : emptyState("시작된 세션이 없습니다", "검증이 끝난 자산에서 모의침투 세션을 시작할 수 있습니다."), btn("모두 보기", { kind: "subtle sm", onclick: () => go("sessions") })));

    const stages = [["발견", m.total], ["허가 범위 내", m.inScope], ["소유권 검증", m.verifiedAny], ["모의침투 실행", m.tested], ["결과 확보", m.reviewed]];
    const max = Math.max(1, m.total);
    this.funnel.replaceChildren(panel("워크플로 현황", stages.map(([l, n]) => el("div", { class: "funnel-row" }, el("span", { class: "small muted" }, l), el("div", { class: "bar" }, el("i")), el("strong", { class: "small" }, String(n)))), null, false));
    this.funnel.querySelectorAll(".bar > i").forEach((i, idx) => { i.style.width = Math.round((stages[idx][1] / max) * 100) + "%"; });

    const acts = S.audit.filter((a) => a.action !== "plan_run").slice(0, 6);
    this.activity.replaceChildren(panel("최근 활동", acts.length ? acts.map((a) => el("div", { class: "list-row" }, dot(a.ok ? "ok" : "bad"),
      el("div", { class: "grow" }, el("div", {}, ACTION[a.action] || a.action, a.params.hostname ? el("span", { class: "muted" }, " · " + a.params.hostname) : null), el("div", { class: "small faint" }, serviceSummary(a.calls))),
      el("span", { class: "small faint", title: fmtFull(a.ts) }, rel(a.ts)))) : emptyState("활동 기록이 없습니다", ""), btn("활동 로그", { kind: "subtle sm", onclick: () => go("audit") })));
  },
};
function todoRow(tone, title, text, action) {
  return el("div", { class: "list-row" }, dot(tone), el("div", { class: "grow" }, el("div", { class: "title" }, title), el("div", { class: "small muted" }, text)), action);
}
function serviceSummary(calls) {
  if (!calls || !calls.length) return "로컬 작업";
  const by = {}; calls.forEach((c) => (by[c.service] = (by[c.service] || 0) + c.count));
  return Object.entries(by).map(([s, n]) => `${s} ${n}`).join(" · ");
}

/* ================= view: assets ================= */
const Assets = {
  mount(root) {
    const mode = el("select", { class: "select", "aria-label": "동기화 모드", onchange: (e) => (ui.syncMode = e.target.value) }, Object.entries(SYNC_MODES).map(([v, l]) => option(v, l, ui.syncMode)));
    const q = el("input", { class: "input search", type: "search", placeholder: "호스트 또는 CVE 검색", value: ui.q, "aria-label": "검색", oninput: (e) => { ui.q = e.target.value; this.updateGrid(); } });
    this.fStatus = el("select", { class: "select", "aria-label": "상태 필터", onchange: (e) => { ui.fStatus = e.target.value; this.updateGrid(); } },
      [["", "상태: 전체"], ["awaiting", "상태: 검증 대기"], ["unverified", "상태: 미검증"], ["pending_dns", "상태: DNS 검증 중"], ["verified", "상태: 검증됨"], ["excluded", "상태: 제외됨"], ["out_of_scope", "상태: 범위 밖"]].map(([v, l]) => option(v, l, ui.fStatus)));
    this.fOrigin = el("select", { class: "select", "aria-label": "출처 필터", onchange: (e) => { ui.fOrigin = e.target.value; this.updateGrid(); } },
      [["", "출처: 전체"], ["easm-high-risk", "출처: EASM 고위험"], ["easm-inventory", "출처: EASM 인벤토리"], ["manual", "출처: 수동 등록"]].map(([v, l]) => option(v, l, ui.fOrigin)));
    this.onlyHigh = el("input", { type: "checkbox", checked: ui.onlyHigh, onchange: (e) => { ui.onlyHigh = e.target.checked; this.updateGrid(); } });
    this.filterbar = el("div", { class: "filterbar" });
    this.grid = el("div", { class: "grid-wrap" });
    root.replaceChildren(
      pageHead("노출 자산", "허가 범위 안에서 EASM이 보고한 호스트의 소유권 검증과 모의침투 진행 상태를 관리합니다."),
      el("div", { class: "cmdbar" },
        el("span", { class: "lbl" }, "동기화"), mode,
        btn("미리보기", { icon: "eye", title: "저장하지 않고 결과만 확인", onclick: () => this.sync(true) }),
        btn("동기화", { kind: "primary", icon: "refresh", onclick: () => this.sync(false) }),
        el("span", { class: "sep" }),
        btn("수동 등록", { icon: "plus", onclick: openAddDialog }),
        btn("CSV 내보내기", { icon: "download", title: "미검증 호스트를 Approved targets 업로드용 CSV로 내려받기", onclick: exportCsv }),
        el("span", { class: "spacer" }), el("span", { class: "search-wrap" }, icon("search"), q)),
      this.filterbar, this.grid);
  },
  async sync(dry) {
    const r = await run(() => act("sync", { mode: ui.syncMode, dry_run: dry }, dry ? "EASM 조회" : "EASM 동기화"), null);
    if (r) openSyncDialog(r);
  },
  rows() {
    const q = ui.q.trim().toLowerCase();
    const rows = S.targets.filter((t) => {
      if (ui.fStatus === "awaiting" ? !(t.status === "unverified" || t.status === "pending_dns") : ui.fStatus && t.status !== ui.fStatus) return false;
      if (ui.fOrigin && !t.origins.includes(ui.fOrigin)) return false;
      if (ui.onlyHigh && !(t.high_risk_count > 0)) return false;
      if (q && !(t.hostname + " " + t.findings.map((f) => f.title).join(" ")).toLowerCase().includes(q)) return false;
      return true;
    });
    const { key, dir } = ui.sort;
    const val = { risk: (t) => t.high_risk_count, host: (t) => t.hostname, stage: (t) => progressOf(t).filled, seen: (t) => t.last_seen_at || "" }[key];
    rows.sort((a, b) => { const x = val(a), y = val(b); return (x < y ? -1 : x > y ? 1 : a.hostname.localeCompare(b.hostname)) * dir; });
    return rows;
  },
  update() { this.updateGrid(); },
  updateGrid() {
    const rows = this.rows();
    [...ui.selected].forEach((h) => { if (!S.targets.some((t) => t.hostname === h)) ui.selected.delete(h); });

    this.filterbar.replaceChildren();
    if (ui.selected.size) {
      const sel = [...ui.selected];
      this.filterbar.append(el("div", { class: "bulkbar" }, el("strong", {}, `${sel.length}개 선택됨`),
        btn("검증 처리", { kind: "sm", icon: "check", onclick: () => openVerifyDialog(sel) }),
        btn("삭제", { kind: "sm danger", icon: "trash", onclick: () => openDeleteDialog(sel) }),
        btn("선택 해제", { kind: "sm subtle", onclick: () => { ui.selected.clear(); this.updateGrid(); } })));
    } else {
      this.filterbar.append(this.fStatus, this.fOrigin, el("label", { class: "check" }, this.onlyHigh, "고위험만"),
        el("span", { class: "count" }, `${rows.length}개 표시 · 전체 ${S.targets.length}개`));
      this.fStatus.value = ui.fStatus; this.fOrigin.value = ui.fOrigin; this.onlyHigh.checked = ui.onlyHigh;
    }

    if (!rows.length) {
      this.grid.replaceChildren(S.targets.length ? emptyState("조건에 맞는 자산이 없습니다", "필터를 변경하거나 검색어를 지워 보세요.") : emptyState("추적 중인 자산이 없습니다", "EASM 동기화를 실행하거나 허가된 호스트를 수동 등록하세요.", btn("EASM 동기화", { kind: "primary", onclick: () => this.sync(false) })));
      return;
    }
    const allOn = rows.every((t) => ui.selected.has(t.hostname));
    const th = (label, key, extra) => el("th", { class: key ? "sortable" : "", "aria-sort": key && ui.sort.key === key ? (ui.sort.dir > 0 ? "ascending" : "descending") : null, onclick: key ? () => { ui.sort = { key, dir: ui.sort.key === key ? -ui.sort.dir : -1 }; this.updateGrid(); } : null },
      label, key && ui.sort.key === key ? (ui.sort.dir > 0 ? " ▲" : " ▼") : "");
    const head = el("tr", {}, el("th", { class: "col-check" }, el("input", { type: "checkbox", "aria-label": "전체 선택", checked: allOn, onchange: (e) => { rows.forEach((t) => (e.target.checked ? ui.selected.add(t.hostname) : ui.selected.delete(t.hostname))); this.updateGrid(); } })),
      th("호스트", "host"), th("EASM 위험도", "risk"), th("진행 단계", "stage"), th("상태"), th("출처"), th("최근 감지", "seen"), el("th", { class: "col-actions" }, "작업"));
    const body = rows.map((t) => {
      const p = progressOf(t), na = nextAction(t), cves = cvesOf(t), active = hostActive(t.hostname);
      const open = ui.flyout && ui.flyout.kind === "asset" && ui.flyout.id === t.hostname;
      return el("tr", { "aria-selected": open ? "true" : "false", onclick: (e) => { if (!e.target.closest("button, a, input, label")) openFlyout("asset", t.hostname); } },
        el("td", { class: "col-check" }, el("input", { type: "checkbox", "aria-label": t.hostname + " 선택", checked: ui.selected.has(t.hostname), onchange: (e) => { e.target.checked ? ui.selected.add(t.hostname) : ui.selected.delete(t.hostname); this.updateGrid(); } })),
        el("td", {}, el("div", { class: "host" }, t.hostname), cves.length ? el("div", { class: "sub" }, cves.slice(0, 2).map((c) => el("span", { class: "tag cve" }, c)), cves.length > 2 ? el("span", { class: "small faint" }, "+" + (cves.length - 2)) : null) : null),
        el("td", {}, sevCell(t)),
        el("td", {}, stepsBar(p), el("span", { class: "small muted" }, p.label)),
        el("td", {}, statusCell(t.status)),
        el("td", {}, originTags(t)),
        el("td", { class: "small" }, timeCell(t.last_seen_at)),
        el("td", { class: "col-actions" }, na ? btn(na.label, { kind: "sm " + (na.kind || ""), onclick: na.run }) : null, " ",
          btn("", { kind: "sm subtle danger", icon: "trash", title: active ? "진행 중인 세션이 있어 삭제할 수 없습니다" : "목록에서 삭제", disabled: active, onclick: () => openDeleteDialog([t.hostname]) })));
    });
    this.grid.replaceChildren(el("table", { class: "grid" }, el("thead", {}, head), el("tbody", {}, body)));
  },
};
async function exportCsv() {
  const r = await run(() => act("export_csv", { mark_pending: false }, "CSV 생성"), null);
  if (!r) return;
  if (!r.count) { toast("내보낼 미검증 호스트가 없습니다."); return; }
  const blob = new Blob([r.hosts.join("\r\n") + "\r\n"], { type: "text/csv" });
  const a = el("a", { href: URL.createObjectURL(blob), download: "approved_targets.csv" });
  document.body.append(a); a.click(); a.remove();
  toast(`${r.count}개 호스트를 approved_targets.csv로 내려받았습니다.\nDefender 포털 > Perception > Agents > Web App Pen Test Agent > Approved targets에 업로드하세요.`);
  openMarkPendingPrompt(r.hosts);
}
function openMarkPendingPrompt(hosts) {
  const dlg = openDialog({ title: "‘DNS 검증 중’으로 표시할까요?", body: el("div", {}, el("p", {}, `방금 내려받은 ${hosts.length}개 호스트를 포털에 등록하고 DNS 검증을 진행할 예정이라면 상태를 ‘DNS 검증 중’으로 표시해 두세요.`), el("p", { class: "muted small" }, "상태 표시만 바뀌며 포털에는 아무것도 전송되지 않습니다.")),
    footer: [btn("나중에", { onclick: () => dlg.close() }), btn("표시하기", { kind: "primary", onclick: async () => { dlg.close(); await run(() => act("export_csv", { mark_pending: true }, "상태 표시"), "상태를 표시했습니다."); } })] });
}

/* ================= view: sessions ================= */
const Sessions = {
  mount(root) {
    this.grid = el("div", { class: "grid-wrap" });
    this.count = el("span", { class: "count" });
    root.replaceChildren(
      pageHead("검증 세션", "Perception Web App Pen Test 세션의 진행 상태와 결과 리포트입니다."),
      el("div", { class: "cmdbar" },
        btn("진행 중 세션 확인", { icon: "refresh", onclick: () => run(() => act("poll", {}, "세션 상태 확인"), "상태를 갱신했습니다.") }),
        el("span", { class: "spacer" }),
        el("select", { class: "select", "aria-label": "상태 필터", onchange: (e) => { ui.sStatus = e.target.value; this.update(); } }, [["", "상태: 전체"], ["active", "진행 중"], ["waitingForInput", waitLabel()], ["succeeded", "완료"], ["failed", "실패"]].map(([v, l]) => option(v, l, ui.sStatus))),
        el("span", { class: "search-wrap" }, icon("search"), el("input", { class: "input search", type: "search", placeholder: "호스트 검색", value: ui.sq, oninput: (e) => { ui.sq = e.target.value; this.update(); } }))),
      this.grid);
  },
  update() {
    const q = ui.sq.trim().toLowerCase();
    const rows = S.sessions.filter((s) => {
      if (ui.sStatus === "active" ? !isActive(s) : ui.sStatus === "waitingForInput" ? s.status_detail !== "waitingForInput" : ui.sStatus && s.status !== ui.sStatus) return false;
      return !q || s.hostname.toLowerCase().includes(q);
    });
    if (!rows.length) { this.grid.replaceChildren(S.sessions.length ? emptyState("조건에 맞는 세션이 없습니다", "") : emptyState("시작된 세션이 없습니다", "검증이 끝난 자산에서 모의침투 세션을 시작하면 이곳에 표시됩니다.", btn("노출 자산 보기", { onclick: () => go("assets") }))); return; }
    this.grid.replaceChildren(el("table", { class: "grid" },
      el("thead", {}, el("tr", {}, ["호스트", "상태", "세션 ID", "시작", "최근 갱신", "결과", ""].map((h) => el("th", {}, h)))),
      el("tbody", {}, rows.map((s) => {
        const u = safeUrl(s.web_url);
        return el("tr", { "aria-selected": ui.flyout && ui.flyout.kind === "session" && ui.flyout.id === s.session_id ? "true" : "false", onclick: (e) => { if (!e.target.closest("button, a")) openFlyout("session", s.session_id); } },
          el("td", {}, el("div", { class: "host" }, s.hostname), el("div", { class: "small faint" }, s.playbook || "")),
          el("td", {}, sessionStatusCell(s)), el("td", { class: "mono small" }, s.session_id.slice(0, 8)),
          el("td", { class: "small" }, timeCell(s.created_at)), el("td", { class: "small" }, timeCell(s.updated_at)),
          el("td", {}, s.has_report ? el("span", { class: "status" }, dot("ok"), "리포트 있음") : el("span", { class: "faint" }, "—")),
          el("td", { class: "col-actions" }, u ? el("a", { class: "btn sm", href: u, target: "_blank", rel: "noopener noreferrer" }, icon("open"), el("span", {}, "포털")) : null));
      }))));
  },
};

/* ================= view: audit ================= */
const Audit = {
  mount(root) {
    this.grid = el("div", { class: "grid-wrap" });
    root.replaceChildren(
      pageHead("활동 로그", "이 콘솔에서 수행한 모든 동작과 호출한 외부 API · MCP 도구의 기록입니다. outputs\\audit.*.log에 저장됩니다."),
      el("div", { class: "cmdbar" },
        el("select", { class: "select", "aria-label": "동작 필터", onchange: (e) => { ui.aAction = e.target.value; this.update(); } }, [option("", "동작: 전체", ui.aAction), ...Object.entries(ACTION).map(([v, l]) => option(v, l, ui.aAction))]),
        el("label", { class: "check" }, el("input", { type: "checkbox", checked: ui.aFailed, onchange: (e) => { ui.aFailed = e.target.checked; this.update(); } }), "실패만"),
        el("span", { class: "spacer" }), el("span", { class: "small muted" }, "최근 200건")),
      this.grid);
  },
  update() {
    const rows = S.audit.filter((a) => (!ui.aAction || a.action === ui.aAction) && (!ui.aFailed || !a.ok));
    if (!rows.length) { this.grid.replaceChildren(emptyState("기록이 없습니다", "")); return; }
    const body = [];
    rows.forEach((a, i) => {
      const key = a.ts + a.action + i, open = ui.expanded.has(key);
      body.push(el("tr", { onclick: () => { open ? ui.expanded.delete(key) : ui.expanded.add(key); this.update(); } },
        el("td", { class: "small" }, timeCell(a.ts)), el("td", {}, ACTION[a.action] || a.action),
        el("td", { class: "small" }, a.params.hostname || a.params.host || (a.params.mode ? "모드: " + (SYNC_MODES[a.params.mode] || a.params.mode) : "")),
        el("td", { class: "small muted" }, serviceSummary(a.calls)),
        el("td", {}, el("span", { class: "status" }, dot(a.ok ? "ok" : "bad"), a.ok ? "성공" : "실패")),
        el("td", { class: "faint" }, open ? "▾" : "▸")));
      if (open) body.push(el("tr", { class: "audit-detail" }, el("td", { colspan: 6 }, a.detail ? el("div", { class: "note" }, a.detail) : null, callList(a.calls))));
    });
    this.grid.replaceChildren(el("table", { class: "grid" }, el("thead", {}, el("tr", {}, ["시각", "동작", "대상", "외부 호출", "결과", ""].map((h) => el("th", {}, h)))), el("tbody", {}, body)));
  },
};
function callList(calls) {
  if (!calls || !calls.length) return el("div", { class: "small muted" }, "외부 호출 없는 로컬 작업입니다.");
  return el("div", {}, calls.map((c) => el("div", { class: "call" },
    el("div", {}, el("span", { class: "tag " + (SVC_CLASS[c.service] || "") }, c.service)),
    el("div", {}, el("span", { class: "name" }, c.name), c.count > 1 ? el("span", { class: "muted" }, " ×" + c.count) : null,
      el("span", { class: c.ok ? "muted" : "sev high" }, c.status ? "  " + c.status : ""), c.ms ? el("span", { class: "faint" }, "  " + Math.round(c.ms) + " ms") : null,
      [c.target, c.detail].filter(Boolean).length ? el("div", { class: "detail" }, [c.target, c.detail].filter(Boolean).join(" · ")) : null))));
}

/* ================= view: connections & policy ================= */
const Connections = {
  mount(root) {
    this.body = el("div", { class: "col" });
    root.replaceChildren(pageHead("연결 및 정책", "연동 상태와 이 콘솔이 강제하는 안전 장치입니다.", btn("연결 확인", { kind: "primary", icon: "refresh", onclick: () => run(() => act("check", {}, "연결 확인"), "연결을 확인했습니다.") })), this.body);
  },
  update() {
    const c = S.config, k = S.last_check;
    const kv = (rows) => el("dl", { class: "kv" }, rows.map(([a, b]) => [el("dt", {}, a), el("dd", {}, b)]));
    const unknown = el("span", { class: "muted" }, "연결 확인 전");
    const ready = k && k.perception.setup_status === "ready";
    this.body.replaceChildren(
      panel("Microsoft Defender EASM", kv([["워크스페이스", `${c.easm_workspace} (${c.easm_region})`], ["확정 호스트", k ? String(k.easm.confirmed_hosts) : unknown], ["고위험 인사이트", k ? `${k.easm.high_severity_metrics}개` : unknown], ["마지막 확인", k ? timeCell(k.checked_at) : unknown]]), null, true),
      panel("Microsoft Perception MCP", kv([["서버", k ? `${k.perception.server.title} ${k.perception.server.version}` : unknown], ["테넌트", el("span", { class: "mono small" }, c.perception_tenant || "—")], ["플레이북", `${c.playbook}`], ["에이전트 상태", k ? el("span", { class: "status" }, dot(ready ? "ok" : "bad"), k.perception.setup_status) : unknown], ["입력 항목", k ? el("span", { class: "sub" }, k.perception.input_keys.map((i) => el("span", { class: "tag mono" }, i))) : unknown]]), null, true),
      panel("허가 범위 및 안전 장치", el("div", {},
        kv([["허가된 도메인", c.authorized_domains.length ? el("span", { class: "chiplist" }, c.authorized_domains.map((d) => el("span", { class: "tag mono" }, d))) : el("span", { class: "muted" }, "비어 있음 — 모든 호스트가 범위 밖으로 분류됩니다")], ["승인 모드", el("span", {}, el("span", { class: "tag" }, APPROVAL_LABEL[c.action_approval] || c.action_approval), el("span", { class: "muted small" }, "  변경 불가 (설정 파일)"))]]),
        el("ul", { class: "muted" }, [
          "허가 범위 밖 호스트는 등록·검증·세션 시작이 모두 차단됩니다.",
          "세션은 호스트 단위로만 시작하며, 호스트명을 직접 입력해 확인해야 합니다.",
          "같은 호스트에 진행 중인 세션이 있으면 새로 시작할 수 없습니다.",
          "소유권 검증은 Defender 포털의 Approved targets에서 수행합니다. 이 콘솔은 확인 결과만 반영합니다.",
          isAuto() ? "자동 모드: 테스트 계획이 자동 승인되어 세션이 시작되면 바로 능동 테스트가 진행됩니다. 대상 승인(DNS 소유권 검증)은 Perception이 계속 강제합니다." : "테스트 계획 승인은 포털에서만 가능하며 이 콘솔은 대신 승인하지 않습니다.",
          "토큰과 요청 본문은 기록하지 않고, 호출한 API · MCP 도구만 활동 로그에 남깁니다."].map((t) => el("li", {}, t)))), null, true));
  },
};

/* ================= flyout ================= */
function openFlyout(kind, id, tab) { ui.flyout = { kind, id, tab: tab || "overview" }; renderFlyout(); updateView(); }
function closeFlyout() { ui.flyout = null; renderFlyout(); updateView(); }
function tabBar(tabs) {
  return el("div", { class: "tabs", role: "tablist" }, tabs.map(([id, label]) => el("button", { type: "button", role: "tab", class: "tab", "aria-selected": ui.flyout.tab === id ? "true" : "false", onclick: () => { ui.flyout.tab = id; renderFlyout(); } }, label)));
}
function flyHead(title, meta, actions, tabs) {
  return el("div", { class: "fly-head" }, el("div", { class: "fly-title" }, el("h2", {}, title), btn("", { kind: "subtle", icon: "close", title: "닫기 (Esc)", onclick: closeFlyout })),
    el("div", { class: "fly-meta" }, meta), actions && actions.length ? el("div", { class: "fly-actions" }, actions) : null, tabBar(tabs));
}
function renderFlyout() {
  const f = $("flyout"); const fl = ui.flyout;
  if (!fl || !S) { f.hidden = true; f.replaceChildren(); return; }
  f.hidden = false;
  if (fl.kind === "asset") {
    const t = S.targets.find((x) => x.hostname === fl.id);
    if (!t) { ui.flyout = null; f.hidden = true; return; }
    const na = nextAction(t), active = hostActive(t.hostname);
    f.replaceChildren(
      flyHead(t.hostname, [statusCell(t.status), sevCell(t)], [na ? btn(na.label, { kind: na.kind || "", onclick: na.run }) : null, btn("삭제", { kind: "danger", icon: "trash", disabled: active, onclick: () => openDeleteDialog([t.hostname]) })], [["overview", "개요"], ["findings", `취약점 (${t.findings.length})`], ["sessions", `세션 (${sessionsOf(t.hostname).length})`], ["activity", "활동"]]),
      el("div", { class: "fly-body" }, assetTab(t, fl.tab)));
  } else {
    const s = S.sessions.find((x) => x.session_id === fl.id);
    if (!s) { ui.flyout = null; f.hidden = true; return; }
    const u = safeUrl(s.web_url);
    f.replaceChildren(
      flyHead(s.hostname, [sessionStatusCell(s), el("span", { class: "mono small" }, s.session_id.slice(0, 8))], [u ? el("a", { class: "btn" + (s.status_detail === "waitingForInput" ? " primary" : ""), href: u, target: "_blank", rel: "noopener noreferrer" }, icon("open"), el("span", {}, s.status_detail === "waitingForInput" ? (isAuto() ? "포털에서 확인" : "포털에서 승인") : "포털에서 열기")) : null, isActive(s) ? btn("상태 확인", { icon: "refresh", onclick: () => run(() => act("poll", { session_id: s.session_id }, "상태 확인"), "상태를 갱신했습니다.") }) : null], [["overview", "개요"], ["report", "결과"], ["activity", "활동"]]),
      el("div", { class: "fly-body" }, sessionTab(s, fl.tab)));
  }
}
function assetTab(t, tab) {
  if (tab === "findings") {
    if (!t.findings.length) return emptyState("EASM 인사이트가 없습니다", "이 호스트에는 High Severity 인사이트가 보고되지 않았습니다.");
    return el("div", {}, t.findings.map((f) => el("div", { class: "finding" },
      el("div", {}, (f.title.match(CVE_RE) || []).map((c) => [el("span", { class: "tag cve" }, c), " "]), /^\[Potential\]/i.test(f.title) ? el("span", { class: "tag potential", title: "소프트웨어는 감지됐지만 취약 버전 여부는 확정되지 않았습니다" }, "Potential") : null),
      el("div", { class: "title" }, f.title.replace(/^\[Potential\]\s*/i, "")),
      el("div", { class: "assets small muted" }, f.assets.map((a) => el("span", { class: "mono" }, a)), f.asset_count > f.assets.length ? el("span", {}, `외 ${f.asset_count - f.assets.length}건`) : null))));
  }
  if (tab === "sessions") {
    const ss = sessionsOf(t.hostname);
    return ss.length ? el("div", {}, ss.map((s) => el("div", { class: "list-row" }, el("div", { class: "grow" }, sessionStatusCell(s), el("div", { class: "small faint" }, fmtFull(s.created_at))), btn("열기", { kind: "sm", onclick: () => openFlyout("session", s.session_id) })))) : emptyState("세션이 없습니다", "검증이 끝나면 이 자산에서 모의침투 세션을 시작할 수 있습니다.");
  }
  if (tab === "activity") return activityList(t.hostname);
  const p = progressOf(t);
  const step = (label, state, text) => el("li", {}, el("span", { class: "tl-mark " + state }), el("div", {}, el("div", { class: state === "todo" ? "muted" : "" }, label), text ? el("div", { class: "small muted" }, text) : null));
  const f = p.filled, live = p.live;
  const st = (n) => (f >= n + 1 ? "done" : f === n ? (live ? "live" : "todo") : "todo");
  return el("div", {},
    el("div", { class: "section-title" }, "속성"),
    el("dl", { class: "kv" },
      el("dt", {}, "상태"), el("dd", {}, statusCell(t.status)), el("dt", {}, "EASM 위험도"), el("dd", {}, t.high_risk_count > 0 ? `High Severity 인사이트 ${t.high_risk_count}건` : "High Severity 인사이트 없음"),
      el("dt", {}, "출처"), el("dd", {}, originTags(t)), el("dt", {}, "허가 범위"), el("dd", {}, t.status === "out_of_scope" ? "범위 밖" : "범위 내"),
      el("dt", {}, "첫 감지"), el("dd", {}, timeCell(t.first_seen_at)), el("dt", {}, "최근 감지"), el("dd", {}, timeCell(t.last_seen_at)),
      t.verified_at ? [el("dt", {}, "검증 처리"), el("dd", {}, timeCell(t.verified_at))] : null,
      t.notes ? [el("dt", {}, "메모"), el("dd", {}, t.notes)] : null),
    t.status === "out_of_scope" || t.status === "excluded" ? null : [
      el("div", { class: "section-title" }, "진행 절차"),
      el("ol", { class: "timeline" },
        step("EASM 발견 및 허가 범위 확인", "done", ""),
        step("Approved targets 등록", f >= 3 || t.status === "pending_dns" ? "done" : "todo", "CSV 내보내기 후 포털에서 업로드합니다."),
        step("DNS TXT 게시 및 포털 Verify", f >= 3 ? "done" : t.status === "pending_dns" ? "live" : "todo", `_msft-verify.${t.hostname} 에 TXT 레코드를 게시합니다.`),
        step("검증 완료 처리 (이 콘솔)", f >= 3 ? "done" : "todo", "포털에서 Verified를 확인한 뒤 반영합니다."),
        step(isAuto() ? "모의침투 세션 시작 (계획 자동 승인)" : "모의침투 세션 시작 및 계획 승인", f >= 4 ? "done" : f === 3 && live ? "live" : "todo", isAuto() ? "자동 모드라 계획 승인 없이 능동 테스트가 진행됩니다." : "승인 모드가 required이면 포털에서 테스트 계획을 승인해야 합니다."),
        step("결과 검토", f >= 5 ? "done" : "todo", ""))]);
}
function sessionTab(s, tab) {
  if (tab === "report") return reportTab(s);
  if (tab === "activity") return activityList(s.hostname);
  const u = safeUrl(s.web_url);
  return el("div", {},
    s.status_detail === "waitingForInput" ? el("div", { class: "callout warn" }, icon("warn"), el("div", { class: "grow" }, el("strong", {}, isAuto() ? "에이전트가 입력을 기다리고 있습니다." : "테스트 계획 승인이 필요합니다."), el("div", { class: "small muted" }, isAuto() ? "자동 모드로 진행 중이지만 에이전트가 추가 입력이나 확인을 요청했습니다. 포털에서 요청 내용을 확인하세요." : "에이전트가 탐색을 마치고 테스트 계획을 제안했습니다. 범위와 계정, 테스트 범주가 승인된 내용과 일치하는지 확인한 뒤 포털에서 승인하세요."))) : null,
    el("dl", { class: "kv" }, el("dt", {}, "호스트"), el("dd", {}, s.hostname), el("dt", {}, "상태"), el("dd", {}, sessionStatusCell(s)), el("dt", {}, "세부 상태"), el("dd", {}, detailLabel(s.status_detail)),
      el("dt", {}, "플레이북"), el("dd", {}, s.playbook || "—"), el("dt", {}, "세션 ID"), el("dd", { class: "mono small" }, s.session_id), el("dt", {}, "시작"), el("dd", {}, timeCell(s.created_at)), el("dt", {}, "최근 갱신"), el("dd", {}, timeCell(s.updated_at)),
      el("dt", {}, "포털"), el("dd", {}, u ? el("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, "Defender 포털에서 열기") : "—")));
}
function activityList(host) {
  const rows = S.audit.filter((a) => (a.params.hostname || a.params.host) === host);
  if (!rows.length) return emptyState("이 자산에 대한 활동이 없습니다", "");
  return el("div", {}, rows.map((a) => el("div", { class: "act-item" },
    el("div", {}, el("span", { class: "status" }, dot(a.ok ? "ok" : "bad"), ACTION[a.action] || a.action), el("span", { class: "small faint", title: fmtFull(a.ts) }, "  " + fmtDT(a.ts))),
    a.detail ? el("div", { class: "small muted" }, a.detail) : null, callList(a.calls))));
}
function reportTab(s) {
  const wrap = el("div", {});
  if (!s.has_report) { wrap.append(emptyState("저장된 결과가 없습니다", s.status === "succeeded" ? "‘상태 확인’으로 결과를 다시 가져오세요." : "세션이 완료되면 요약과 리포트가 저장됩니다.")); return wrap; }
  const view = el("div", {}, el("div", { class: "muted" }, "불러오는 중…"));
  const bar = el("div", { class: "filebar" });
  wrap.append(bar, view);
  const show = async (name) => {
    bar.querySelectorAll("button").forEach((b) => b.classList.toggle("primary", b.dataset.file === name));
    try {
      const r = await http("/api/report?session_id=" + encodeURIComponent(s.session_id) + "&file=" + encodeURIComponent(name));
      view.replaceChildren(/\.md$/i.test(name) ? renderMarkdown(r.content) : el("pre", { class: "plain" }, r.content));
    } catch (e) { view.replaceChildren(el("div", { class: "note" }, e.message)); }
  };
  (async () => {
    try {
      const files = (await http("/api/report?session_id=" + encodeURIComponent(s.session_id))).files;
      if (!files.length) { view.replaceChildren(emptyState("저장된 파일이 없습니다", "")); return; }
      files.forEach((f) => { const b = btn(f, { kind: "sm", onclick: () => show(f) }); b.dataset.file = f; bar.append(b); });
      show(files.includes("summary.md") ? "summary.md" : files[0]);
    } catch (e) { view.replaceChildren(el("div", { class: "note" }, e.message)); }
  })();
  return wrap;
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ui.flyout && !document.querySelector("dialog[open]")) closeFlyout(); });

/* ================= dialogs ================= */
function openDialog({ title, body, footer, wide }) {
  const dlg = el("dialog", { class: "dlg" + (wide ? " wide" : "") },
    el("div", { class: "dlg-head" }, el("h3", {}, title), btn("", { kind: "subtle", icon: "close", title: "닫기", onclick: () => dlg.close() })),
    el("div", { class: "dlg-body" }, body), footer ? el("div", { class: "dlg-foot" }, footer) : null);
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg); dlg.showModal();
  return dlg;
}
function hostList(hosts) { return el("div", { class: "hostlist" }, hosts.map((h) => el("div", { class: "mono small" }, h))); }
async function batch(action, hosts, extra, label) {
  const ok = [], fail = [];
  for (const h of hosts) { try { await act(action, { hostname: h, ...extra }, label); ok.push(h); } catch (e) { fail.push(`${h}: ${e.message}`); } }
  return { ok, fail };
}
function summarize(verb, { ok, fail }) {
  if (fail.length) toast(`${verb}: ${ok.length}개 성공, ${fail.length}개 실패\n` + fail.slice(0, 3).join("\n"), true);
  else toast(`${ok.length}개 호스트를 ${verb}했습니다.`);
}

function openAddDialog() {
  const host = el("input", { class: "input", type: "text", placeholder: "shop.example.com", autocomplete: "off", "aria-label": "호스트명" });
  const notes = el("input", { class: "input", type: "text", placeholder: "승인 근거, 티켓 번호 등", autocomplete: "off", "aria-label": "승인 근거" });
  const err = el("div", { class: "err" });
  const submit = async () => {
    try { await act("add_target", { hostname: host.value, notes: notes.value }, "등록"); dlg.close(); toast("자산을 등록했습니다."); await refresh(); }
    catch (e) { err.textContent = e.message; }
  };
  host.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); });
  const dlg = openDialog({ title: "자산 수동 등록",
    body: el("div", {}, el("div", { class: "field" }, el("label", { class: "lbl" }, "호스트명"), host), el("div", { class: "field" }, el("label", { class: "lbl" }, "승인 근거 (선택)"), notes),
      el("div", { class: "small muted" }, "허가된 도메인"), el("div", { class: "chiplist" }, S.config.authorized_domains.length ? S.config.authorized_domains.map((d) => el("span", { class: "tag mono" }, d)) : el("span", { class: "muted small" }, "없음")),
      el("div", { class: "small muted" }, "허가 범위 밖 호스트는 등록되지 않습니다."), err),
    footer: [btn("취소", { onclick: () => dlg.close() }), btn("등록", { kind: "primary", onclick: submit })] });
  host.focus();
}
function openVerifyDialog(hosts) {
  const portal = el("input", { type: "checkbox" }), dns = el("input", { type: "checkbox" });
  const err = el("div", { class: "err" });
  const ok = btn("검증됨으로 변경", { kind: "primary", disabled: true, onclick: async () => {
    ok.disabled = true;
    const r = await batch("verify_target", hosts, { portal_confirmed: true, check_dns: dns.checked }, "검증 처리");
    if (r.fail.length && !r.ok.length) { err.textContent = r.fail[0]; ok.disabled = false; await refresh(); return; }
    dlg.close(); summarize("검증 처리", r); ui.selected.clear(); await refresh();
  } });
  portal.addEventListener("change", () => (ok.disabled = !portal.checked));
  const dlg = openDialog({ title: hosts.length > 1 ? `${hosts.length}개 호스트 검증 처리` : "검증 처리", body: el("div", {},
    hostList(hosts), el("p", { class: "muted" }, "Perception 포털의 Approved targets 상태는 API로 조회할 수 없어서, 직접 확인한 결과를 반영합니다."),
    el("div", { class: "field" }, el("label", { class: "check" }, portal, el("span", {}, "Defender 포털 Approved targets에서 위 호스트가 ", el("strong", {}, "Verified"), "임을 확인했습니다."))),
    el("div", { class: "field" }, el("label", { class: "check" }, dns, el("span", {}, "DNS TXT(_msft-verify) 레코드도 함께 확인"))), err),
    footer: [btn("취소", { onclick: () => dlg.close() }), ok] });
}
function openDeleteDialog(hosts) {
  const ts = hosts.map((h) => S.targets.find((t) => t.hostname === h)).filter(Boolean);
  const verified = ts.filter((t) => t.status === "verified").length;
  const manualOnly = ts.filter((t) => !t.origins.some((o) => o.startsWith("easm-"))).length;
  const info = el("div", {}, el("p", {}, "목록에서 삭제합니다. 세션 기록은 유지됩니다."),
    el("p", { class: "muted" }, "EASM이 계속 보고하는 호스트는 다음 동기화 때 ‘미검증’ 상태로 다시 등록됩니다."),
    verified ? el("div", { class: "note" }, `${verified}개는 ‘검증됨’ 상태입니다. 삭제하면 검증 상태가 사라지고, 다시 등록되면 검증 처리를 다시 해야 합니다.`) : null,
    manualOnly ? el("div", { class: "note" }, `${manualOnly}개는 EASM 출처가 없는 수동 등록 호스트라서 동기화로 다시 생기지 않습니다.`) : null);
  const err = el("div", { class: "err" });
  const dlg = openDialog({ title: hosts.length > 1 ? `${hosts.length}개 자산 삭제` : "자산 삭제", body: el("div", {}, hostList(hosts), info, err),
    footer: [btn("취소", { onclick: () => dlg.close() }), btn("삭제", { kind: "primary danger", icon: "trash", onclick: async () => {
      const r = await batch("delete_target", hosts, {}, "삭제");
      if (r.fail.length && !r.ok.length) { err.textContent = r.fail[0]; await refresh(); return; }
      dlg.close(); ui.selected.clear(); if (ui.flyout && ui.flyout.kind === "asset" && hosts.includes(ui.flyout.id)) ui.flyout = null;
      summarize("삭제", r); await refresh();
    } })] });
}
async function openStartDialog(host) {
  const plan = el("dl", { class: "kv" }, el("dt", {}, "호스트"), el("dd", {}, host), el("dt", {}, "계획"), el("dd", { class: "muted" }, "불러오는 중…"));
  const input = el("input", { class: "input", type: "text", autocomplete: "off", "aria-label": "호스트명 확인" });
  const err = el("div", { class: "err" });
  let ready = false;
  const go_ = btn("세션 시작", { kind: "primary", disabled: true, onclick: async () => {
    go_.disabled = true;
    try {
      const r = await act("start_run", { hostname: host, confirm_host: input.value }, "세션 시작");
      dlg.close();
      if (r.errors && r.errors.length) toast(r.errors[0].error, true); else toast(isAuto() ? "세션을 시작했습니다. 자동 모드라 계획 승인 없이 능동 테스트가 진행됩니다." : "세션을 시작했습니다. 포털에서 테스트 계획을 승인해야 진행됩니다.");
      await refresh();
      const s = S.sessions.find((x) => x.hostname === host && isActive(x)); if (s) { go("sessions"); openFlyout("session", s.session_id); }
    } catch (e) { err.textContent = e.message; go_.disabled = false; }
  } });
  input.addEventListener("input", () => (go_.disabled = !(ready && input.value.trim().toLowerCase() === host)));
  const dlg = openDialog({ title: "모의침투 세션 시작", body: el("div", {}, plan,
    el("div", { class: "note" }, isAuto() ? "자동 모드입니다. 시작하면 테스트 계획이 자동 승인되어 이 호스트로 바로 실제 테스트 트래픽이 발생합니다. 승인된 테스트 기간, 애플리케이션 모니터링, 중단 절차가 준비됐는지 확인하세요." : "시작하면 이 호스트로 실제 테스트 트래픽이 발생할 수 있습니다. 승인된 테스트 기간, 애플리케이션 모니터링, 중단 절차가 준비됐는지 확인하세요. 세션이 시작된 뒤에도 포털에서 테스트 계획을 승인해야 능동 테스트가 진행됩니다."),
    el("div", { class: "field" }, el("label", { class: "lbl" }, "확인을 위해 호스트명을 그대로 입력하세요"), input), err),
    footer: [btn("취소", { onclick: () => dlg.close() }), go_] });
  try {
    const r = await act("plan_run", { hostname: host }, "계획 확인");
    const p = r.planned[0];
    if (!p) { plan.replaceChildren(el("dt", {}, "호스트"), el("dd", {}, host), el("dt", {}, "상태"), el("dd", {}, r.reason || "실행할 수 없습니다.")); return; }
    plan.replaceChildren(el("dt", {}, "호스트"), el("dd", {}, p.hostname), el("dt", {}, "플레이북"), el("dd", {}, `${p.playbook_name} (${p.setup_status})`),
      el("dt", {}, "테스트 범주"), el("dd", {}, p.attack_categories.join(", ")), el("dt", {}, "승인 모드"), el("dd", {}, APPROVAL_LABEL[p.action_approval] || p.action_approval), el("dt", {}, "제외 경로"), el("dd", {}, p.exclusions.length ? p.exclusions.join(", ") : "없음"));
    ready = p.setup_status === "ready";
    if (!ready) err.textContent = "플레이북이 ready 상태가 아니어서 시작할 수 없습니다.";
  } catch (e) { err.textContent = e.message; }
}
function openSyncDialog(r) {
  const parts = [];
  if (r.stats.high_risk) parts.push(["EASM 고위험", `${r.stats.high_risk.unique_high_risk_hosts}개`]);
  if (r.stats.inventory) parts.push(["인벤토리 (허가 범위 내)", `${r.stats.inventory.in_scope_hosts}개` + (r.stats.inventory.skipped_out_of_scope ? ` · 범위 밖 ${r.stats.inventory.skipped_out_of_scope}개는 저장하지 않음` : "")]);
  parts.push(["신규 / 기존", `${r.stats.new_hosts}개 / ${r.stats.already_tracked}개`]);
  const rows = r.hosts.length ? el("div", { class: "grid-wrap" }, el("table", { class: "grid" }, el("thead", {}, el("tr", {}, ["호스트", "구분", "상태", "출처"].map((h) => el("th", {}, h)))),
    el("tbody", {}, r.hosts.slice(0, 200).map((h) => el("tr", {}, el("td", {}, el("span", { class: "host" }, h.hostname)), el("td", {}, h.new ? el("span", { class: "tag potential" }, "신규") : el("span", { class: "tag" }, "기존")), el("td", {}, statusCell(h.status)), el("td", {}, h.origins.map((o) => el("span", { class: "tag" }, ORIGIN[o] || o)))))))) : el("div", { class: "muted" }, "가져올 호스트가 없습니다.");
  const dlg = openDialog({ wide: true, title: r.dry_run ? "동기화 미리보기 (저장하지 않음)" : "동기화 완료",
    body: el("div", {}, el("dl", { class: "kv" }, el("dt", {}, "모드"), el("dd", {}, SYNC_MODES[r.mode] || r.mode), parts.map(([a, b]) => [el("dt", {}, a), el("dd", {}, b)])),
      r.warnings.length ? el("div", { class: "note" }, r.warnings.join(" ")) : null, el("div", { class: "section-title" }, r.hosts.length > 200 || r.hosts_truncated ? "호스트 (상위 200개)" : "호스트"), rows),
    footer: r.dry_run ? [btn("닫기", { onclick: () => dlg.close() }), btn("이 모드로 동기화", { kind: "primary", onclick: () => { dlg.close(); Assets.sync(false); } })] : [btn("닫기", { kind: "primary", onclick: () => dlg.close() })] });
}

/* ================= router / boot ================= */
const REGISTRY = { overview: Overview, assets: Assets, sessions: Sessions, audit: Audit, connections: Connections };
let mountedView = null;
function mountView() { if (!S) return; REGISTRY[ui.view].mount($("view")); mountedView = ui.view; REGISTRY[ui.view].update(); renderNav(); }
function updateView() { if (!S || mountedView !== ui.view) return; REGISTRY[ui.view].update(); }
function renderAll() { renderTop(); renderMsgbar(); renderNav(); updateView(); renderFlyout(); }
window.addEventListener("hashchange", () => { const v = location.hash.replace("#/", ""); if (REGISTRY[v] && v !== ui.view) { ui.view = v; mountView(); } });

(async () => {
  const v = location.hash.replace("#/", ""); if (REGISTRY[v]) ui.view = v;
  try { await refresh(); mountView(); } catch (e) { toast(e.message, true); return; }
  run(() => act("check", {}, "연결 확인"), null);
  setInterval(async () => {
    if (busy || !S) return;
    if (S.sessions.some(isActive)) { try { await act("poll", {}, "세션 상태 확인"); } catch (e) { toast(e.message, true); } }
    refresh().catch(() => {});
  }, 30000);
})();
