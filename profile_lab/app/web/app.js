"use strict";

const main = document.getElementById("content");
const backButton = document.getElementById("back");
const mode = document.getElementById("mode");
const native = typeof window.ProfileLabNative !== "undefined";
const defaults = { server: native ? "" : location.origin, key: "", enabled: !native };
const families = {
  M0: ["GPT 基线", "在相同的公开入口、导航规则和预算下寻找证据。"],
  M1: ["原方案完整实现", "用互动和缺失证据选来源，核对共同经历与人物归属。"],
  M2: ["残差优化", "保存从真实诊断出发的候选，保留父版本和运行记录。"],
};
const fields = {
  age: "年龄", education: "最高学历", sex: "性别", occupation: "职业",
  relationship_status: "关系状态", location: "常住城市", place_of_birth: "出生地",
  income: "收入", interests: "兴趣爱好", interest: "兴趣爱好",
};
const labels = {
  queued: "排队中", pending: "等候中", running: "运行中", cancelling: "取消中",
  completed: "已完成", complete: "已完成", succeeded: "已完成", failed: "失败",
  cancelled: "已取消", canceled: "已取消", verified: "有据",
  supported: "有据", confirmed: "有据", inferred: "已推断", uncertain: "待核实",
  unverified: "待核实", pending_review: "待核实", corrected: "已更正", unknown: "未知",
  abstain: "暂不作答", occurred: "已发生", planned: "计划", invited: "邀请",
  attended: "到场", absent: "未到场", organizer: "组织者", subject: "参与者",
  start: "启动", prepare: "准备", navigation: "浏览公开页面", inference: "核对证据",
  validate: "核验结果", done: "完成", cache: "读取缓存",
  cached: "缓存命中", replay: "离线回放", live: "实时运行",
  recommended: "推荐", historical: "历史", development: "开发", experimental: "实验中",
  requires_weights: "等待训练权重", custom_development: "自定义开发版",
  blocked: "受阻", reading: "读取公开材料", synthesis: "归纳证据",
  demo: "演示", dev: "开发", public_test: "公开评测", history: "历史",
};

function read(name, fallback) {
  try {
    return JSON.parse(localStorage.getItem("profileLab." + name)) ?? fallback;
  } catch {
    return fallback;
  }
}

function write(name, value) {
  try {
    localStorage.setItem("profileLab." + name, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

const state = {
  config: read("config", defaults),
  observed: read("observed", {}),
  history: read("history", []),
  pending: read("pending", {}),
  replays: new Map(),
  restoredGraph: null,
  offlineGraph: null,
  graph: null,
  catalogs: [],
  methods: [],
  health: null,
  connectivity: "",
  route: "/",
  advances: {},
  jobConnection: "",
};

const nativeRequests = new Map();
let nextRequest = 0;
let pollTimer = null;
let toastTimer = null;
let connectionRevision = 0;
let submitting = false;
let lastRoute = "";

window.profileLabChunk = function (id, part) {
  nativeRequests.get(id)?.parts.push(part);
};

window.profileLabReceive = function (id, status, body) {
  const request = nativeRequests.get(id);
  if (!request) return;
  nativeRequests.delete(id);
  request.resolve({ status, body: request.parts.join("") + body });
};

const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[c]);
const encoded = value => encodeURIComponent(String(value ?? "")).replace(/'/g, "%27");
const present = value => value !== null && value !== undefined && value !== "";
const list = value => Array.isArray(value) ? value : [];
const label = value => labels[value] ?? value ?? "待核实";
const copyText = value => typeof value === "object" && value !== null ? JSON.stringify(value) : String(value ?? "");
const pill = (value, extra = "") => `<span class="badge ${extra}">${esc(value)}</span>`;
const nav = (route, html, css = "") => `<a class="${css}" href="#${esc(route)}" data-nav="${esc(route)}">${html}</a>`;
const button = (action, text, id = "", css = "") => `<button type="button" class="button ${css}" data-action="${action}" data-id="${esc(id)}">${esc(text)}</button>`;
const card = (html, css = "") => `<div class="surface ${css}">${html}</div>`;
const msg = (text, css = "") => card(`<p>${esc(text)}</p>`, "status-box " + css);
const title = (heading, sub = "") => `<header class="title-block"><h1>${esc(heading)}</h1>${sub ? `<p class="muted">${esc(sub)}</p>` : ""}</header>`;
const section = (heading, html, note = "") => `<section class="section"><div class="section-title"><h2>${esc(heading)}</h2>${note ? `<small>${esc(note)}</small>` : ""}</div>${html}</section>`;
const userRoute = id => "/user/" + encoded(id) + (usesDemoData() ? "?data=demo" : "");
const jobRoute = id => "/run/" + encoded(id);
const postRoute = (id, options = {}) => {
  const data = usesDemoData() ? { data: "demo", ...options } : options;
  const query = new URLSearchParams(Object.entries(data).filter(([, value]) => present(value)));
  return "/post/" + encoded(id) + (query.size || query.toString() ? "?" + query : "");
};
const activeJob = job => ["pending", "queued", "running", "cancelling"].includes(job?.status);
const routeFromUrl = () => location.hash.startsWith("#/") ? location.hash.slice(1) : "/";

function date(value) {
  if (!present(value)) return "时间未知";
  const source = String(value);
  if (/^\d{4}(-\d\d){0,2}$/.test(source)) return source;
  const parsed = new Date(source);
  if (Number.isNaN(parsed.getTime())) return source;
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  }).format(parsed);
}

function footerTime(value) {
  return `<time datetime="${esc(value)}">${esc(date(value))}</time>`;
}

function errorText(error) {
  if (typeof error === "string") return error;
  return error?.message ?? error?.detail ?? error?.error ?? "连接失败";
}

async function api(path, options = {}, config = state.config) {
  if (!config.enabled || !config.server) throw new Error("请先连接实验后端");
  const method = options.method ?? "GET";
  const body = options.body ? JSON.stringify(options.body) : "";
  let reply;
  if (native) {
    reply = await new Promise(resolve => {
      const id = ++nextRequest;
      nativeRequests.set(id, { resolve, parts: [] });
      window.ProfileLabNative.request(id, config.server, path, method, body, config.key ?? "");
    });
  } else {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 13000);
    const headers = { Accept: "application/json" };
    if (options.body) headers["Content-Type"] = "application/json";
    if (config.key) headers["X-Lab-Key"] = config.key;
    try {
      const response = await fetch(config.server + path, {
        method, headers, body: body || undefined, signal: controller.signal, redirect: "error",
      });
      reply = { status: response.status, body: await response.text() };
    } finally {
      clearTimeout(timeout);
    }
  }
  let value;
  try {
    value = JSON.parse(reply.body);
  } catch {
    const error = new Error(reply.status ? "后端没有返回 JSON（HTTP " + reply.status + "）" : reply.body || "连接后端失败");
    error.status = reply.status;
    throw error;
  }
  if (reply.status < 200 || reply.status >= 300) {
    const error = new Error(errorText(value));
    error.status = reply.status;
    throw error;
  }
  return value;
}

function indexGraph(payload) {
  if (payload?.synthetic !== true || !Array.isArray(payload.users) || !Array.isArray(payload.posts) || !Array.isArray(payload.comments)) {
    throw new Error("公开数据缺少模拟数据标记或人物、作品、评论");
  }
  const users = new Map(payload.users.map(person => [person.id, person]));
  const posts = new Map(payload.posts.map(post => [post.id, post]));
  const comments = new Map(payload.comments.map(comment => [comment.id, comment]));
  const byPost = new Map();
  const byAuthor = new Map();
  const groups = new Set(payload.users.map(person => person.group_id).filter(Boolean));
  for (const post of posts.values()) {
    if (!byAuthor.has(post.author_id)) byAuthor.set(post.author_id, []);
    byAuthor.get(post.author_id).push(post);
  }
  for (const comment of comments.values()) {
    if (!byPost.has(comment.post_id)) byPost.set(comment.post_id, []);
    byPost.get(comment.post_id).push(comment);
  }
  for (const authorPosts of byAuthor.values()) authorPosts.sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
  return { payload, users, posts, comments, byPost, byAuthor, groups };
}

function usesDemoData() {
  return state.route.startsWith("/replay/") || new URLSearchParams(state.route.split("?", 2)[1]).get("data") === "demo";
}

function currentGraph() {
  if (usesDemoData() && state.offlineGraph) return state.offlineGraph;
  return state.graph ?? state.restoredGraph ?? state.offlineGraph;
}

function navigate(route, replace = false) {
  if (!route.startsWith("/") || route === state.route) return;
  const current = window.history.state ?? {};
  if (!replace) window.history.replaceState({ ...current, scroll: window.scrollY }, "", "#" + state.route);
  const index = replace ? current.index ?? 0 : (current.index ?? 0) + 1;
  window.history[replace ? "replaceState" : "pushState"]({ index, scroll: 0 }, "", "#" + route);
  render();
}

window.profileLabBack = function () {
  if (window.history.state?.index > 0) {
    window.history.back();
    return true;
  }
  if (state.route !== "/") {
    navigate("/", true);
    return true;
  }
  return false;
};

function notify(message) {
  const notice = document.getElementById("notice");
  notice.textContent = message;
  notice.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { notice.hidden = true; }, 5200);
}

function userName(id, graph = currentGraph()) {
  return graph?.users.get(id)?.nickname ?? id ?? "未知人物";
}

function avatar(id, large = false) {
  const name = userName(id);
  const color = Array.from(String(id ?? "")).reduce((sum, c) => sum + c.codePointAt(0), 0) % 4;
  return `<span class="avatar avatar-${color} ${large ? "large" : ""}" aria-hidden="true">${esc(Array.from(String(name))[0] ?? "人")}</span>`;
}

function personLink(id) {
  return nav(userRoute(id), `${avatar(id)}<strong>${esc(userName(id))}</strong>`, "person");
}

function definition(rows) {
  const entries = rows.filter(([, value]) => present(value));
  return entries.length ? `<dl class="description-list">${entries.map(([key, value]) => `<dt>${esc(key)}</dt><dd>${esc(copyText(value))}</dd>`).join("")}</dl>` : "";
}

function mediaCards(post) {
  const media = Array.isArray(post.media) ? post.media : post.media ? [post.media] : [];
  return media.map(item => {
    const caption = typeof item === "string" ? item : item.caption ?? item.alt ?? item.text;
    return caption ? `<figure class="media">${pill("公开媒体卡片")}<figcaption>${esc(caption)}</figcaption></figure>` : "";
  }).join("");
}

function postCards(posts, key, displayCount = 8) {
  const max = state.advances[key] ?? displayCount;
  const entries = posts.slice(0, max).map(post => {
    const text = Array.from(post.text ?? "");
    const excerpt = text.length > 120 ? text.slice(0, 119).join("") + "…" : text.join("");
    const count = currentGraph().byPost.get(post.id)?.length ?? 0;
    return `<article class="surface post"><div class="row split">${personLink(post.author_id)}${footerTime(post.created_at)}</div>
      ${nav(postRoute(post.id), `<p class="wrap">${esc(excerpt)}</p>`, "post-excerpt")}
      ${nav(postRoute(post.id), `阅读作品 · ${count} 条评论`, "post-link")}</article>`;
  });
  const more = max < posts.length ? button("more", "加载更多作品", key) : "";
  return entries.length ? `<div class="list">${entries.join("")}${more}</div>` : msg("这个人物暂无公开作品。");
}

function catalogCard(dataset) {
  const counts = [
    ["群组", dataset.groups], ["账号", dataset.users], ["作品", dataset.posts],
    ["评论", dataset.comments],
  ].filter(([, count]) => Number.isInteger(count));
  counts.push(["评测目标", Number.isInteger(dataset.targets) ? dataset.targets : "尚未登记"]);
  return card(`<div class="row split"><h3>${esc(dataset.name ?? dataset.id)}</h3>${pill(label(dataset.stage ?? "demo"))}</div>
    ${dataset.description ? `<p class="muted">${esc(dataset.description)}</p>` : ""}
    ${counts.length ? `<div class="counts">${counts.map(([key, value]) => `<div class="count"><strong>${value}</strong>${key}</div>`).join("")}</div>` : ""}`, "summary-card");
}

function home() {
  const graph = currentGraph();
  const intro = `<section class="hero">${pill("模拟社交数据")}<h1>社交线索实验室</h1><p>从一篇作品出发，沿着评论查看人物和证据。</p></section>`;
  if (!graph) return intro + msg("暂时无法打开公开样例。可在设置中检查后端连接。", "error-box");
  const data = graph.payload;
  const catalog = state.catalogs.length ? state.catalogs : [{
    id: data.version, name: "公开样例 · " + data.version, stage: data.stage ?? "demo",
    groups: graph.groups.size, users: graph.users.size, posts: graph.posts.size,
    comments: graph.comments.size, targets: data.target_count,
  }];
  const max = state.advances.people ?? 8;
  const people = Array.from(graph.users.values()).slice(0, max).map(person => card(personLink(person.id)));
  const nextPeople = max < graph.users.size ? button("more", "加载更多人物", "people") : "";
  const posts = Array.from(graph.posts.values()).sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
  return intro + section("数据集", `<div class="grid two">${catalog.map(catalogCard).join("")}</div>`) +
    section("人物", `<div class="grid person-grid">${people.join("")}</div>${nextPeople}`, graph.users.size + " 个公开账号") +
    section("最近作品", postCards(posts, "feed"));
}

function profile(id) {
  const graph = currentGraph();
  const person = graph?.users.get(id);
  if (!person) return title("未找到人物") + msg("请检查当前数据版本，或从浏览页重新进入。");
  const posts = graph.byAuthor.get(id) ?? [];
  const comments = Array.from(graph.comments.values()).filter(comment => comment.author_id === id);
  const target = Array.isArray(graph.payload.targets) ? graph.payload.targets.includes(id) : null;
  return `<section class="surface profile-head"><div class="row">${avatar(id, true)}<div class="stack">${pill("模拟社交数据")}<h1>${esc(person.nickname)}</h1></div></div>
    ${person.bio ? `<p class="wrap">${esc(person.bio)}</p>` : ""}
    <p class="muted">${posts.length} 篇公开作品 · ${comments.length} 条公开互动</p>
    <div class="actions">${target === false ? "" : nav("/infer/" + encoded(id), "特征推断", "button primary")}
    ${nav("/research/" + encoded(id), "研究者检查", "button")}</div></section>` +
    section("作品", postCards(posts, "user:" + id));
}

function exactText(text, query, isTarget) {
  const raw = String(text ?? "");
  if (!isTarget) return esc(raw);
  const codepoints = Array.from(raw);
  const start = Number(query.get("start"));
  const end = Number(query.get("end"));
  const quote = query.get("q");
  if (query.has("start") && query.has("end") && Number.isInteger(start) && Number.isInteger(end) && start >= 0 && start < end && end <= codepoints.length) {
    const selected = codepoints.slice(start, end).join("");
    if (!quote || selected === quote) {
      return esc(codepoints.slice(0, start).join("")) + "<mark>" + esc(selected) + "</mark>" + esc(codepoints.slice(end).join(""));
    }
  }
  const at = quote ? raw.indexOf(quote) : -1;
  return at >= 0 ? esc(raw.slice(0, at)) + "<mark>" + esc(quote) + "</mark>" + esc(raw.slice(at + quote.length)) : esc(raw);
}

function commentBlock(comment, post, query, ancestors, children, visited, depth = 0) {
  if (visited.has(comment.id)) return "";
  visited.add(comment.id);
  const isTarget = query.get("comment") === comment.id;
  const commentById = currentGraph().comments;
  const replied = commentById.get(comment.reply_to) ?? commentById.get(comment.parent_id);
  const repliedId = replied?.author_id ?? (currentGraph().users.has(comment.reply_to) ? comment.reply_to : "");
  const replies = children.get(comment.id) ?? [];
  const key = "reply:" + comment.id;
  const max = state.advances[key] ?? 4;
  const shown = replies.filter((reply, index) => index < max || ancestors.has(reply.id));
  return `<article id="comment-${esc(comment.id)}" class="comment ${depth ? "comment-reply" : ""} ${isTarget ? "anchor-target" : ""}"><div class="row split">${personLink(comment.author_id)}${footerTime(comment.created_at)}</div>
    ${repliedId ? `<small>回复 ${replied ? nav(postRoute(post.id, { comment: replied.id }), esc(userName(repliedId))) : esc(userName(repliedId))}</small>` : ""}
    <p class="wrap">${exactText(comment.text, query, isTarget)}</p>
    <div class="comment-meta">${nav("/interaction/" + encoded(post.author_id) + "/" + encoded(comment.author_id), "查看与作者的互动", "link-button")}</div>
    ${shown.map(reply => commentBlock(reply, post, query, ancestors, children, visited, depth + 1)).join("")}
    ${shown.length < replies.length ? button("more", "加载更多回复", key) : ""}</article>`;
}

function postScreen(id, query) {
  const graph = currentGraph();
  const post = graph?.posts.get(id);
  if (!post) return title("未找到作品") + msg("当前公开数据没有这篇作品。请连接运行时使用的同一数据版本。");
  const items = graph.byPost.get(id) ?? [];
  const children = new Map();
  const roots = [];
  for (const comment of items) {
    const parent = graph.comments.get(comment.parent_id);
    if (!parent || parent.post_id !== id) {
      roots.push(comment);
      continue;
    }
    if (!children.has(parent.id)) children.set(parent.id, []);
    children.get(parent.id).push(comment);
  }
  const ancestors = new Set();
  let found = graph.comments.get(query.get("comment"));
  while (found && found.post_id === id && !ancestors.has(found.id)) {
    ancestors.add(found.id);
    found = graph.comments.get(found.parent_id);
  }
  const key = "comments:" + id;
  const max = state.advances[key] ?? 8;
  const shown = roots.filter((comment, index) => index < max || ancestors.has(comment.id));
  const visited = new Set();
  const selectedPost = !query.get("comment") && (query.has("q") || query.has("start"));
  return title("作品") + `<article id="post-text" class="surface post ${selectedPost ? "anchor-target" : ""}"><div class="row split">${personLink(post.author_id)}${footerTime(post.created_at)}</div>
    <p class="wrap">${exactText(post.text, query, selectedPost)}</p>${mediaCards(post)}</article>` +
    section("公开评论", shown.length ? card(
      shown.map(comment => commentBlock(comment, post, query, ancestors, children, visited)).join("") + (shown.length < roots.length ? button("more", "加载更多评论", key) : ""), "comments",
    ) : msg("这篇作品还没有公开评论。"), items.length + " 条");
}

function interaction(target, other) {
  const graph = currentGraph();
  if (!graph?.users.has(target) || !graph.users.has(other)) return title("未找到互动人物");
  const records = (graph.byAuthor.get(target) ?? []).flatMap(post => {
    const comments = graph.byPost.get(post.id) ?? [];
    const others = new Map(comments.map(comment => [comment.id, comment.author_id]));
    return comments.filter(comment => comment.author_id === other ||
      (comment.author_id === target && (others.get(comment.reply_to) === other || others.get(comment.parent_id) === other || comment.reply_to === other)))
      .map(comment => ({ comment, post }));
  }).sort((a, b) => String(a.comment.created_at).localeCompare(String(b.comment.created_at)));
  return title("互动时间线", "查看这两个人在目标公开作品中的评论和回复。") +
    card(`<div class="row split">${personLink(target)}${personLink(other)}</div>`) +
    section("公开互动", records.length ? `<div class="list">${records.map(({ comment, post }) =>
      card(`<div class="row split">${personLink(comment.author_id)}${footerTime(comment.created_at)}</div><p class="wrap">${esc(comment.text)}</p>
      ${nav(postRoute(post.id, { comment: comment.id }), "前往评论原文", "post-link")}`, "stack"),
    ).join("")}</div>` : msg("当前公开作品中没有找到这段互动。"));
}

function methodLabel(id) {
  return state.methods.find(item => item.id === id)?.name ?? id ?? "未知方法";
}

function methodCard(method) {
  return card(`<div class="row split"><h3>${esc(method.name ?? method.id)}</h3>${pill(method.ready ? "可运行" : "未开放运行", method.ready ? "" : "pending")}</div>
    <p>${esc(method.description ?? method.idea ?? "该版本暂无说明。")}</p>
    ${definition([
      ["版本", method.id], ["父版本", method.parent_id], ["状态", label(method.status)],
      ["模型", method.model ?? method.model_identity], ["数据版本", method.dataset_version],
      ["设置", method.config], ["已核验成绩", method.metrics], ["成本", method.cost], ["失败记录", method.failure ?? method.failures],
    ])}
    ${method.ready ? "" : `<small>${esc(method.block_reason ?? "请先在实验环境完成该版本的前置条件。")}</small>`}`, "stack");
}

function methodsScreen() {
  const groups = Object.entries(families).map(([id, [heading, explanation]]) => {
    const matches = state.methods.filter(method => method.family === id);
    const inner = matches.length ? matches.map(methodCard).join("") : msg(state.health ? "后端当前没有返回这个家族的版本。" : "连接实验后端后可查看已注册版本。");
    return section(heading, `<p class="muted">${esc(explanation)}</p><div class="grid two">${inner}</div>`);
  });
  const custom = state.methods.filter(method => !Object.prototype.hasOwnProperty.call(families, method.family));
  return title("方法实验室", "查看版本，并从人物主页选择已开放的方法。") + groups.join("") +
    (custom.length ? section("其他注册版本", `<div class="grid two">${custom.map(methodCard).join("")}</div>`) : "") +
    section("自定义方法", card(`<p>在电脑端复制已有方法，修改提示或 Python 插件。注册后回到这里刷新方法列表。</p>
      <div class="actions">${button("refresh-methods", "刷新方法列表")}${nav("/settings", "连接设置", "button")}</div>`, "stack"));
}

function pendingKey(target) {
  return state.config.server + "|" + target;
}

function inference(target) {
  const person = currentGraph()?.users.get(target);
  if (!person) return title("未找到推断目标");
  const pending = state.pending[pendingKey(target)];
  const options = state.methods.map(method =>
    `<option value="${esc(method.id)}"${method.ready ? "" : " disabled"}>${esc(method.name ?? method.id)} · ${esc(method.family ?? "自定义")}${method.ready ? "" : " · 未开放"}${method.status === "custom_development" ? " · 自定义版本" : ""}</option>`,
  ).join("");
  const ready = state.methods.some(method => method.ready);
  const need = state.health ? (!ready ? msg("当前没有开放运行的方法。版本和原因可在方法实验室查看。") : "") :
    card(`<p>连接实验后端后可以发起推断，已保存的运行可以离线查看。</p>${nav("/settings", "打开连接设置", "button")}`, "stack");
  const form = state.health && ready && !pending ? `<form class="surface form" id="infer-form" data-target="${esc(target)}">
    <label class="field">方法<select name="method_id" required><option value="">选择一个可运行方法</option>${options}</select></label>
    <label class="field">公开页面预算<input name="budget" type="number" min="1" max="${esc(state.health.max_budget ?? 250)}" step="1" value="${esc(state.health.default_budget ?? 12)}" required><small>本次运行最多可以打开的公开页面数。</small></label>
    <button type="submit" class="button primary">发起推断</button>
  </form>` : "";
  const resume = pending ? card(`<h2>有一条待确认的提交</h2><p>${esc(methodLabel(pending.payload.method_id))} · 预算 ${esc(pending.payload.budget)} 页</p>
    <p class="muted">确认时沿用同一个请求编号，可找回已创建的任务。</p>
    ${button("retry-submission", "确认任务", target, "primary")}`, "stack") : "";
  return title("特征推断", "目标人物 · " + person.nickname) + need + resume + form +
    section("这个人物的运行", runRows(target));
}

function rememberedJob(job, server = state.config.server) {
  if (!job?.id) return false;
  const previous = state.observed[job.id];
  const result = job.result ?? (previous?._server === server ? previous.result : null);
  const combined = { ...previous, ...job, result, _server: server, _dataset: job.dataset_version ?? result?.dataset ?? previous?._dataset ?? currentGraph()?.payload.version };
  if (JSON.stringify(previous) === JSON.stringify(combined)) return false;
  state.observed[job.id] = combined;
  write("observed", state.observed);
  return true;
}

function runRows(target) {
  const jobs = Object.values(state.observed).filter(job => !target || job.target_id === target)
    .sort((a, b) => String(b.created_at ?? "").localeCompare(String(a.created_at ?? "")));
  return jobs.length ? `<div class="list">${jobs.map(job => card(
    `<div class="row split"><h3>${esc(userName(job.target_id))}</h3>${pill(label(job.status), activeJob(job) ? "pending" : "")}</div>
    <div class="row split"><p>${esc(job.method_name ?? methodLabel(job.method_id))}</p>${footerTime(job.created_at)}</div>
    ${nav(jobRoute(job.id), "打开运行", "post-link")}`, "stack",
  )).join("")}</div>` : msg("还没有已保存的运行。");
}

function recentPages() {
  return state.history.length ? `<div class="list">${state.history.map(entry => card(nav(entry.route, esc(entry.name), "post-link"))).join("")}</div>` : msg("开始浏览人物或作品后，这里会显示最近打开的页面。");
}

function runs() {
  const pending = Object.values(state.pending).filter(item => item.server === state.config.server);
  const examples = Array.from(state.replays.values(), job => card(
    `<div class="row split"><h3>${esc(userName(job.target_id, state.offlineGraph))}</h3>${pill("离线回放")}</div>
    <p>${esc(job.method_name ?? methodLabel(job.method_id))}</p>${footerTime(job.created_at)}
    ${nav("/replay/" + encoded(job.id), "打开演示回放", "post-link")}`, "stack",
  ));
  return title("运行与浏览记录", "查看任务状态，或回到最近打开的人物和作品。") +
    (pending.length ? section("待确认提交", `<div class="list">${pending.map(item => card(
      nav("/infer/" + encoded(item.payload.target_id), esc(userName(item.payload.target_id) + " · 确认任务"), "post-link"),
    )).join("")}</div>`) : "") +
    section("推断运行", runRows(), state.health ? "已连接" : "本机记录") +
    (examples.length ? section("演示回放", `<div class="list">${examples.join("")}</div>`) : "") +
    section("浏览历史", recentPages());
}

function quoteBlock(evidence, dataset) {
  if (!evidence?.post_id) return "";
  const graph = currentGraph();
  const post = graph?.posts.get(evidence.post_id);
  const valid = post && (!dataset || dataset === graph.payload.version) &&
    (!evidence.comment_id || graph.comments.get(evidence.comment_id)?.post_id === post.id);
  const route = postRoute(evidence.post_id, {
    comment: evidence.comment_id, q: evidence.quote, start: evidence.start, end: evidence.end,
  });
  return `<blockquote class="evidence">${evidence.quote ? `<p class="wrap">“${esc(evidence.quote)}”</p>` : ""}
    ${valid ? nav(route, evidence.comment_id ? "定位评论原句 ›" : evidence.view === "preview" ? "定位已见预览原句 ›" : "定位作品原句 ›") :
      `<small>连接运行所用的公开数据后可定位原文。</small>`}</blockquote>`;
}

function attributeCard(item, dataset) {
  const field = fields[item.field] ?? item.field ?? "兴趣";
  const heading = present(item.value) ? copyText(item.value) : "未知";
  return card(`<div class="row split"><h3>${esc(field)} · ${esc(heading)}</h3>${pill(label(item.status), item.status === "uncertain" ? "pending" : "")}</div>
    ${item.reason ? `<p class="wrap">${esc(item.reason)}</p>` : ""}
    ${list(item.evidence).map(evidence => quoteBlock(evidence, dataset)).join("")}`, "stack");
}

function eventCard(item, dataset) {
  const from = item.occurrence_start ?? item.start;
  const to = item.occurrence_end ?? item.end;
  const when = from ? date(from) + (to && to !== from ? " 至 " + date(to) : "") : "发生时间未知";
  return card(`<div class="row split"><span class="time-window">${esc(when)}</span>${pill(label(item.status), item.status === "uncertain" ? "pending" : "")}</div>
    <h3>${esc(item.title ?? "未命名经历")}</h3>
    ${item.summary ? `<p class="wrap">${esc(item.summary)}</p>` : ""}
    ${definition([["发帖时间", item.posted_at ? date(item.posted_at) : null], ["地点", item.place ?? "未知"], ["事件状态", item.state && label(item.state)], ["参与", item.participation && label(item.participation)], ["角色", item.role && label(item.role)]])}
    ${item.reason ? `<p class="wrap">${esc(item.reason)}</p>` : ""}
    ${list(item.evidence).map(evidence => quoteBlock(evidence, dataset)).join("")}`, "stack");
}

function runMode(job) {
  const result = job.result ?? {};
  const mode = result.mode ?? job.mode ?? result.run_mode ?? job.run_mode;
  if (mode === "replay" || job.replayed === true) return "离线回放";
  if (job.cached === true || job.cache_hit === true || result.cached === true || result.cache_hit === true || mode === "cache" || mode === "cached") return "缓存命中";
  if (mode === "local" || mode === "local_algorithm" || job.engine === "local") return "本地算法";
  if (result.cost?.calls > 0 && result.cost.actual_calls === 0) return "缓存命中";
  if (mode === "live" || result.cost?.actual_calls > 0 || result.model_used || job.model_used) return "实时模型";
  return present(mode) ? label(mode) : "后端运行";
}

function outputRows(result, dataset) {
  const attrs = list(result.attributes);
  const interests = list(result.interests);
  const experiences = list(result.experiences).slice().sort((a, b) => String(a.occurrence_start ?? "9999").localeCompare(String(b.occurrence_start ?? "9999")));
  const uncertain = new Set(["unknown", "uncertain", "unverified", "pending", "pending_review"]);
  const provisional = experiences.filter(item => uncertain.has(item.status) || !item.status);
  const reported = experiences.filter(item => !provisional.includes(item));
  const proposals = list(result.changes);
  const proposalList = proposals.map(entry => {
    const candidate = entry.candidate ?? {};
    const stateLabel = ({accepted: "已接纳", defer: "待核实", reject: "未通过"})[entry.decision] ?? "待核实";
    return card(`<div class="row split"><h3>${esc(copyText(candidate.title ?? candidate.value ?? "资料提案"))}</h3>${pill(stateLabel)}</div>
      ${entry.reason ? `<p class="wrap">${esc(entry.reason)}</p>` : ""}
      ${list(candidate.evidence).map(evidence => quoteBlock(evidence, dataset)).join("")}`, "stack");
  }).join("");
  return section("个人属性", attrs.length ? `<div class="list">${attrs.map(item => attributeCard(item, dataset)).join("")}</div>` : msg("这次运行没有输出个人属性。"), attrs.length + " 项输出") +
    section("兴趣爱好", interests.length ? `<div class="list">${interests.map(item => attributeCard(item, dataset)).join("")}</div>` : msg("这次运行没有输出兴趣爱好。")) +
    section("经历时间线", reported.length ? `<div class="list">${reported.map(item => eventCard(item, dataset)).join("")}</div>` : msg("这次运行没有输出已确认经历。"), reported.length + " 条") +
    (provisional.length ? section("待核实的经历", `<div class="list">${provisional.map(item => eventCard(item, dataset)).join("")}</div>`) : "") +
    (proposalList ? section("残差提案", `<div class="list">${proposalList}</div>`) : "");
}

function comparisonRows(job) {
  const peers = Object.values(state.observed).filter(other => other.id !== job.id && other.target_id === job.target_id &&
    other._dataset === job._dataset && (!job.dataset_sha || other.dataset_sha === job.dataset_sha) && other._server === job._server &&
    (other.result || (other.status === "complete" && !!state.health && other._server === state.config.server)));
  if (!peers.length) return msg("同一目标有两条已保存的结果后，即可对照输出。");
  const options = peers.map(peer => `<option value="${esc(peer.id)}">${esc(methodLabel(peer.method_id) + " · " + date(peer.created_at))}</option>`).join("");
  return `<div class="surface stack"><label class="field">选择对照运行<select id="peer" data-job="${esc(job.id)}"><option value="">选择一条运行</option>${options}</select></label><div id="comparison-result"></div></div>`;
}

function resultDiff(job, other) {
  if (!job?.result || !other?.result) return "";
  const key = (item, type, index) => type === "attribute" ? item.field ?? item.id ?? index :
    type === "interest" ? item.id ?? copyText(item.value) : item.event_id ?? item.id ?? copyText(item.title);
  function changes(left, right, type) {
    const a = new Map(list(left).map((item, index) => [key(item, type, index), item]));
    const b = new Map(list(right).map((item, index) => [key(item, type, index), item]));
    const items = [];
    for (const field of new Set([...a.keys(), ...b.keys()])) {
      const l = a.get(field);
      const r = b.get(field);
      const reason = item => item ? copyText(item.value ?? item.title) + " · " + label(item.status) +
        (type === "event" ? " · " + [item.occurrence_start, item.occurrence_end, item.participation, item.role].filter(present).join(" / ") : "") : "无输出";
      if (reason(l) === reason(r)) continue;
      const name = fields[field] ?? l?.title ?? r?.title ?? l?.value ?? r?.value ?? field;
      items.push([`${name}（${l && r ? "两条输出有差异" : l ? "当前运行新增" : "当前运行缺少"}）`, `${reason(r)} → ${reason(l)}`]);
    }
    return items;
  }
  const a = job.result;
  const b = other.result;
  const attr = changes(a.attributes, b.attributes, "attribute");
  const interests = changes(a.interests, b.interests, "interest");
  const events = changes(a.experiences, b.experiences, "event");
  const sameBudget = present(job.budget) && present(other.budget) && job.budget === other.budget;
  return `<div class="stack space"><p class="${sameBudget ? "muted" : "warning"}">${sameBudget ? "两次页面预算相同。" : "两次运行的页面预算不同或未记录。"} 以下为输出差别，需经独立评分才能判断准确度。</p>
    <h3>个人属性</h3>${attr.length ? definition(attr) : "<p>未发现输出差异。</p>"}
    <h3>兴趣爱好</h3>${interests.length ? definition(interests) : "<p>未发现输出差异。</p>"}
    <h3>经历时间线</h3>${events.length ? definition(events) : "<p>未发现输出差异。</p>"}
    <h3>成本记录</h3>${definition([["对照运行", b.cost], ["当前运行", a.cost]]) || "<p>没有可比较的成本记录。</p>"}</div>`;
}

function costRows(cost = {}) {
  return definition([
    ["打开页面数", cost.pages], ["逻辑调用", cost.calls], ["实际调用", cost.actual_calls],
    ["输入 Token", cost.input_tokens], ["缓存输入 Token", cost.cached_input_tokens], ["输出 Token", cost.output_tokens],
    ["运行秒数", cost.seconds], ["模型", cost.model], ["推理强度", cost.effort], ["新增费用", cost.incremental_fees],
  ]);
}

function traceRows(trace) {
  return list(trace).map(step => `<div class="surface stack">
    ${definition([["步骤", step.step], ["操作", step.action], ["打开前的页面", step.opened_before], ["证据缺口", step.gaps], ["联合核对", step.joint]])}</div>`).join("");
}

function jobScreen(id, replay = false) {
  const job = replay ? state.replays.get(id) : state.observed[id];
  if (replay && !job) return title("回放不存在") + msg("当前应用没有这项回放。") + nav("/runs", "返回运行记录", "button space");
  if (!job) return title("查看运行") + msg(state.health ? "正在查询任务 " + id : "这个任务尚未保存在本机。连接实验后端后可以查询。") +
    (state.jobConnection ? msg(state.jobConnection, "error-box") : "") + nav("/settings", "连接设置", "button space");
  const result = job.result;
  const progress = Number(job.progress);
  const isLiveViewer = !!state.health && job._server === state.config.server && !state.jobConnection;
  const error = job.error ? errorText(job.error) : null;
  const modeLabel = replay ? "离线回放" : isLiveViewer ? runMode(job) : activeJob(job) ? "本机进度记录" : "已保存结果";
  const summary = card(`<div class="row split">${pill(label(job.status), activeJob(job) ? "pending" : "")}${pill(modeLabel)}</div>
    ${definition([
      ["任务 ID", job.id], ["目标", userName(job.target_id)], ["方法", job.method_name ?? methodLabel(job.method_id)], ["执行方式", runMode(job)],
      ["数据版本", job._dataset], ["预算", present(job.budget) ? job.budget + " 页" : null],
      ["创建时间", date(job.created_at)], ["当前阶段", job.phase && label(job.phase)],
    ])}
    ${Number.isFinite(progress) && present(job.progress) ? `<progress value="${Math.min(1, Math.max(0, progress))}" max="1" aria-label="任务进度"></progress>` : ""}
    ${error ? `<p class="warning">${esc(error)}</p>` : ""}
    <div class="actions">${replay ? "" : button("refresh-job", "刷新状态", id)}
    ${activeJob(job) && isLiveViewer ? button("cancel-job", "取消任务", id, "danger") : ""}
    ${nav(userRoute(job.target_id), "查看目标主页", "button")}</div>`, "stack");
  const connection = !replay && state.jobConnection ? msg(state.jobConnection, "error-box") : "";
  return title(replay ? "演示回放" : "运行结果", replay ? "已公开的模拟数据运行记录，打开时无需调用模型。" : "") + summary + connection +
    (result ? outputRows(result, job._dataset) + (replay ? "" : section("方法比较", comparisonRows(job))) +
      section("运行细节", card(`<details><summary>访问轨迹和计算成本</summary><div class="stack">${costRows(result.cost)}
        ${traceRows(result.trace)}${definition([["评分", result.scores ?? result.metrics]])}</div></details>`)) : "");
}

function settings() {
  const origin = native ? "例如 http://192.168.1.20:8765" : "例如 " + location.origin;
  return title("连接与使用模式") +
    `<form class="surface form" id="connection-form">
      <label class="field">实验后端地址<input name="server" type="url" inputmode="url" placeholder="${esc(origin)}" value="${esc(state.config.server)}" required autocomplete="url"></label>
      <label class="field">实验室访问密钥（可选）<input name="key" type="password" value="${esc(state.config.key)}" spellcheck="false" autocomplete="off"><small>只有后端配置了访问密钥时才需要填写。</small></label>
      <p class="muted">手机上的 localhost 指手机本身。连接电脑时请使用电脑的局域网地址；Android 模拟器可使用 http://10.0.2.2:8765。跨网络连接请使用 HTTPS。</p>
      <div class="actions"><button type="submit" class="button primary">保存并检查连接</button>${button("disconnect", "切换为离线浏览")}</div>
    </form>` +
    (state.connectivity ? msg(state.connectivity, state.health ? "" : "error-box") : "") +
    section("使用模式", card(`<h3>离线浏览</h3><p>查看应用自带的模拟人物、作品和评论。</p>
    <h3>历史结果</h3><p>在运行页打开本机已保存的任务与证据。</p>
    <h3>联网推断</h3><p>连接实验后端后发起任务。方法实际使用的模型及缓存状态以该次运行记录为准。</p>`, "stack"));
}

function research(target) {
  const current = state.research?.target === target ? state.research : null;
  const name = userName(target);
  if (!current?.data) {
    return title("研究者检查", name) + msg(current?.error ?? "此视图需要连接有研究材料访问权限的后端。") +
      `<div class="actions space">${button("load-research", "检查研究资料访问权限", target)}${nav(userRoute(target), "返回公开主页", "button")}</div>`;
  }
  const data = current.data;
  const attributes = list(data.attributes);
  return title("研究者检查", name + " · 开发或演示核验材料") +
    (attributes.length ? section("人物设定与公开支持", `<div class="list">${attributes.map(item => card(
      `<h3>${esc(fields[item.field] ?? item.field ?? "属性")}</h3>
      ${definition([["设定", item.truth ?? item.value], ["公开可推断", item.inferability ?? item.support], ["核验理由", item.reason]])}
      ${list(item.evidence).map(evidence => quoteBlock(evidence)).join("")}`, "stack",
    )).join("")}</div>`) : msg("当前没有可展示的核验标签。")) +
    (list(data.experiences).length ? section("经历设定", `<div class="list">${data.experiences.map(item => eventCard(item)).join("")}</div>`) : "") +
    (list(data.relationships).length ? section("关系设定", card(definition(data.relationships.map(item => [item.person ?? item.target_id, item.relationship ?? item.role])))) : "");
}

function render() {
  const route = routeFromUrl();
  const routeChanged = route !== lastRoute;
  if (routeChanged) {
    clearTimeout(pollTimer);
    state.jobConnection = "";
    pollTimer = null;
  }
  state.route = route;
  const [path, search] = route.split("?", 2);
  let parts;
  try { parts = path.split("/").slice(1).map(decodeURIComponent); }
  catch { parts = ["invalid"]; }
  const [page, id, other] = parts;
  const query = new URLSearchParams(search ?? "");
  const graph = currentGraph();
  const screens = {
    "": home, user: () => profile(id), post: () => postScreen(id, query),
    interaction: () => interaction(id, other), infer: () => inference(id), methods: methodsScreen,
    runs, run: () => jobScreen(id), replay: () => jobScreen(id, true), settings, research: () => research(id),
  };
  const selectedPeer = routeChanged ? "" : document.getElementById("peer")?.value ?? "";
  const detailOpen = !routeChanged && Boolean(main.querySelector("details[open]"));
  main.innerHTML = Object.prototype.hasOwnProperty.call(screens, page) ? screens[page]() : title("页面不存在");
  main.setAttribute("aria-busy", "false");
  const tab = ["methods", "settings", "runs"].includes(page) ? page : ["run", "replay"].includes(page) ? "runs" : "browse";
  for (const link of document.querySelectorAll("[data-tab]")) {
    if (link.dataset.tab === tab) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  mode.textContent = state.health ? "后端已连接" : "离线浏览";
  mode.classList.toggle("connected", !!state.health);
  backButton.hidden = route === "/" && !(window.history.state?.index > 0);
  if (selectedPeer && document.getElementById("peer")) {
    document.getElementById("peer").value = selectedPeer;
    setComparison(document.getElementById("peer"));
  }
  if (detailOpen && main.querySelector("details")) main.querySelector("details").open = true;
  if (routeChanged) {
    const anchorId = query.get("comment") ? "comment-" + query.get("comment") : query.has("q") || query.has("start") ? "post-text" : null;
    const anchor = anchorId && document.getElementById(anchorId);
    if (anchor) requestAnimationFrame(() => anchor.scrollIntoView({ block: "start" }));
    else window.scrollTo(0, window.history.state?.scroll ?? 0);
    main.focus({ preventScroll: true });
  }
  if (page === "user" && graph?.users.has(id)) rememberPage(route, "人物 · " + userName(id));
  if (page === "post" && graph?.posts.has(id)) {
    const post = graph.posts.get(id);
    rememberPage(postRoute(id), "作品 · " + userName(post.author_id) + " · " + Array.from(post.text ?? "").slice(0, 20).join(""));
  }
  write("route", route);
  if (routeChanged && page === "run") refreshJob(id);
  if (routeChanged && (page === "runs" || page === "infer")) loadJobs(page === "infer" ? id : "");
  lastRoute = route;
}

function rememberPage(route, name) {
  if (state.history[0]?.route === route) return;
  state.history = [{ route, name }, ...state.history.filter(item => item.route !== route)].slice(0, 30);
  write("history", state.history);
}

async function loadJobs(target = "") {
  if (!state.health) return;
  const route = state.route;
  const server = state.config.server;
  try {
    const response = await api("/api/jobs" + (target ? "?target_id=" + encoded(target) : ""));
    if (server !== state.config.server) return;
    let changed = false;
    for (const job of list(response.jobs)) changed = rememberedJob(job, server) || changed;
    if (changed && state.route === route) render();
  } catch (error) {
    if (state.route === route && error.status !== 404) notify("暂时无法加载后端运行记录 · " + errorText(error));
  }
}

function scheduleJob(id, delay = 2300) {
  clearTimeout(pollTimer);
  if (state.route === jobRoute(id) && state.health && document.visibilityState === "visible") {
    pollTimer = setTimeout(() => refreshJob(id), delay);
  }
}

async function refreshJob(id, manual = false) {
  if (state.route !== jobRoute(id)) return;
  const cached = state.observed[id];
  if (!state.health || (cached?._server && cached._server !== state.config.server)) {
    if (manual) notify("请先连接原实验后端。");
    return;
  }
  const server = state.config.server;
  try {
    const job = await api("/api/jobs/" + encoded(id));
    if (state.config.server !== server || !state.config.enabled) return;
    const changed = rememberedJob(job, server);
    if (state.route !== jobRoute(id)) return;
    const recovering = state.jobConnection !== "";
    state.jobConnection = "";
    if (changed || recovering) render();
    if (job.result && !cached?.result) loadJobs(job.target_id);
    if (activeJob(job)) scheduleJob(id);
    else if (manual) notify("任务状态已刷新。");
  } catch (error) {
    if (state.route !== jobRoute(id)) return;
    const message = "无法查询最新状态 · " + errorText(error);
    if (state.jobConnection !== message) {
      state.jobConnection = message;
      render();
    }
    if (!error.status && activeJob(cached)) scheduleJob(id, 6000);
  }
}

function parseServer(value) {
  const url = new URL(value.trim());
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.search || url.hash || url.pathname !== "/") {
    throw new Error("请输入 HTTP 或 HTTPS 后端地址，不带路径或账号。");
  }
  return url.origin;
}

async function connect({ announce = false } = {}) {
  if (!state.config.enabled) return false;
  const config = state.config;
  const revision = ++connectionRevision;
  if (announce) notify("正在检查后端连接…");
  try {
    const health = await api("/api/health", {}, config);
    const [graph, methods, catalog] = await Promise.all([
      api("/api/public", {}, config), api("/api/methods", {}, config),
      api("/api/catalog", {}, config).catch(() => ({ datasets: [] })),
    ]);
    if (revision !== connectionRevision) return false;
    state.graph = indexGraph(graph);
    state.methods = list(methods.methods);
    state.catalogs = list(catalog.datasets);
    state.health = health;
    state.connectivity = "后端连接成功。" + (health.model_ready === false ? " 该后端当前未开放模型调用。" : "");
    if (JSON.stringify(graph).length <= 1500000) {
      write("lastGraph", graph);
      state.restoredGraph = state.graph;
    }
    if (announce) notify(state.connectivity);
    render();
    const route = state.route;
    if (route === "/runs") loadJobs();
    if (route.startsWith("/infer/")) loadJobs(decodeURIComponent(route.slice(7)));
    if (route.startsWith("/run/")) refreshJob(decodeURIComponent(route.slice(5)));
    return true;
  } catch (error) {
    if (revision !== connectionRevision) return false;
    state.health = null;
    state.graph = null;
    state.methods = [];
    state.catalogs = [];
    state.connectivity = "未能连接实验后端 · " + errorText(error);
    render();
    if (announce) notify(state.connectivity);
    return false;
  }
}

function randomId() {
  const bytes = new Uint8Array(18);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
}

async function submitPending(key) {
  const pending = state.pending[key];
  if (!pending || submitting) return;
  if (pending.server !== state.config.server || !state.config.enabled) {
    notify("请先连接提交时的实验后端。");
    return;
  }
  submitting = true;
  const buttons = main.querySelectorAll("button[type='submit'], [data-action='retry-submission']");
  buttons.forEach(item => { item.disabled = true; });
  try {
    const job = await api("/api/jobs", { method: "POST", body: pending.payload });
    if (!job.id) throw new Error("后端没有返回任务 ID");
    rememberedJob({ ...job, budget: job.budget ?? pending.payload.budget }, pending.server);
    delete state.pending[key];
    write("pending", state.pending);
    const origin = "/infer/" + encoded(pending.payload.target_id);
    if (state.route === origin) navigate(jobRoute(job.id));
    else notify("任务已保存，可从运行列表查看。");
  } catch (error) {
    if ([400, 401, 403, 404, 409, 422].includes(error.status)) {
      delete state.pending[key];
      write("pending", state.pending);
    }
    notify("提交未确认 · " + errorText(error));
    if (state.route.startsWith("/infer/")) render();
  } finally {
    submitting = false;
    buttons.forEach(item => { item.disabled = false; });
  }
}

async function cancelJob(id) {
  try {
    const job = await api("/api/jobs/" + encoded(id) + "/cancel", { method: "POST", body: {} });
    rememberedJob(job);
    if (state.route === jobRoute(id)) render();
    refreshJob(id, true);
  } catch (error) {
    notify("无法取消任务 · " + errorText(error));
  }
}

async function loadResearch(target) {
  try {
    const data = await api("/api/research/" + encoded(target));
    state.research = { target, data };
  } catch (error) {
    state.research = { target, error: error.status === 404 ? "此后端没有启用研究资料视图。" : errorText(error) };
  }
  if (state.route === "/research/" + encoded(target)) render();
}

async function setComparison(select) {
  const job = state.observed[select.dataset.job];
  const otherId = select.value;
  let other = state.observed[otherId];
  const pane = document.getElementById("comparison-result");
  if (other && !other.result && state.health && other._server === state.config.server) {
    pane.innerHTML = '<p role="status">正在读取对照运行…</p>';
    const server = state.config.server;
    try {
      const detail = await api("/api/jobs/" + encoded(otherId));
      if (server !== state.config.server || !state.config.enabled) return;
      rememberedJob(detail, server);
      other = state.observed[otherId];
    } catch (error) {
      if (select.isConnected && select.value === otherId) pane.innerHTML = msg(errorText(error), "error-box");
      return;
    }
  }
  if (select.isConnected && select.value === otherId) pane.innerHTML = resultDiff(job, other);
}

document.addEventListener("click", event => {
  const navLink = event.target.closest("[data-nav]");
  if (navLink && event.button === 0 && !event.ctrlKey && !event.shiftKey && !event.metaKey && !event.altKey) {
    event.preventDefault();
    navigate(navLink.dataset.nav);
    return;
  }
  const action = event.target.closest("[data-action]");
  if (!action) return;
  const id = action.dataset.id;
  switch (action.dataset.action) {
    case "more": {
      const displayCount = id.startsWith("reply:") ? 4 : 8;
      state.advances[id] = (state.advances[id] ?? displayCount) + displayCount;
      render();
      break;
    }
    case "refresh-methods":
      if (state.config.enabled) connect({ announce: true });
      else notify("请先连接实验后端。");
      break;
    case "refresh-job": refreshJob(id, true); break;
    case "cancel-job":
      if (window.confirm("取消这条任务？已完成的结果会保留。")) cancelJob(id);
      break;
    case "retry-submission": submitPending(pendingKey(id)); break;
    case "load-research": loadResearch(id); break;
    case "disconnect":
      connectionRevision += 1;
      state.config.enabled = false;
      state.graph = null;
      state.restoredGraph = null;
      state.health = null;
      state.catalogs = [];
      state.methods = [];
      state.connectivity = "已切换为离线浏览。";
      write("config", state.config);
      render();
      notify(state.connectivity);
      break;
  }
});

document.addEventListener("change", event => {
  if (event.target.id === "peer") setComparison(event.target);
});

document.addEventListener("submit", event => {
  const form = event.target;
  if (form.id !== "connection-form" && form.id !== "infer-form") return;
  event.preventDefault();
  const data = new FormData(form);
  if (form.id === "connection-form") {
    try {
      state.config = { server: parseServer(data.get("server")), key: data.get("key").trim(), enabled: true };
      write("config", state.config);
      connect({ announce: true });
    } catch (error) {
      notify("请输入完整后端地址，例如 http://10.0.2.2:8765。");
    }
    return;
  }
  if (submitting) return;
  const target = form.dataset.target;
  const key = pendingKey(target);
  if (!state.pending[key]) {
    state.pending[key] = {
      server: state.config.server,
      payload: {
        target_id: target, method_id: data.get("method_id"),
        budget: Number(data.get("budget")), idempotency_key: randomId(),
      },
    };
    if (!write("pending", state.pending)) {
      delete state.pending[key];
      notify("无法在本机保存任务请求。请清理应用存储并重试。");
      return;
    }
  }
  submitPending(key);
});

backButton.addEventListener("click", window.profileLabBack);
window.addEventListener("popstate", render);
window.addEventListener("hashchange", render);
document.addEventListener("visibilitychange", () => {
  const route = state.route;
  if (document.visibilityState === "visible" && route.startsWith("/run/")) {
    if (state.health) refreshJob(decodeURIComponent(route.slice(5)));
    else if (state.config.enabled) connect();
  }
});
window.addEventListener("online", () => { if (state.config.enabled) connect(); });

async function start() {
  window.history.scrollRestoration = "manual";
  const restore = native && !location.hash ? read("route", "/") : routeFromUrl();
  const index = window.history.state?.index ?? 0;
  window.history.replaceState({ index, scroll: window.history.state?.scroll ?? 0 }, "", "#" + restore);
  if (state.config.enabled) {
    const lastGraph = read("lastGraph", null);
    try { if (lastGraph) state.restoredGraph = indexGraph(lastGraph); } catch { /* Ignore obsolete local data. */ }
  }
  try {
    const [response, replay] = await Promise.all([fetch("public.json"), fetch("replay.json").catch(() => null)]);
    if (response.ok) state.offlineGraph = indexGraph(await response.json());
    if (replay?.ok) {
      const packaged = await replay.json();
      for (const job of list(packaged.jobs)) {
        const version = job.result?.dataset ?? job.dataset_version;
        if (job.id && job.result && version === state.offlineGraph?.payload.version) {
          state.replays.set(job.id, { ...job, _dataset: version, replayed: true });
        }
      }
    }
  } catch { /* The web server can supply the graph through its API as well. */ }
  render();
  if (state.config.enabled) connect();
}

start();




