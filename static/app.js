/* CH.MLab front end — plain JS, no build step. */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const base = (p) => String(p || "").split(/[\\/]/).pop();
const mediaUrl = (a) => "/media/" + encodeURIComponent(base(a.path));
const thumbUrl = (a) => (a.thumb ? "/thumbs/" + encodeURIComponent(a.thumb) : "");
const fmtS = (s) => (s ? `${(+s).toFixed(1)}s` : "");
const t = (s) => (window.CHM_I18N ? window.CHM_I18N.t(s) : s);

async function api(path, opts = {}) {
  const o = { ...opts };
  if (o.body && !(o.body instanceof FormData)) { o.headers = { "Content-Type": "application/json" }; o.body = JSON.stringify(o.body); }
  const r = await fetch(path, o);
  const txt = await r.text();
  let data; try { data = txt ? JSON.parse(txt) : null; } catch { data = txt; }
  if (!r.ok) throw new Error((data && data.detail) || txt || r.statusText);
  return data;
}
function toast(msg, ms = 3200) { const t = $("#toast"); t.textContent = msg; t.style.display = "block"; clearTimeout(toast._t); toast._t = setTimeout(() => (t.style.display = "none"), ms); }
async function guard(fn, busyMsg) { try { if (busyMsg) toast(busyMsg, 60000); const r = await fn(); if (busyMsg) toast("Done"); return r; } catch (e) { toast("⚠ " + e.message, 7000); } }

const S = {
  project: localStorage.getItem("chm.project") || "default",
  mode: "ref", status: {}, models: null, sizing: null,
  assets: [], kind: "", q: "", allProjects: false,
  refs: [],                 // {asset_id, tag, role, name, kind, thumb}
  first_frame: null, last_frame: null,
  parent: null, timeline_after: null,
  selected: null, jobs: [], timeline: [],
  landscape: true, loras: [],
  join: null,               // {start: asset|null, end: asset|null} seamless continue / lead-in / bridge
  stepsTouched: false, sequences: [],
};

/* ------------------------------------------------------------ status */
async function loadStatus() {
  try { S.status = await api("/api/status"); } catch { S.status = { comfy: false }; }
  const st = S.status, dot = $("#statusPill .dot");
  dot.className = "dot " + (st.comfy ? (st.queue ? "busy" : "ok") : "bad");
  $("#statusText").textContent = st.demo ? "DEMO · no GPU · clips are placeholders" : st.comfy
    ? `${(st.gpu?.name || "GPU").replace(/^cuda:\d+\s*/, "").split(" : ")[0]} · ${st.gpu?.vram_total ?? "?"} GB · RAM ${st.ram?.total ?? "?"} GB · ${st.queue ? "Queue " + st.queue : "Ready"}`
    : "ComfyUI offline";
  const f = st.features || {};
  $('[data-m="text"]').disabled = st.comfy && f.text_only === false;
  $('[data-slot="last_frame"]').style.display = st.comfy && f.last_frame === false ? "none" : "";
  $("#spOn").disabled = st.comfy && !f.sparse;
  const lvMissing = st.comfy && f.lowvram_nodes === false;
  ["#lvOn", "#cfOn"].forEach((x) => { $(x).disabled = lvMissing; if (lvMissing) $(x).checked = false; });
  $("#lvNote").textContent = lvMissing ? "Low VRAM attention / chunk feed-forward aren't in this ComfyUI (they came from a PR build). ComfyUI's own offloading still applies; sparse attention below is in core." : "";
  updateAdvice();
}
function showStatus() {
  const st = S.status;
  const rows = [];
  rows.push(`<h2>System</h2><p>ComfyUI: <b>${st.comfy ? "connected" : "offline"}</b> (${esc(st.comfy_url)})${st.comfy_version ? " · v" + esc(st.comfy_version) : ""}</p>`);
  if (st.error) rows.push(`<p class="err">${esc(st.error)}</p>`);
  rows.push(`<p>ffmpeg: <b>${st.ffmpeg ? "found" : "missing — joining, frames and reframe won't work"}</b></p>`);
  if (st.comfy) {
    rows.push(`<p>GPU: ${esc(st.gpu?.name)} · VRAM ${st.gpu?.vram_free}/${st.gpu?.vram_total} GB free · RAM ${st.ram?.free}/${st.ram?.total} GB free</p>`);
    rows.push(`<p>Missing required nodes: <b>${st.missing_nodes?.length ? esc(st.missing_nodes.join(", ")) : "none"}</b>${st.pytorch ? ` · PyTorch ${esc(st.pytorch)}` : ""}</p>`);
    (st.tips || []).forEach((t) => rows.push(`<p class="hint">Tip: ${esc(t)}</p>`));
    rows.push(`<pre>${esc(JSON.stringify({ optional_nodes: st.optional_nodes, features: st.features }, null, 2))}</pre>`);
  }
  $("#dlgBody").innerHTML = rows.join("");
  $("#dlg").showModal();
}

/* ------------------------------------------------------------ projects */
async function loadProjects() {
  const ps = await api("/api/projects");
  if (!ps.find((p) => p.id === S.project)) S.project = "default";
  $("#project").innerHTML = ps.map((p) => `<option value="${p.id}" ${p.id === S.project ? "selected" : ""}>${esc(p.name)} (${p.count})</option>`).join("");
}

/* ------------------------------------------------------------ library */
async function loadAssets() {
  const qs = new URLSearchParams({ project: S.allProjects ? "all" : S.project });
  if (S.kind === "subjects") qs.set("subjects", "true"); else if (S.kind) qs.set("kind", S.kind);
  if (S.q) qs.set("q", S.q);
  S.assets = await api("/api/assets?" + qs);
  renderAssets();
}
function renderAssets() {
  const g = $("#assetGrid");
  if (!S.assets.length) { g.innerHTML = `<p class="hint" style="grid-column:1/-1">Nothing here yet. Upload images, clips or audio, or generate a clip.</p>`; return; }
  g.innerHTML = S.assets.map((a) => `
    <div class="card ${S.selected?.id === a.id ? "sel" : ""}" draggable="true" data-id="${a.id}" tabindex="0" aria-label="${esc(a.name)}">
      ${a.thumb ? `<img class="th" src="${thumbUrl(a)}" alt="" loading="lazy">` : `<div class="th"></div>`}
      <span class="badge">${a.is_subject ? "Subject" : a.kind[0].toUpperCase() + a.kind.slice(1)}${a.meta?.duration ? " · " + fmtS(a.meta.duration) : ""}</span>
      <div class="quick">
        <button data-q="ref" title="Add as reference">+ Ref</button>
        ${a.kind === "image" ? `<button data-q="first" title="Use as first frame">First</button><button data-q="last" title="Use as last frame">Last</button>` : ""}
        ${a.kind === "video" ? `<button data-q="cont" title="Continue from last frame">Cont.</button>` : ""}
      </div>
      <div class="nm" translate="no" title="${esc(a.name)}">${esc(a.name)}</div>
    </div>`).join("");
}
function assetById(id) { return S.assets.find((a) => a.id === id) || S.timeline.find((a) => a.id === id); }
async function fetchAsset(id) { return assetById(id) || (await api("/api/assets/" + id)); }

/* ------------------------------------------------------------ preview */
async function select(id) {
  const a = await fetchAsset(id); if (!a) return;
  S.selected = a; renderAssets();
  const stage = $("#stage");
  if (a.kind === "video") stage.innerHTML = `<video src="${mediaUrl(a)}" controls playsinline preload="metadata"></video>`;
  else if (a.kind === "audio") stage.innerHTML = `<div style="width:90%"><img src="${thumbUrl(a)}" alt="" style="width:100%;height:auto"><audio src="${mediaUrl(a)}" controls style="width:100%"></audio></div>`;
  else stage.innerHTML = `<img src="${mediaUrl(a)}" alt="${esc(a.name)}">`;
  $("#previewBar").hidden = false;
  $("#pName").textContent = a.name;
  const p = a.meta?.probe || {};
  const chk = a.meta?.check, seams = a.meta?.stitch?.seams;
  $("#pMeta").textContent = [p.width && `${p.width}×${p.height}`, fmtS(a.meta?.duration), a.meta?.seed != null && `seed ${a.meta.seed}`, a.source,
    chk && (chk.verified ? "verified" : "not verified"), chk?.trim && `join trimmed ${chk.trim.total_frames - chk.trim.kept_frames}f`,
    seams && "seams: " + seams.map((x) => `${x.boundary}·${x.label}`).join(", ")].filter(Boolean).join(" · ");
  const acts = [];
  if (a.kind === "video") acts.push(`<button class="go" data-a="cont">Continue</button><button data-a="leadin" title="Make a clip that ends exactly where this one starts">Lead-in</button><button data-a="last">Last frame → library</button><button data-a="here">Frame at playhead</button><button data-a="tl">+ Timeline</button>`);
  if (a.kind === "image") acts.push(`<button class="go" data-a="first">Use as first frame</button><button data-a="lastf">Use as last frame</button>`);
  acts.push(`<button data-a="ref">Use as ref</button>`);
  if (a.kind !== "audio") acts.push(`<select data-a="reframeRatio" aria-label="Reframe ratio">${["9:16", "16:9", "1:1", "4:3", "3:4"].map((r) => `<option>${r}</option>`).join("")}</select><select data-a="reframeMethod" aria-label="Reframe method"><option value="blur">Blur fill</option><option value="crop">Crop</option><option value="pad">Black bars</option></select><button data-a="reframe">Reframe</button>`);
  if (a.meta?.params) acts.push(`<button data-a="reuse">Reuse settings</button>`);
  acts.push(`<button data-a="subject">${a.is_subject ? "Unmark subject" : "Mark as subject"}</button><a class="btn" href="${mediaUrl(a)}" download="${esc(a.name)}">Download</a><button data-a="del">Delete</button>`);
  $("#pActions").innerHTML = acts.join("");
  // lineage
  const full = await api("/api/assets/" + id);
  const lin = full.lineage || { ancestors: [], children: [] };
  const chip = (x) => `<button data-open="${x.id}" translate="no">${esc(x.name.split(" — ")[0])}</button>`;
  $("#pLineage").innerHTML = (lin.ancestors.length ? "From " + lin.ancestors.map(chip).join(" → ") + " → this" : "")
    + (lin.children.length ? `<span style="margin-left:8px">Made from this:</span> ${lin.children.map(chip).join("")}` : "");
}
$("#pLineage").addEventListener("click", (e) => { const b = e.target.closest("[data-open]"); if (b) select(b.dataset.open); });
$("#pActions").addEventListener("click", async (e) => {
  const b = e.target.closest("button"); if (!b) return; const a = S.selected; if (!a) return;
  const act = b.dataset.a;
  if (act === "cont") return continueFrom(a.id);
  if (act === "leadin") { if (!S.timeline.some((x) => x.id === a.id)) await addToTimeline(a.id, true); return startJoin({ start: null, end: a }); }
  if (act === "last") { const f = await guard(() => api(`/api/assets/${a.id}/frame`, { method: "POST", body: {} }), "Extracting last frame…"); if (f) { await loadAssets(); select(f.id); } }
  if (act === "here") { const v = $("#stage video"); const f = await guard(() => api(`/api/assets/${a.id}/frame`, { method: "POST", body: { seconds: v ? v.currentTime : 0 } }), "Grabbing frame…"); if (f) { await loadAssets(); select(f.id); } }
  if (act === "tl") { await addToTimeline(a.id); }
  if (act === "first") setFrame("first_frame", a.id);
  if (act === "lastf") setFrame("last_frame", a.id);
  if (act === "ref") addRef(a.id);
  if (act === "reframe") {
    const ratio = $('[data-a="reframeRatio"]').value, method = $('[data-a="reframeMethod"]').value;
    const n = await guard(() => api(`/api/assets/${a.id}/reframe`, { method: "POST", body: { ratio, method } }), `Reframing to ${ratio}…`);
    if (n) { await loadAssets(); select(n.id); }
  }
  if (act === "reuse") reuse(a.meta.params);
  if (act === "subject") { await api(`/api/assets/${a.id}`, { method: "PATCH", body: { is_subject: !a.is_subject } }); await loadAssets(); select(a.id); }
  if (act === "del") {
    if (!confirm(t(`Delete “${a.name}” from the library? The file is removed too.`))) return;
    await guard(() => api(`/api/assets/${a.id}`, { method: "DELETE" }));
    S.selected = null; $("#stage").innerHTML = `<div class="empty">Select a clip or image</div>`; $("#previewBar").hidden = true;
    await Promise.all([loadAssets(), loadTimeline()]);
  }
});

/* ------------------------------------------------------------ composer: modes, refs, frames */
function setMode(m) {
  const prev = S.mode; S.mode = m;
  if (m === "frames" && S.join) { S.join = null; renderJoin && renderJoin(); fillLengths && S.sizing && fillLengths(); }
  $$("#modeTabs button").forEach((b) => b.classList.toggle("on", b.dataset.m === m));
  $("#framesBox").style.display = m === "frames" ? "" : "none";
  $("#refsBox").style.display = m === "ref" ? "" : "none";
  if (S.models && prev !== m) applyModeModels(m, prev);
  renderRefs(); renderSlots();
}
function nextTag(kind) {
  const pre = { image: "@Image", video: "@Video", audio: "@Audio" }[kind] || "@Image";
  let n = 1; while (S.refs.some((r) => r.tag === pre + n)) n++; return pre + n;
}
async function addRef(id) {
  const a = await fetchAsset(id); if (!a) return;
  if (S.mode !== "ref") setMode("ref");
  if (S.refs.some((r) => r.asset_id === id)) return toast("Already referenced");
  if (a.kind === "video" && S.status.features && !S.status.features.video_refs) return toast("This ComfyUI can't load reference videos (LoadVideo missing).");
  if (a.kind === "audio" && S.status.features && !S.status.features.audio_refs) return toast("This ComfyUI's H3 node doesn't take audio references.");
  const role = a.kind === "video" ? "motion" : a.kind === "audio" ? "sound" : "subject";
  const tag = nextTag(a.kind);
  S.refs.push({ asset_id: id, tag, role, name: a.name.split(" · ")[0].split(" — ")[0], kind: a.kind, thumb: thumbUrl(a) });
  renderRefs();
  const ta = $("#prompt"); if (!ta.value.includes(tag)) { ta.value = (ta.value.trim() ? ta.value.trim() + " " : "") + tag + " "; }
}
function renderRefs() {
  const box = $("#refsBox");
  if (!S.refs.length) { box.innerHTML = `<span class="placeholder">Add references from the Library (+ Ref), or drag cards here. Images keep identity, videos give motion, audio gives sound.</span>`; return; }
  const roles = { image: ["subject", "product", "style", "scene"], video: ["motion", "camera", "continue"], audio: ["sound"] };
  box.innerHTML = S.refs.map((r, i) => `<span class="chip">${r.thumb ? `<img src="${r.thumb}" alt="">` : ""}<b translate="no">${r.tag}</b><span translate="no">${esc(r.name)}</span>
    <select data-i="${i}" aria-label="Role of ${r.tag}">${roles[r.kind].map((x) => `<option ${x === r.role ? "selected" : ""}>${x}</option>`).join("")}</select>
    <button data-rm="${i}" aria-label="Remove ${r.tag}">×</button></span>`).join("");
}
$("#refsBox").addEventListener("change", (e) => { const s = e.target.closest("select[data-i]"); if (s) S.refs[+s.dataset.i].role = s.value; });
$("#refsBox").addEventListener("click", (e) => { const b = e.target.closest("[data-rm]"); if (b) { S.refs.splice(+b.dataset.rm, 1); renderRefs(); } });

async function setFrame(slot, id) {
  if (S.mode !== "frames") setMode("frames");
  S[slot] = id ? await fetchAsset(id) : null;
  // H3 stretches the first frame to the canvas: keep the image's aspect, at the quality's pixel budget
  if (slot === "first_frame" && S.first_frame?.meta?.probe?.width) fitSize(S.first_frame.meta.probe.width, S.first_frame.meta.probe.height);
  renderSlots();
}
function renderSlots() {
  $$(".slot").forEach((el) => {
    const a = S[el.dataset.slot];
    const label = el.dataset.slot === "first_frame" ? "First frame" : "Last frame <i>(optional)</i>";
    el.innerHTML = a ? `<img src="${thumbUrl(a) || mediaUrl(a)}" alt=""><span>${label}<em translate="no">${esc(a.name)}</em>${S.parent && el.dataset.slot === "first_frame" ? `<em>Continuing a clip · will join the timeline after it</em>` : ""}</span><button class="ghost small" data-clear="${el.dataset.slot}">Clear</button>`
      : `<span>${label}<em>${el.dataset.slot === "first_frame" ? "Drop an image, or use Continue on a clip" : "Drop an image"}</em></span>`;
  });
}
$("#framesBox").addEventListener("click", (e) => { const b = e.target.closest("[data-clear]"); if (b) { S[b.dataset.clear] = null; if (b.dataset.clear === "first_frame") { S.parent = null; S.timeline_after = null; } renderSlots(); } });

async function continueFrom(clipId, style) {
  const clip = await fetchAsset(clipId);
  if (!S.timeline.some((x) => x.id === clipId)) await addToTimeline(clipId, true);
  const seamless = style !== "frame" && S.status.features?.seamless !== false;
  if (seamless) return startJoin({ start: clip, end: null });
  const f = await guard(() => api(`/api/assets/${clipId}/frame`, { method: "POST", body: {} }), "Taking the last frame…");
  if (!f) return;
  if (!S.timeline.some((x) => x.id === clipId)) await addToTimeline(clipId, true);
  await loadAssets();
  setMode("frames");
  S.first_frame = f; S.last_frame = null; S.parent = clipId; S.timeline_after = clipId;
  const p = clip.meta?.probe; if (p?.width) matchSize(p.width, p.height);
  renderSlots();
  $("#prompt").value = ""; $("#prompt").focus();
  toast("Continue: describe what happens next, then Generate.");
}

/* seamless joins: the end of one clip (and/or the start of another) is pinned with its motion and sound */
async function startJoin(join) {
  S.join = join;
  if (S.mode === "frames" || (S.mode === "ref" && !S.refs.length)) setMode("text");
  const src = join.start || join.end, p = src?.meta?.probe;
  if (p?.width) matchSize(p.width, p.height);
  if (join.start && join.end) toast("Bridge: describe how the first clip gets to the second, then Generate.");
  else if (join.start) toast("Seamless continue: describe what happens next. Motion and sound carry over.");
  else toast("Lead-in: describe what happens before this clip. It will end exactly where the clip starts.");
  renderJoin(); fillLengths();
  $("#prompt").value = ""; $("#prompt").focus();
}
function clearJoin() { S.join = null; renderJoin(); fillLengths(); }
function renderJoin() {
  const el = $("#joinBox"), j = S.join;
  if (!j) { el.hidden = true; el.innerHTML = ""; return; }
  const I = window.CHM_I18N, L = I ? I.join[I.lang] : null, nm = (a) => esc(a.name.split(" — ")[0]);
  const kindEn = j.start && j.end ? "Bridge" : j.start ? "Seamless continue" : "Lead-in";
  const kind = I ? I.joinKind(kindEn) : kindEn;
  const J = L || { bridge: (a, b) => `from the end of <b>${a}</b> to the start of <b>${b}</b>`, cont: (a) => `from the end of <b>${a}</b> — its last 1.6 s of motion and sound are carried over`, lead: (b) => `into the start of <b>${b}</b>`, after: "The new clip goes right after it on the timeline.", before: "The new clip goes right before it on the timeline." };
  const what = j.start && j.end ? J.bridge(nm(j.start), nm(j.end)) : j.start ? J.cont(nm(j.start)) : J.lead(nm(j.end));
  el.hidden = false;
  el.innerHTML = `${(j.start || j.end).thumb ? `<img src="${thumbUrl(j.start || j.end)}" alt="">` : ""}<div translate="no"><b>${kind}</b><span>${what}${J.sep || ". "}${j.start ? J.after : J.before}</span></div>
    ${j.start && !j.end ? `<button class="ghost small" id="joinFrame">Use last frame only</button>` : ""}<button class="ghost small" id="joinClear">Cancel</button>`;
  $("#joinClear").onclick = clearJoin;
  if ($("#joinFrame")) $("#joinFrame").onclick = () => { const id = j.start.id; clearJoin(); continueFrom(id, "frame"); };
}
window.addEventListener("chm:lang", () => { renderJoin(); updateFast(); });
function reuse(params) {
  if (!params) return;
  setMode(params.mode || "ref");
  $("#prompt").value = params.prompt || "";
  $("#autoFormat").checked = params.auto_format !== false;
  matchSize(params.width, params.height, params.frames);
  $("#steps").value = params.steps; $("#seed").value = params.seed; $("#shiftV").value = params.shift_video; $("#shiftA").value = params.shift_audio;
  $("#audio").checked = params.audio !== false;
  if (params.models) { setSel("#mUnet", params.models.unet); setSel("#mClip", params.models.clip); setSel("#mVaeV", params.models.vae_video); setSel("#mVaeA", params.models.vae_audio); }
  S.loras = (params.loras || []).map((l) => ({ ...l })); renderLoras();
  toast("Settings loaded (seed kept — set -1 for a new one).");
}

/* ------------------------------------------------------------ @ autocomplete */
const ta = $("#prompt"), menu = $("#atMenu");
ta.addEventListener("input", () => {
  const before = ta.value.slice(0, ta.selectionStart);
  const m = before.match(/@(\w*)$/);
  const opts = S.mode === "ref" ? S.refs.map((r) => ({ tag: r.tag, label: `${r.tag} · ${r.name}` })) : S.mode === "frames" ? [{ tag: "@Image1", label: "@Image1 · first frame" }, ...(S.last_frame ? [{ tag: "@Image2", label: "@Image2 · last frame" }] : [])] : [];
  const list = m ? opts.filter((o) => o.tag.toLowerCase().startsWith("@" + m[1].toLowerCase())) : [];
  if (!list.length) { menu.hidden = true; return; }
  menu.innerHTML = list.map((o, i) => `<button type="button" data-tag="${o.tag}" class="${i ? "" : "on"}">${esc(o.label)}</button>`).join("");
  menu.hidden = false;
});
menu.addEventListener("mousedown", (e) => { const b = e.target.closest("[data-tag]"); if (b) { e.preventDefault(); insertTag(b.dataset.tag); } });
ta.addEventListener("keydown", (e) => { if (!menu.hidden && (e.key === "Enter" || e.key === "Tab")) { const b = $("button.on", menu); if (b) { e.preventDefault(); insertTag(b.dataset.tag); } } if (e.key === "Escape") menu.hidden = true; });
ta.addEventListener("blur", () => setTimeout(() => (menu.hidden = true), 150));
function insertTag(tag) {
  const pos = ta.selectionStart, before = ta.value.slice(0, pos).replace(/@\w*$/, tag + " ");
  ta.value = before + ta.value.slice(pos); ta.selectionStart = ta.selectionEnd = before.length; menu.hidden = true; ta.focus();
}

/* ------------------------------------------------------------ drag and drop */
document.addEventListener("dragstart", (e) => { const c = e.target.closest(".card"); if (c) e.dataTransfer.setData("text/chm-asset", c.dataset.id); });
function dropZone(el, onAsset) {
  el.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("text/chm-asset")) { e.preventDefault(); el.classList.add("drag"); } });
  el.addEventListener("dragleave", () => el.classList.remove("drag"));
  el.addEventListener("drop", (e) => { const id = e.dataTransfer.getData("text/chm-asset"); el.classList.remove("drag"); if (id) { e.preventDefault(); onAsset(id); } });
}
dropZone($("#refsBox"), addRef);
dropZone($("#prompt"), (id) => (S.mode === "frames" ? setFrame("first_frame", id) : addRef(id)));
$$(".slot").forEach((s) => dropZone(s, (id) => setFrame(s.dataset.slot, id)));
const lib = $("#library");
lib.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("Files")) { e.preventDefault(); lib.classList.add("drop"); } });
lib.addEventListener("dragleave", (e) => { if (!lib.contains(e.relatedTarget)) lib.classList.remove("drop"); });
lib.addEventListener("drop", (e) => { if (e.dataTransfer.files.length) { e.preventDefault(); lib.classList.remove("drop"); uploadFiles(e.dataTransfer.files); } });
async function uploadFiles(files) {
  const fd = new FormData(); [...files].forEach((f) => fd.append("files", f)); fd.append("project", S.project);
  const r = await guard(() => api("/api/upload", { method: "POST", body: fd }), `Uploading ${files.length} file(s)…`);
  if (r) { await loadAssets(); select(r[0].id); }
}
$("#uploadInput").addEventListener("change", (e) => { if (e.target.files.length) uploadFiles(e.target.files); e.target.value = ""; });

$("#assetGrid").addEventListener("click", (e) => {
  const c = e.target.closest(".card"); if (!c) return; const q = e.target.closest("[data-q]");
  if (!q) return select(c.dataset.id);
  e.stopPropagation();
  ({ ref: () => addRef(c.dataset.id), first: () => setFrame("first_frame", c.dataset.id), last: () => setFrame("last_frame", c.dataset.id), cont: () => continueFrom(c.dataset.id) })[q.dataset.q]();
});
$("#assetGrid").addEventListener("keydown", (e) => { if (e.key === "Enter") { const c = e.target.closest(".card"); if (c) select(c.dataset.id); } });

/* ------------------------------------------------------------ size / length */
function fillSizing() {
  $("#ratio").innerHTML = S.sizing.ratios.map((r) => `<option ${r === "16:9" ? "selected" : ""}>${r}</option>`).join("");
  fillLengths();
}
function fillLengths() {
  const pins = S.join ? (S.join.start ? 1 : 0) + (S.join.end ? 1 : 0) : 0;
  const cur = +$("#length").value || 124;
  let opts;
  if (pins) {
    // shown seconds; the 39 pinned frames per joined clip are generated too, then trimmed (trained max 362)
    const max = Math.floor((362 - 39 * pins) / 24);
    opts = []; for (let sec = 4; sec <= max; sec++) opts.push({ frames: sec * 24, label: `${sec}s shown` });
  } else opts = S.sizing.lengths.map((l) => ({ frames: l.frames, label: `${l.seconds}s · ${l.frames}f` }));
  $("#length").innerHTML = opts.map((o) => `<option value="${o.frames}">${o.label}</option>`).join("");
  const best = opts.reduce((a, o) => (Math.abs(o.frames - cur) < Math.abs(a.frames - cur) ? o : a), opts[0]);
  $("#length").value = best.frames;
}
let SIZE = { width: 1344, height: 768 };
async function recalc() {
  const tier = $("#tier").value;
  if (tier === "custom") FIT = null;
  $("#customSize").hidden = tier !== "custom"; $("#sizeLabel").hidden = tier === "custom";
  if (tier === "custom") { SIZE = { width: +$("#cw").value || 1344, height: +$("#ch").value || 768 }; }
  const body = tier === "custom" ? { width: SIZE.width, height: SIZE.height }
    : FIT && S.mode === "frames" ? { fit_width: FIT.w, fit_height: FIT.h, tier } : { ratio: $("#ratio").value, tier };
  const r = await api("/api/sizing", { method: "POST", body: { ...body, seconds: +$("#length").value / 24, vram_gb: S.status.gpu?.vram_total, ram_gb: S.status.ram?.total } });
  SIZE = { width: r.width, height: r.height };
  if (tier !== "custom") { $("#cw").value = r.width; $("#ch").value = r.height; }
  $("#sizeLabel").textContent = `${r.width}×${r.height} · ${r.megapixels} MP${FIT && S.mode === "frames" ? " · fitted to image" : ""}`;
  if (!S.shiftTouched) { $("#shiftV").value = r.shift.video; $("#shiftA").value = r.shift.audio; }
  renderAdvice(r.advice);
  const pr = S.sizing.presets[tier];
  // sparse attention stays as the user set it (on by default: the core-node 12 GB recipe)
}
let FIT = null;  // {w, h} of the input image the canvas is fitted to
function fitSize(w, h) {
  FIT = { w, h };
  if ($("#tier").value === "custom") $("#tier").value = "standard";
  recalc.silent = true; recalc().finally(() => (recalc.silent = false));
}
function matchSize(w, h, frames) {
  FIT = null;
  // lock to a clip/image's own size so a continued shot keeps its framing
  $("#tier").value = "custom"; $("#cw").value = Math.round(w / 32) * 32; $("#ch").value = Math.round(h / 32) * 32;
  if (frames) $("#length").value = frames;
  recalc.silent = true; recalc().finally(() => (recalc.silent = false));
}
function renderAdvice(list) { $("#advice").innerHTML = (list || []).map((t) => `<p>⚠ ${esc(t)}</p>`).join(""); }
function updateAdvice() { if (S.sizing) { recalc.silent = true; recalc().finally(() => (recalc.silent = false)); } }
["#tier", "#ratio", "#length", "#cw", "#ch"].forEach((s) => $(s).addEventListener("change", recalc));
$("#sizeLabel").addEventListener("click", () => { $("#tier").value = "custom"; recalc(); });
$("#swap").addEventListener("click", () => {
  if ($("#tier").value === "custom") { const w = $("#cw").value; $("#cw").value = $("#ch").value; $("#ch").value = w; }
  else { const [a, b] = $("#ratio").value.split(":"); const sw = `${b}:${a}`; if ([...$("#ratio").options].some((o) => o.value === sw)) $("#ratio").value = sw; }
  recalc();
});

/* ------------------------------------------------------------ models / advanced */
function setSel(sel, v) { const el = $(sel); if (v && ![...el.options].some((o) => o.value === v)) el.insertAdjacentHTML("beforeend", `<option>${esc(v)}</option>`); if (v) el.value = v; }
async function loadModels() {
  try { S.models = await api("/api/models"); } catch (e) { $("#advNote").textContent = "Model lists need ComfyUI running."; return; }
  const m = S.models, opt = (xs) => xs.map((x) => `<option>${esc(x)}</option>`).join("");
  $("#mUnet").innerHTML = opt(m.unet); $("#mClip").innerHTML = opt(m.clip); $("#mVaeV").innerHTML = opt(m.vae); $("#mVaeA").innerHTML = opt(m.vae);
  $("#sampler").innerHTML = opt(m.samplers.length ? m.samplers : ["euler"]); $("#scheduler").innerHTML = opt(m.schedulers.length ? m.schedulers : ["simple"]);
  setSel("#sampler", "euler"); setSel("#scheduler", "simple");
  setSel("#mClip", m.defaults.clip); setSel("#mVaeV", m.defaults.vae_video); setSel("#mVaeA", m.defaults.vae_audio);
  $("#spMethod").innerHTML = opt(m.sparse_methods?.length ? m.sparse_methods : ["sla"]); setSel("#spMethod", (m.sparse_methods || []).includes("sla") ? "sla" : m.sparse_methods?.[0]);
  applyModeModels(S.mode, null);
}
function applyModeModels(mode, prev) {
  const d = S.models?.defaults; if (!d) return;
  const want = mode === "ref" ? d.unet_ref2va : d.unet_fl2va;
  const other = mode === "ref" ? d.unet_fl2va : d.unet_ref2va;
  const cur = $("#mUnet").value;
  if (!prev || cur === other || !cur) setSel("#mUnet", want);
  const loraWant = mode === "ref" ? d.lora_ref2va : d.lora_fl2va, loraOther = mode === "ref" ? d.lora_fl2va : d.lora_ref2va;
  if (!prev) S.loras = loraWant ? [{ name: loraWant, strength: 1 }] : [];
  else S.loras = S.loras.map((l) => (l.name === loraOther && loraWant ? { ...l, name: loraWant } : l));
  renderLoras();
  const missing = [];
  if (!want) missing.push(mode === "ref" ? "a ref2va diffusion model" : "an fl2va diffusion model");
  if (!loraWant) missing.push("the Turbo 4-step LoRA (runs will need ~20 steps without it)");
  $("#advNote").textContent = missing.length ? "Not found in ComfyUI: " + missing.join("; ") + "." : "";
}
function loraSteps() {
  for (const l of S.loras) { if (!l.name || !+l.strength) continue; const m = l.name.match(/(\d+)\s*-?\s*step/i); if (m) return +m[1]; if (/turbo|lightning|lightx2v|distill/i.test(l.name)) return 8; }
  return null;
}
function updateFast() {
  const n = loraSteps(), el = $("#fastLine");
  if (n) { el.textContent = `Fast generation: ${n} steps`; el.className = "fast on"; if (!S.stepsTouched) $("#steps").value = n; }
  else { el.textContent = "Fast generation off · no Turbo LoRA · 20 steps"; el.className = "fast off"; if (!S.stepsTouched) $("#steps").value = 20; }
}
function renderLoras() {
  const all = S.models?.lora || [];
  $("#loraRows").innerHTML = S.loras.map((l, i) => `<div class="loraRow"><select data-li="${i}" aria-label="LoRA ${i + 1}">${[...new Set([l.name, ...all])].map((x) => `<option ${x === l.name ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>
    <input type="number" step="0.05" value="${l.strength}" data-ls="${i}" aria-label="Strength"><button class="ghost small" data-lr="${i}" aria-label="Remove LoRA">×</button></div>`).join("") || `<p class="hint">No LoRA. Turbo LoRA off → raise steps to ~20.</p>`;
  updateFast();
}
$("#loraRows").addEventListener("change", (e) => { const t = e.target; if (t.dataset.li) S.loras[+t.dataset.li].name = t.value; if (t.dataset.ls) S.loras[+t.dataset.ls].strength = +t.value; updateFast(); });
$("#steps").addEventListener("input", () => (S.stepsTouched = true));
["#shiftV", "#shiftA"].forEach((x) => $(x).addEventListener("input", () => (S.shiftTouched = true)));
$("#loraRows").addEventListener("click", (e) => { const b = e.target.closest("[data-lr]"); if (b) { S.loras.splice(+b.dataset.lr, 1); renderLoras(); } });
$("#addLora").addEventListener("click", () => { const all = S.models?.lora || []; if (!all.length) return toast("No LoRA files found in ComfyUI"); S.loras.push({ name: all[0], strength: 1 }); renderLoras(); });
$("#advToggle").addEventListener("click", () => { const a = $("#advanced"); a.hidden = !a.hidden; $("#advToggle").textContent = a.hidden ? "Advanced ▾" : "Advanced ▴"; });

/* ------------------------------------------------------------ generate */
function request() {
  return {
    project: S.project, mode: S.mode, prompt: $("#prompt").value, auto_format: $("#autoFormat").checked,
    refs: S.refs.map(({ asset_id, tag, role, name }) => ({ asset_id, tag, role, name })),
    first_frame: S.mode === "frames" ? S.first_frame?.id : null, last_frame: S.mode === "frames" ? S.last_frame?.id : null,
    width: SIZE.width, height: SIZE.height, frames: +$("#length").value,
    seed: +$("#seed").value, steps: +$("#steps").value, sampler: $("#sampler").value || "euler", scheduler: $("#scheduler").value || "simple",
    shift_video: +$("#shiftV").value, shift_audio: +$("#shiftA").value, audio: $("#audio").checked, ref_image_size: $("#refSize").value,
    models: { unet: $("#mUnet").value, clip: $("#mClip").value, vae_video: $("#mVaeV").value, vae_audio: $("#mVaeA").value },
    loras: S.loras,
    sparse: { on: $("#spOn").checked && !$("#spOn").disabled, method: $("#spMethod").value || "sla", keep_percent: +$("#spKeep").value, start_percent: +$("#spStart").value },
    lowvram_attention: { on: $("#lvOn").checked, head_chunks: +$("#lvChunks").value },
    chunk_ff: { on: $("#cfOn").checked, chunks: +$("#cfChunks").value, seq_threshold: +$("#cfSeq").value },
    parent: S.mode === "frames" ? S.parent : null,
    timeline_after: S.join?.start ? S.join.start.id : S.mode === "frames" ? S.timeline_after : null,
    timeline_before: S.join && !S.join.start ? S.join.end.id : null,
    pin_start: S.join?.start?.id || null, pin_end: S.join?.end?.id || null,
    shown_frames: S.join ? +$("#length").value : null,
    count: +$("#count").value,
  };
}
$("#generate").addEventListener("click", async () => {
  if (!S.status.comfy) return toast("ComfyUI is offline. Start ComfyUI, then try again.");
  if (S.mode === "frames" && !S.first_frame && !S.join) return toast("Add a first frame (drop an image or use Continue).");
  if (S.mode === "ref" && !S.refs.length) return toast("Add at least one reference.");
  if (!$("#prompt").value.trim()) return toast("Write a prompt first.");
  const r = await guard(() => api("/api/generate", { method: "POST", body: request() }));
  if (r) { toast(`Queued ${r.jobs.length} take(s)`); S.parent = null; S.timeline_after = null; S.join = null; renderJoin(); fillLengths(); renderSlots(); pollJobs(); }
});
$("#showGraph").addEventListener("click", async () => {
  const r = await guard(() => api("/api/graph", { method: "POST", body: request() })); if (!r) return;
  const blob = new Blob([JSON.stringify(r.graph, null, 2)], { type: "application/json" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "chmlab_h3_api.json"; a.click();
  if (r.info.skipped?.length) toast("Skipped: " + r.info.skipped.join("; "), 6000);
});

/* ------------------------------------------------------------ history */
let lastDone = new Set(), jobsLoaded = false;
async function pollJobs() {
  try { S.jobs = await api("/api/jobs?project=" + encodeURIComponent(S.project) + "&limit=30"); } catch { return; }
  const done = new Set(S.jobs.filter((j) => j.status === "done").map((j) => j.id));
  const fresh = [...done].filter((id) => !lastDone.has(id));
  if (jobsLoaded && fresh.length) { await Promise.all([loadAssets(), loadTimeline()]); const j = S.jobs.find((x) => x.id === fresh[0]); if (j?.result?.asset) select(j.result.asset); }
  lastDone = done; jobsLoaded = true;
  renderJobs();
}
function renderJobs() {
  const el = $("#jobList");
  if (!S.jobs.length) { el.innerHTML = `<p class="hint">Your generations show up here.</p>`; return; }
  el.innerHTML = S.jobs.map((j) => {
    const p = j.params || {}, title = esc((p.prompt || "").slice(0, 90) || "(no prompt)");
    const size = p.width ? `${p.width}×${p.height} · ${((p.shown_frames || p.frames) / 24).toFixed(1)}s` : "";
    if (j.status === "done" && j.result?.asset) {
      const a = { id: j.result.asset, thumb: `${j.id}.jpg` };
      const tags = [(j.info?.pins || []).length ? (j.info.pins.length > 1 ? "bridge" : p.pin_start ? "seamless" : "lead-in") : "", p.segment ? `segment ${p.segment}` : "", j.result?.check && !j.result.check.verified ? "not verified" : ""].filter(Boolean).join(" · ");
      return `<div class="job"><img src="${thumbUrl(a)}" alt="" data-open="${a.id}"><div class="body"><span class="t" translate="no">${title}</span><span class="hint">${size} · seed ${p.seed ?? "?"}${tags ? " · " + tags : ""}</span>
        <div class="acts"><button class="go small" data-j="cont" data-id="${a.id}">Continue</button><button class="small" data-j="ref" data-id="${a.id}">Use as ref</button><button class="small" data-j="tl" data-id="${a.id}">+ Timeline</button></div></div></div>`;
    }
    if (j.status === "failed" || j.status === "cancelled") return `<div class="job failed"><div class="body"><b>${j.status === "failed" ? "Failed" : "Cancelled"}</b><span class="t" translate="no">${title}</span>${j.error ? `<span class="err">${esc(j.error)}</span>` : ""}<div class="acts"><button class="small" data-j="retry" data-jid="${j.id}">Load settings</button></div></div></div>`;
    const pct = Math.round((j.progress || 0) * 100);
    return `<div class="job"><div class="body"><div class="row between"><b>${j.status === "queued" ? "Queued" : "Generating…"}</b><span class="hint">${pct}%</span></div>
      <div class="bar"><i style="width:${pct}%"></i></div><span class="hint">${esc(j.step || "")}</span><span class="t" translate="no">${title}</span><span class="hint">${size}</span>
      <div class="acts"><button class="small" data-j="cancel" data-jid="${j.id}">Cancel</button></div></div></div>`;
  }).join("");
}
$("#jobList").addEventListener("click", async (e) => {
  const o = e.target.closest("[data-open]"); if (o) return select(o.dataset.open);
  const b = e.target.closest("[data-j]"); if (!b) return;
  const k = b.dataset.j, id = b.dataset.id;
  if (k === "cont") continueFrom(id);
  if (k === "ref") addRef(id);
  if (k === "tl") addToTimeline(id);
  if (k === "cancel") { await guard(() => api(`/api/jobs/${b.dataset.jid}/cancel`, { method: "POST" })); pollJobs(); }
  if (k === "retry") { const j = S.jobs.find((x) => x.id === b.dataset.jid); reuse(j?.params); }
});

/* ------------------------------------------------------------ timeline */
async function loadTimeline() { S.timeline = await api(`/api/projects/${S.project}/timeline`); renderTimeline(); }
async function saveTimeline(ids) { S.timeline = await api(`/api/projects/${S.project}/timeline`, { method: "PUT", body: { asset_ids: ids } }); renderTimeline(); }
async function addToTimeline(id, quiet) { await saveTimeline([...S.timeline.map((a) => a.id), id]); if (!quiet) toast("Added to timeline"); }
function renderTimeline() {
  const total = S.timeline.reduce((s, a) => s + (a.meta?.duration || 0), 0);
  $("#tlInfo").textContent = S.timeline.length ? `${S.timeline.length} clips · ${total.toFixed(1)}s` : "Add clips with + Timeline, or Continue a clip to chain shots.";
  const seam = (i) => (S.lastSeams && S.lastSeams.ids[i] === S.timeline[i]?.id && S.lastSeams.ids[i + 1] === S.timeline[i + 1]?.id) ? S.lastSeams.list[i] : null;
  $("#track").innerHTML = S.timeline.map((a, i) => {
    const w = Math.max(120, (a.meta?.duration || 5) * 26);
    const sm = seam(i);
    const between = i < S.timeline.length - 1 && a.kind === "video" && S.timeline[i + 1].kind === "video"
      ? `<button class="bridge ${sm ? (sm.label === "smooth" ? "ok" : "warn") : ""}" data-t="b" data-i="${i}" title="${sm ? "Last export: " + sm.label + ". " : ""}Generate a bridge between these clips" aria-label="Bridge clip ${i + 1} and ${i + 2}">⟷</button>` : "";
    return `<div class="clip" style="width:${w}px" data-open="${a.id}" title="${esc(a.name)}">${a.thumb ? `<img src="${thumbUrl(a)}" alt="">` : ""}<span class="lbl" translate="no">${esc(a.name.split(" — ")[0])}</span><span class="dur">${fmtS(a.meta?.duration)}</span>
      <span class="ctl"><button data-t="l" data-i="${i}" aria-label="Move left">←</button><button data-t="r" data-i="${i}" aria-label="Move right">→</button><button data-t="x" data-i="${i}" aria-label="Remove from timeline">✕</button></span></div>${between}`;
  }).join("") + `<button class="add" id="contLast" ${S.timeline.length ? "" : "disabled"}>+ Continue last clip</button>`;
}
$("#track").addEventListener("click", async (e) => {
  if (e.target.id === "contLast") return S.timeline.length && continueFrom(S.timeline[S.timeline.length - 1].id);
  const b = e.target.closest("[data-t]");
  if (b) {
    e.stopPropagation(); const ids = S.timeline.map((a) => a.id), i = +b.dataset.i;
    if (b.dataset.t === "b") return startJoin({ start: S.timeline[i], end: S.timeline[i + 1] });
    if (b.dataset.t === "x") ids.splice(i, 1);
    if (b.dataset.t === "l" && i > 0) [ids[i - 1], ids[i]] = [ids[i], ids[i - 1]];
    if (b.dataset.t === "r" && i < ids.length - 1) [ids[i + 1], ids[i]] = [ids[i], ids[i + 1]];
    return saveTimeline(ids);
  }
  const c = e.target.closest("[data-open]"); if (c) select(c.dataset.open);
});
$("#exportBtn").addEventListener("click", async () => {
  if (S.timeline.length < 2) return toast("Put at least two clips on the timeline.");
  const ids = S.timeline.map((a) => a.id);
  const r = await guard(() => api("/api/stitch", { method: "POST", body: { asset_ids: ids, crossfade: +$("#xfade").value, project: S.project } }), "Joining clips…");
  if (r) {
    const seams = r.meta?.stitch?.seams || [];
    S.lastSeams = { ids, list: seams }; renderTimeline();
    const bad = seams.filter((x) => x.label === "visible change").map((x) => x.boundary);
    toast(bad.length ? `Exported. Visible change at join ${bad.join(", ")} — try ⟷ Bridge there.` : "Exported. All joins look smooth.", 6000);
    await loadAssets(); select(r.id);
  }
});

/* ------------------------------------------------------------ long video (sequences) */
function shotRow(sh, i) {
  const secs = []; for (let k = 4; k <= 15; k++) secs.push(k);
  return `<div class="shot" data-i="${i}"><b>${i + 1}</b><textarea aria-label="Shot ${i + 1} prompt" placeholder="What happens in this shot…">${esc(sh.prompt)}</textarea>
    <select aria-label="Seconds">${secs.map((k) => `<option value="${k}" ${k === sh.seconds ? "selected" : ""}>${k}s</option>`).join("")}</select>
    <select aria-label="Join" ${i === 0 ? "disabled" : ""}>${i === 0 ? `<option>Start</option>` : `<option value="continue" ${sh.join !== "cut" ? "selected" : ""}>Continue</option><option value="cut" ${sh.join === "cut" ? "selected" : ""}>Cut</option>`}</select>
    <button type="button" class="ghost" data-del="${i}" aria-label="Remove shot ${i + 1}">×</button></div>`;
}
S.shots = [{ prompt: "", seconds: 8, join: "start" }, { prompt: "", seconds: 8, join: "continue" }];
function readShots() { return $$("#shotRows .shot").map((r, i) => ({ prompt: $("textarea", r).value, seconds: +$$("select", r)[0].value, join: i ? $$("select", r)[1].value : "start" })); }
function renderShots() { $("#shotRows").innerHTML = S.shots.map(shotRow).join(""); shotTotal(); }
$("#seqOpen").addEventListener("click", () => {
  const p = $("#prompt").value.trim(); if (p && !S.shots[0].prompt) S.shots[0].prompt = p;
  renderShots(); $("#seqDlg").showModal();
});
function shotTotal() {
  const sh = readShots();
  const capped = sh.filter((x, i) => i && x.join !== "cut" && x.seconds > 13).length;
  const total = sh.reduce((t, x, i) => t + (i && x.join !== "cut" ? Math.min(x.seconds, 13) : x.seconds), 0);
  $("#seqTotal").textContent = `${sh.length} shots · about ${total}s${capped ? ` · ${capped} continued shot(s) capped at 13s` : ""}`;
}
// update in place: re-rendering while typing would drop focus and text
$("#shotRows").addEventListener("input", () => { S.shots = readShots(); shotTotal(); });
$("#shotRows").addEventListener("change", () => { S.shots = readShots(); shotTotal(); });
$("#shotRows").addEventListener("click", (e) => { const b = e.target.closest("[data-del]"); if (b && S.shots.length > 1) { S.shots = readShots(); S.shots.splice(+b.dataset.del, 1); renderShots(); } });
$("#shotAdd").addEventListener("click", () => { S.shots = readShots(); if (S.shots.length < 32) S.shots.push({ prompt: "", seconds: 8, join: "continue" }); renderShots(); });
$("#seqStart").addEventListener("click", async () => {
  S.shots = readShots();
  if (S.shots.some((x) => !x.prompt.trim())) return toast("Every shot needs a prompt.");
  const base = request(); delete base.pin_start; delete base.pin_end; base.count = 1;
  if (base.mode !== "ref" || !S.refs.length) base.mode = "text";  // frame mode / empty reference set run as Text
  const r = await guard(() => api("/api/sequences", { method: "POST", body: { base, shots: S.shots, assemble: $("#seqAssemble").checked, crossfade: 0 } }));
  if (r) { $("#seqDlg").close(); toast("Long video started. Segments render one after another."); loadSequences(); pollJobs(); }
});
async function loadSequences() {
  try { S.sequences = await api("/api/sequences?project=" + encodeURIComponent(S.project)); } catch { return; }
  $("#seqList").innerHTML = S.sequences.slice(0, 3).map((q) => {
    const n = q.spec.shots.length, done = q.assets.length;
    const bar = q.spec.shots.map((_, i) => `<i class="${i < done ? "done" : i === done && q.status === "running" ? "now" : ""}"></i>`).join("");
    const label = { running: `Rendering segment ${Math.min(done + 1, n)} of ${n}`, assembling: "Joining segments…", done: `Done · ${n} segments`, paused: "Paused", cancelled: "Cancelled" }[q.status] || q.status;
    return `<div class="seq"><div class="row between"><b>Long video</b><span class="hint">${label}</span></div><div class="steps">${bar}</div>
      ${q.error ? `<span class="err">${esc(q.error)}</span>` : ""}${(q.notes || []).map((x) => `<span class="hint">${esc(x)}</span>`).join("")}
      <div class="acts row wrap">${q.status === "running" ? `<button class="small" data-s="cancel" data-sid="${q.id}">Stop</button>` : ""}
      ${q.status === "paused" || q.status === "cancelled" ? `<button class="small go" data-s="resume" data-sid="${q.id}">${q.status === "paused" ? "Retry segment " + (done + 1) : "Resume"}</button>` : ""}
      ${q.result ? `<button class="small go" data-open="${q.result}">Open film</button>` : ""}</div></div>`;
  }).join("");
}
$("#seqList").addEventListener("click", async (e) => {
  const o = e.target.closest("[data-open]"); if (o) return select(o.dataset.open);
  const b = e.target.closest("[data-s]"); if (!b) return;
  await guard(() => api(`/api/sequences/${b.dataset.sid}/${b.dataset.s}`, { method: "POST" }));
  loadSequences(); pollJobs();
});

/* ------------------------------------------------------------ wiring */
$$("#modeTabs button").forEach((b) => b.addEventListener("click", () => !b.disabled && setMode(b.dataset.m)));
$("#kindFilter").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; S.kind = b.dataset.k; $$("#kindFilter button").forEach((x) => x.classList.toggle("on", x === b)); loadAssets(); });
let qT; $("#search").addEventListener("input", (e) => { clearTimeout(qT); qT = setTimeout(() => { S.q = e.target.value.trim(); loadAssets(); }, 250); });
$("#allProjects").addEventListener("change", (e) => { S.allProjects = e.target.checked; loadAssets(); });
$("#project").addEventListener("change", async (e) => { S.project = e.target.value; localStorage.setItem("chm.project", S.project); S.refs = []; S.join = null; renderRefs(); renderJoin(); await Promise.all([loadAssets(), loadTimeline(), pollJobs(), loadSequences()]); });
$("#newProject").addEventListener("click", async () => { const name = prompt(t("Project name")); if (!name) return; const r = await api("/api/projects", { method: "POST", body: { name } }); S.project = r.id; localStorage.setItem("chm.project", S.project); await loadProjects(); await Promise.all([loadAssets(), loadTimeline(), pollJobs()]); });
$("#statusPill").addEventListener("click", showStatus);

(async function init() {
  S.sizing = await api("/api/sizing");
  fillSizing();
  await loadStatus();
  if (S.status.default_tier) $("#tier").value = S.status.default_tier;  // 12 GB cards start at 0.6 MP
  await loadProjects();
  setMode("ref");
  await Promise.all([loadModels(), loadAssets(), loadTimeline(), pollJobs(), loadSequences()]);
  await recalc(); updateFast();
  setInterval(() => { if (S.jobs.some((j) => j.status === "queued" || j.status === "running")) pollJobs(); }, 1500);
  setInterval(async () => {
    const was = JSON.stringify(S.sequences.map((q) => [q.status, q.assets.length]));
    if (S.sequences.some((q) => q.status === "running" || q.status === "assembling")) { await loadSequences(); if (JSON.stringify(S.sequences.map((q) => [q.status, q.assets.length])) !== was) { pollJobs(); loadAssets(); loadTimeline(); } }
  }, 2000);
  setInterval(loadStatus, 10000);
})();
