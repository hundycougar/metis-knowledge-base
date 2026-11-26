(function () {
  "use strict";

  const SDK = window.__HERMES_PLUGIN_SDK__;
  const { React } = SDK;
  const h = React.createElement;
  const API = "/api/plugins/personal-assistant";

  const STYLE = [
    ".metis-wrap{width:100%;color:inherit}",
    ".metis-split{display:grid;grid-template-columns:minmax(16rem,21rem) minmax(0,1fr);gap:1.25rem;align-items:start}",
    "@media (max-width:60rem){.metis-split{grid-template-columns:1fr}}",
    ".metis-index{position:sticky;top:.5rem;display:grid;grid-template-columns:minmax(0,1fr);gap:.6rem;min-width:0}",
    ".metis-list{display:grid;gap:.1rem;max-height:30rem;overflow-y:auto;margin:0 -.35rem;padding:.1rem .35rem}",
    ".metis-item{width:100%;text-align:left;border:0;background:none;color:inherit;font:inherit;cursor:pointer;",
    "display:grid;gap:.15rem;border-radius:.5rem;padding:.5rem .6rem}",
    ".metis-item:hover{background:rgba(127,127,127,.14)}",
    ".metis-item[aria-current=true]{background:rgba(127,127,127,.24)}",
    ".metis-item-title{font-size:.875rem;font-weight:600;line-height:1.35;color:inherit}",
    ".metis-item-sub{font-size:.75rem;line-height:1.45;opacity:.65;color:inherit}",
    ".metis-item mark{background:rgba(170,182,255,.3);color:inherit;border-radius:.15rem;padding:0 .1rem}",
    ".metis-scroll{display:grid;gap:.35rem;max-height:30rem;overflow-y:auto;margin:0 -.35rem;padding:.1rem .35rem}",
    ".metis-pane{border-radius:.75rem;padding:1.25rem 1.5rem;display:grid;gap:.75rem;align-content:start;min-height:28rem;border:1px solid rgba(127,127,127,.2);background:rgba(127,127,127,.04)}",
    ".metis-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.75rem}",
    ".metis-doc{border-radius:.75rem;padding:1.75rem 2rem;min-height:32rem;display:flex;flex-direction:column;gap:.85rem;border:1px solid rgba(127,127,127,.2);background:rgba(127,127,127,.04)}",
    ".metis-doc-title{width:100%;border:0;background:transparent;outline:none;padding:0;color:inherit;font:inherit;",
    "font-size:1.6rem;font-weight:650;letter-spacing:-.02em;line-height:1.25}",
    ".metis-rule{height:1px;background:currentColor;opacity:.12}",
    ".metis-doc-body{flex:1;width:100%;border:0;background:transparent;outline:none;padding:0;resize:none;",
    "color:inherit;font:inherit;font-size:.95rem;line-height:1.75;min-height:24rem}",
    ".metis-doc-title::placeholder,.metis-doc-body::placeholder{opacity:.4}",
    ".metis-actions{display:flex;align-items:center;gap:.5rem;padding-top:.25rem}",
    ".metis-empty{display:grid;place-items:center;min-height:32rem;font-size:.9rem;opacity:.65;color:inherit}",
    ".metis-views-bar{display:flex;gap:.35rem;overflow-x:auto;padding:.25rem 0;margin-bottom:.5rem}",
    ".metis-view-chip{display:inline-flex;align-items:center;gap:.35rem;padding:.35rem .75rem;border-radius:9999px;border:1px solid rgba(127,127,127,.25);background:rgba(127,127,127,.06);font-size:.8rem;font-weight:500;color:inherit;opacity:.75;cursor:pointer;transition:all .15s ease;white-space:nowrap}",
    ".metis-view-chip:hover{opacity:1;background:rgba(127,127,127,.12);border-color:rgba(127,127,127,.4)}",
    ".metis-view-chip.active{opacity:1;background:rgba(127,127,127,.2);border-color:rgba(127,127,127,.5);font-weight:600}",
    ".metis-tasks-container{display:grid;gap:1.25rem;width:100%;align-items:start}",
    ".metis-tasks-container.with-drawer{grid-template-columns:minmax(0,1fr) 28rem}",
    "@media (max-width:75rem){.metis-tasks-container.with-drawer{grid-template-columns:1fr}}",
    ".metis-tasks-toolbar{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.75rem;margin-bottom:.5rem}",
    ".metis-toolbar-actions{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap}",
    ".metis-quick-add{display:flex;gap:.5rem;align-items:center;background:rgba(127,127,127,.06);border:1px solid rgba(127,127,127,.25);border-radius:.6rem;padding:.4rem .6rem;margin-bottom:.75rem;transition:border-color .15s ease}",
    ".metis-quick-add:focus-within{border-color:#3b82f6;background:rgba(127,127,127,.09)}",
    ".metis-quick-add input{flex:1;border:0;background:transparent;outline:none;font-size:.875rem;color:inherit}",
    ".metis-quick-add input::placeholder{opacity:.5}",
    ".metis-task-table{display:flex;flex-direction:column;border:1px solid rgba(127,127,127,.22);border-radius:.75rem;background:rgba(127,127,127,.05);overflow:hidden;width:100%}",
    ".metis-group-header{display:flex;align-items:center;justify-content:space-between;padding:.65rem 1.15rem .35rem;font-size:.75rem;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:inherit;opacity:.75;border-bottom:1px solid rgba(127,127,127,.12);background:rgba(127,127,127,.08)}",
    ".metis-group-header.overdue{color:#dc2626;opacity:1}",
    ".metis-task-row{position:relative;display:flex;align-items:flex-start;gap:.85rem;padding:.75rem 1.15rem;border-bottom:1px solid rgba(127,127,127,.1);transition:background .15s ease;cursor:pointer}",
    ".metis-task-row:last-child{border-bottom:none}",
    ".metis-task-row:hover{background:rgba(127,127,127,.08)}",
    ".metis-task-row.selected{background:rgba(59,130,246,.12);border-left:3px solid #3b82f6}",
    ".metis-task-row .metis-row-delete{opacity:0;transition:opacity .15s ease;cursor:pointer;background:none;border:none;color:inherit;font-size:1rem;line-height:1;padding:.2rem .4rem;border-radius:.35rem;flex-shrink:0}",
    ".metis-task-row:hover .metis-row-delete{opacity:.6}",
    ".metis-task-row .metis-row-delete:hover{opacity:1;background:rgba(239,68,68,.15);color:#ef4444}",
    ".metis-check-circle{width:20px;height:20px;border-radius:50%;border:2px solid;background:transparent;display:flex;align-items:center;justify-content:center;flex-shrink:0;margin-top:.15rem;cursor:pointer;transition:all .15s ease;padding:0}",
    ".metis-check-circle:hover{transform:scale(1.1)}",
    ".metis-check-circle.completed{background:#16a34a;border-color:#16a34a;color:#fff}",
    ".metis-check-circle .check-icon{font-size:11px;font-weight:bold;opacity:0;transition:opacity .15s ease}",
    ".metis-check-circle:hover .check-icon,.metis-check-circle.completed .check-icon{opacity:1}",
    ".metis-row-main{flex:1;min-width:0;display:flex;flex-direction:column;gap:.2rem}",
    ".metis-row-top{display:flex;align-items:baseline;justify-content:space-between;gap:.75rem}",
    ".metis-task-title-text{font-size:.925rem;font-weight:550;line-height:1.35;color:inherit}",
    ".metis-task-title-text.done{text-decoration:line-through;opacity:.5}",
    ".metis-task-desc-text{font-size:.8rem;line-height:1.4;opacity:.7;color:inherit;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:50rem}",
    ".metis-row-badges{display:flex;align-items:center;gap:.45rem;flex-wrap:wrap;margin-top:.2rem}",
    ".metis-badge{display:inline-flex;align-items:center;gap:.25rem;font-size:.75rem;padding:.12rem .45rem;border-radius:.35rem;font-weight:500;white-space:nowrap}",
    ".metis-badge.due-normal{color:inherit;opacity:.7;background:rgba(127,127,127,.1)}",
    ".metis-badge.due-overdue{color:#dc2626;background:rgba(220,38,38,.12);font-weight:600}",
    ".metis-badge.due-today{color:#2563eb;background:rgba(37,99,235,.12);font-weight:600}",
    ".metis-badge.project{color:#4f46e5;background:rgba(79,70,229,.1);border:1px solid rgba(79,70,229,.25)}",
    ".metis-badge.person{color:#7c3aed;background:rgba(124,58,237,.1)}",
    ".metis-badge.waiting{color:#0891b2;background:rgba(8,145,178,.1)}",
    ".metis-badge.tag{color:inherit;opacity:.75;background:rgba(127,127,127,.1)}",
    ".metis-badge.est{color:inherit;opacity:.7}",
    ".metis-badge.queue{color:#0d9488;background:rgba(13,148,136,.1)}",
    ".metis-badge.recurr{color:#059669;background:rgba(5,150,105,.1)}",
    ".metis-badge.priority{font-size:.7rem;font-weight:600;padding:.08rem .35rem;border-radius:.25rem}",
    ".metis-badge.p1{color:#dc2626;background:rgba(220,38,38,.12)}",
    ".metis-badge.p2{color:#ea580c;background:rgba(234,88,12,.12)}",
    ".metis-badge.p3{color:#2563eb;background:rgba(37,99,235,.12)}",
    ".metis-badge.p4{color:inherit;opacity:.65;background:rgba(127,127,127,.12)}",
    ".metis-drawer{border-radius:.75rem;border:1px solid rgba(127,127,127,.25);background:rgba(255,255,255,.98);color:#0f172a;box-shadow:0 1rem 3rem rgba(0,0,0,.15);padding:1.25rem 1.5rem;display:flex;flex-direction:column;gap:.85rem;position:sticky;top:1rem;backdrop-filter:blur(12px);max-height:calc(100vh - 4rem);overflow-y:auto}",
    "@media (prefers-color-scheme:dark){.metis-drawer{background:rgba(24,27,34,.98);color:#f3f4f6;border-color:rgba(255,255,255,.12)}}",
    ".metis-drawer-header{display:flex;align-items:center;justify-content:space-between;padding-bottom:.5rem;border-bottom:1px solid rgba(127,127,127,.2)}",
    ".metis-drawer-title{font-size:1.1rem;font-weight:600;color:inherit}",
    ".metis-drawer-close{background:none;border:0;color:inherit;opacity:.6;cursor:pointer;font-size:1.25rem;line-height:1;padding:.2rem .5rem;border-radius:.35rem}",
    ".metis-drawer-close:hover{opacity:1;background:rgba(127,127,127,.15)}",
    ".metis-map-grid{display:grid;grid-template-columns:minmax(0,1fr) 22rem;gap:1rem;align-items:start}",
    "@media (max-width:70rem){.metis-map-grid{grid-template-columns:1fr}}",
    ".metis-root button{transition:transform .06s ease,opacity .15s ease}",
    ".metis-root button:active:not(:disabled){transform:scale(.96)}",
    ".metis-root button:disabled{opacity:.5;cursor:not-allowed}",
    ".metis-root button[data-busy]{opacity:.6;cursor:progress}",
    ".metis-tp{position:relative}",
    ".metis-tp-box{display:flex;flex-wrap:wrap;gap:.3rem;align-items:center;min-height:2.1rem;cursor:text}",
    ".metis-tp-chip{display:inline-flex;align-items:center;gap:.2rem;font-size:.75rem;padding:.1rem .2rem .1rem .45rem;border-radius:.35rem;background:rgba(127,127,127,.15)}",
    ".metis-tp-x{cursor:pointer;opacity:.6;padding:0 .25rem;border-radius:.25rem}",
    ".metis-tp-x:hover{opacity:1;background:rgba(127,127,127,.25)}",
    ".metis-tp-input{flex:1;min-width:6rem;border:0;outline:0;background:transparent;color:inherit;font:inherit;padding:.1rem 0}",
    ".metis-tp-menu{position:absolute;z-index:50;left:0;right:0;top:100%;margin-top:.2rem;max-height:16rem;overflow-y:auto;border-radius:.5rem;border:1px solid rgba(127,127,127,.3);background:#fff;color:#0f172a;box-shadow:0 .5rem 1.5rem rgba(0,0,0,.15);padding:.25rem}",
    "@media (prefers-color-scheme:dark){.metis-tp-menu{background:#1b1e25;color:#f3f4f6;border-color:rgba(255,255,255,.15)}}",
    ".metis-tp-head{font-size:.7rem;opacity:.6;padding:.2rem .5rem;text-transform:uppercase;letter-spacing:.03em}",
    ".metis-tp-opt{font-size:.85rem;padding:.3rem .5rem;border-radius:.35rem;cursor:pointer}",
    ".metis-tp-opt.on{background:rgba(99,102,241,.15)}",
    ".metis-tp-opt.k-near .metis-tp-note,.metis-tp-opt.k-alias .metis-tp-note{color:#b45309}",
    ".metis-tp-opt.k-create{border-top:1px solid rgba(127,127,127,.2);margin-top:.15rem}",
    ".metis-tp-uses,.metis-tp-note{font-size:.75rem;opacity:.7}",
  ].join("");

  if (!document.getElementById("metis-style")) {
    const styleTag = document.createElement("style");
    styleTag.id = "metis-style";
    styleTag.textContent = STYLE;
    document.head.appendChild(styleTag);
  }

  // Click feedback: a button whose click starts a request is marked data-busy until the request
  // settles, and clicks on a busy button are swallowed, so a double click cannot save twice.
  // The clicked button is recorded in the capture phase, before React runs the handler that
  // calls api(); it lives on window so a re-evaluated plugin script shares the one listener.
  if (!window.__METIS_CLICK_GUARD__) {
    window.__METIS_CLICK_GUARD__ = true;
    document.addEventListener("click", function (e) {
      const b = e.target && e.target.closest ? e.target.closest(".metis-root button") : null;
      if (!b) return;
      if (b.hasAttribute("data-busy")) { e.preventDefault(); e.stopPropagation(); return; }
      window.__METIS_LAST_CLICK__ = b;
      setTimeout(function () { if (window.__METIS_LAST_CLICK__ === b) window.__METIS_LAST_CLICK__ = null; }, 0);
    }, true);
  }

  function api(path, options) {
    const busyButton = window.__METIS_LAST_CLICK__;
    if (busyButton) busyButton.setAttribute("data-busy", "");
    const unbusy = function () { if (busyButton) busyButton.removeAttribute("data-busy"); };
    return request(path, options).then(function (v) { unbusy(); return v; }, function (e) { unbusy(); throw e; });
  }
  function request(path, options) {
    const opts = Object.assign({ credentials: "same-origin" }, options || {});
    const isRead = !opts.method || opts.method === "GET";
    function go() { return fetch(API + path, opts); }
    // A read that fails at the network level (phone switching Wi-Fi/cellular: ERR_NETWORK_CHANGED)
    // is retried twice; writes are never retried, so nothing can be saved twice.
    function retry(delay) {
      return function (e) {
        if (!isRead) throw e;
        return new Promise(function (resolve) { setTimeout(resolve, delay); }).then(go);
      };
    }
    return go()
      .catch(retry(800))
      .catch(retry(2000))
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (body) {
          if (!r.ok) throw new Error(body.detail || body.error || "request failed: " + r.status);
          return body;
        });
      });
  }
  function post(path, body) {
    return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  }
  function put(path, body) {
    return api(path, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  }
  // ------------------------------------------------------------- file uploads
  // Multipart upload with progress (XHR: fetch has no upload progress). Same-origin, so the
  // session cookie and the Origin check apply exactly as for every other write.
  const MAX_UPLOAD_BYTES = 150 * 1024 * 1024;
  function fmtSize(n) {
    if (n == null) return "";
    if (n < 1024) return n + " B";
    if (n < 1024 * 1024) return (n / 1024).toFixed(n < 10240 ? 1 : 0) + " KB";
    return (n / 1048576).toFixed(n < 10485760 ? 1 : 0) + " MB";
  }
  function uploadFile(path, file, fields, onProgress, maxBytes) {
    const cap = maxBytes || MAX_UPLOAD_BYTES;
    return new Promise(function (resolve, reject) {
      if (file.size > cap) return reject(new Error(file.name + " is larger than " + Math.round(cap / 1048576) + " MB"));
      if (!file.size) return reject(new Error(file.name + " is empty"));
      const x = new XMLHttpRequest();
      x.open("POST", API + path);
      x.withCredentials = true;
      if (x.upload && onProgress) x.upload.onprogress = function (e) { if (e.lengthComputable) onProgress(e.loaded / e.total); };
      x.onload = function () {
        let b = {};
        try { b = JSON.parse(x.responseText || "{}"); } catch (_) {}
        if (x.status >= 200 && x.status < 300) return resolve(b);
        const d = b.detail;
        reject(new Error((typeof d === "string" ? d : (d ? JSON.stringify(d) : "")) || ("upload failed: " + x.status)));
      };
      x.onerror = function () { reject(new Error("Network error while uploading " + file.name)); };
      const fd = new FormData();
      fd.append("file", file, file.name);
      Object.keys(fields || {}).forEach(function (k) { if (fields[k] != null) fd.append(k, fields[k]); });
      x.send(fd);
    });
  }
  // Upload a list of files one after another; resolves with the replies.
  function uploadEach(path, files, fields, onEach) {
    const list = Array.prototype.slice.call(files || []);
    const out = [];
    return list.reduce(function (chain, f, i) {
      return chain.then(function () {
        onEach && onEach(f, i, list.length, 0);
        return uploadFile(path, f, fields, function (pct) { onEach && onEach(f, i, list.length, pct); })
          .then(function (r) { out.push(r); });
      });
    }, Promise.resolve()).then(function () { return out; });
  }
  function dropProps(setDrag, onFiles) {
    return {
      onDragOver: function (e) { if (e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types || [], "Files") >= 0) { e.preventDefault(); setDrag(true); } },
      onDragLeave: function (e) { if (!e.currentTarget.contains(e.relatedTarget)) setDrag(false); },
      onDrop: function (e) {
        if (!e.dataTransfer || !e.dataTransfer.files || !e.dataTransfer.files.length) return;
        e.preventDefault(); setDrag(false); onFiles(e.dataTransfer.files);
      },
    };
  }
  const dropOn = { outline: "2px dashed rgba(99,102,241,.7)", outlineOffset: "2px", background: "rgba(99,102,241,.06)" };

  // The editor ships as a sibling file (served over HTTP, no build step).
  // Capture our own URL at parse time; inject once and resolve when
  // window.__METIS_EDITOR__ appears.
  var SELF_URL = (document.currentScript && document.currentScript.src) || null;
  var editorPromise = null;
  function loadEditor() {
    if (editorPromise) return editorPromise;
    editorPromise = new Promise(function (resolve, reject) {
      var fail = function (m) { editorPromise = null; reject(new Error(m)); };
      if (!SELF_URL) return fail("plugin script URL unavailable");
      var url = SELF_URL.replace(/[^/]*$/, "editor.js");
      var s = document.createElement("script");
      s.src = url;
      s.onload = function () {
        if (window.__METIS_EDITOR__) resolve(window.__METIS_EDITOR__);
        else fail("editor.js loaded but did not register");
      };
      s.onerror = function () { fail("could not load " + url); };
      document.head.appendChild(s);
    });
    return editorPromise;
  }

  const PRESETS = [["Low", 20], ["Normal", 50], ["High", 75], ["Critical", 95]];
  function presetOf(v) {
    if (v == null) return 50;
    return PRESETS.reduce(function (a, b) { return Math.abs(b[1] - v) < Math.abs(a[1] - v) ? b : a; })[1];
  }
  function labelOf(v) {
    if (v == null) return "";
    return PRESETS.reduce(function (a, b) { return Math.abs(b[1] - v) < Math.abs(a[1] - v) ? b : a; })[0];
  }

  function Field(props) {
    return h("label", { className: "block text-xs font-medium mb-1" }, props.label,
      h("div", { className: "mt-1" }, props.children));
  }
  const inputCls = "w-full rounded-md border bg-transparent px-2 py-1.5 text-sm";
  const btnCls = "rounded-md border px-3 py-1.5 text-sm";
  const primaryCls = btnCls + " font-medium bg-muted";

  function Select(props) {
    return h("select", {
      className: inputCls, value: String(props.value),
      onChange: function (e) { props.onChange(Number(e.target.value)); },
    }, PRESETS.map(function (p) { return h("option", { key: p[0], value: String(p[1]) }, p[0]); }));
  }

  function Notice(props) {
    if (!props.text) return null;
    return h("p", { className: "text-xs " + (props.error ? "text-red-500" : "text-muted-foreground") }, props.text);
  }

  // --------------------------------------------------------------- Tag picker
  // Chips + typeahead over the existing tag vocabulary (GET /tags, sorted by usage). Typing
  // shows matching tags, an alias's canonical tag ("covca" -> covered-california), and
  // near-matches ("did you mean"), and a new tag needs the explicit "Create new tag" choice.
  // The value stays a comma-separated string, so every form keeps its save payload as-is.
  // Only the <input> is labelable inside the surrounding <label>, so clicks on chips or the
  // menu can never be forwarded to a remove control.
  var _tagVocab = null;
  function loadTagVocab(force) {
    if (_tagVocab && !force) return _tagVocab;
    _tagVocab = request("/tags").then(function (d) {
      const tags = (d.tags || []).map(function (t) { return { n: t.n, u: t.u || 0, k: tagNorm(t.n) }; });
      const byNorm = {};
      tags.forEach(function (t) { if (!byNorm[t.k] || byNorm[t.k].u < t.u) byNorm[t.k] = t; });
      const aliases = {};
      (d.aliases || []).forEach(function (a) { aliases[tagNorm(a.a)] = a.c; });
      return { tags: tags, byNorm: byNorm, aliases: aliases, uses: Object.fromEntries(tags.map(function (t) { return [t.n, t.u]; })) };
    }).catch(function () { _tagVocab = null; return { tags: [], byNorm: {}, aliases: {}, uses: {} }; });
    return _tagVocab;
  }
  function tagNorm(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]/g, ""); }
  function tagForm(s) {
    return String(s || "").trim().toLowerCase().replace(/[\s_]+/g, "-").replace(/-{2,}/g, "-").replace(/^-+|-+$/g, "");
  }
  function tagStem(k) { return k.length > 4 ? k.replace(/(es|s)$/, "") : k; }
  function tagLev(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return max + 1;
    let prev = []; for (let j = 0; j <= b.length; j++) prev.push(j);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i]; let best = i;
      for (let j = 1; j <= b.length; j++) {
        cur.push(Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)));
        if (cur[j] < best) best = cur[j];
      }
      if (best > max) return max + 1;
      prev = cur;
    }
    return prev[b.length];
  }
  function tagList(value) {
    const out = [];
    String(value || "").split(",").forEach(function (s) { const t = s.trim().toLowerCase(); if (t && out.indexOf(t) < 0) out.push(t); });
    return out;
  }
  // Ordered options for the typed text: [{name, uses, kind: alias|match|near|create|popular, note}]
  function tagOptions(vocab, text, chosen) {
    const t = tagForm(text), k = tagNorm(text);
    const out = [], seen = {};
    function push(name, kind, note) {
      if (!name || seen[name] || chosen.indexOf(name) >= 0) return;
      seen[name] = true; out.push({ name: name, uses: vocab.uses[name] || 0, kind: kind, note: note || "" });
    }
    if (!k) {
      vocab.tags.slice().sort(function (a, b) { return b.u - a.u; }).slice(0, 12)
        .forEach(function (x) { push(x.n, "popular"); });
      return out;
    }
    const alias = vocab.aliases[k];
    if (alias) push(alias, "alias", "“" + t + "” is an alias");
    const exact = vocab.byNorm[k];
    if (exact) push(exact.n, "match", exact.n !== t ? "same tag" : "");
    const matches = vocab.tags.filter(function (x) { return x.k.indexOf(k) >= 0 || x.n.indexOf(t) >= 0; })
      .sort(function (a, b) {
        const pa = a.k.indexOf(k) === 0 ? 0 : 1, pb = b.k.indexOf(k) === 0 ? 0 : 1;
        return pa - pb || b.u - a.u || a.n.length - b.n.length;
      }).slice(0, 7);
    matches.forEach(function (x) { push(x.n, "match"); });
    if (!exact && !alias && k.length >= 4) {
      const st = tagStem(k), max = k.length >= 7 ? 2 : 1;
      vocab.tags.filter(function (x) {
        return x.u >= 2 && !seen[x.n] && (tagStem(x.k) === st || tagLev(x.k, k, max) <= max);
      }).sort(function (a, b) { return b.u - a.u; }).slice(0, 3)
        .forEach(function (x) { push(x.n, "near", "did you mean?"); });
    }
    if (!exact && !alias && t && chosen.indexOf(t) < 0) out.push({ name: t, uses: 0, kind: "create", note: "" });
    return out;
  }
  function TagPicker(props) {
    const [vocab, setVocab] = React.useState(null);
    const [text, setText] = React.useState("");
    const [open, setOpen] = React.useState(false);
    const [hi, setHi] = React.useState(-1);
    const chosen = tagList(props.value);
    React.useEffect(function () {
      let alive = true;
      loadTagVocab().then(function (v) { if (alive) setVocab(v); });
      return function () { alive = false; };
    }, []);
    const v = vocab || { tags: [], byNorm: {}, aliases: {}, uses: {} };
    const opts = open ? tagOptions(v, text, chosen) : [];
    // Enter never silently "corrects" to a did-you-mean tag: until the arrows/mouse pick one,
    // the highlight sits on the first non-near option (an exact/alias match, or Create new).
    const autoHi = Math.max(0, opts.findIndex(function (o) { return o.kind !== "near"; }));
    const cur = hi >= 0 ? hi : autoHi;
    function emit(list) { props.onChange(list.join(", ")); }
    function add(name) {
      const n = tagForm(name);
      if (n && chosen.indexOf(n) < 0) emit(chosen.concat([n]));
      setText(""); setHi(-1);
    }
    function remove(name) { emit(chosen.filter(function (x) { return x !== name; })); }
    // Leftover text on blur resolves like the old comma field did: an existing/alias tag when
    // it is one, else the typed tag, so nothing typed is silently dropped.
    function commitLeftover() {
      if (!text.trim()) return;
      const k = tagNorm(text);
      const target = v.aliases[k] || (v.byNorm[k] && v.byNorm[k].n) || text;
      add(target);
    }
    function onKey(e) {
      if (e.key === "Enter" || e.key === "," || e.key === "Tab") {
        if (!text.trim()) { if (e.key === "Enter") e.preventDefault(); return; }
        e.preventDefault();
        const o = opts[Math.min(cur, opts.length - 1)];
        add(o ? o.name : text);
      } else if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setHi(Math.min(cur + 1, Math.max(opts.length - 1, 0))); }
      else if (e.key === "ArrowUp") { e.preventDefault(); setHi(Math.max(cur - 1, 0)); }
      else if (e.key === "Escape") { setOpen(false); }
      else if (e.key === "Backspace" && !text && chosen.length) { remove(chosen[chosen.length - 1]); }
    }
    function optLabel(o) {
      if (o.kind === "create") return h("span", null, "+ Create new tag “", h("b", null, o.name), "”");
      return h("span", null, h("span", { className: "metis-tp-name" }, "#" + o.name),
        o.uses ? h("span", { className: "metis-tp-uses" }, " · " + o.uses) : null,
        o.note ? h("span", { className: "metis-tp-note" }, " — " + o.note) : null);
    }
    return h("div", { className: "metis-tp" },
      h("div", { className: "metis-tp-box " + inputCls },
        chosen.map(function (t) {
          return h("span", { key: t, className: "metis-tp-chip", title: (v.uses[t] != null ? v.uses[t] + " uses" : "new tag") },
            "#" + t,
            h("span", { className: "metis-tp-x", role: "button", "aria-label": "Remove tag " + t, tabIndex: -1,
              onMouseDown: function (e) { e.preventDefault(); e.stopPropagation(); remove(t); } }, "×"));
        }),
        h("input", { className: "metis-tp-input", value: text, placeholder: chosen.length ? "" : (props.placeholder || "Add tags…"),
          onChange: function (e) { setText(e.target.value); setOpen(true); setHi(-1); },
          onFocus: function () { setOpen(true); }, onKeyDown: onKey,
          onBlur: function () { commitLeftover(); setOpen(false); } })),
      open && opts.length ? h("div", { className: "metis-tp-menu", role: "listbox" },
        !text.trim() ? h("div", { className: "metis-tp-head" }, "Most-used tags") : null,
        opts.map(function (o, i) {
          return h("div", { key: o.kind + ":" + o.name, role: "option", "aria-selected": i === cur,
            className: "metis-tp-opt" + (i === cur ? " on" : "") + " k-" + o.kind,
            onMouseEnter: function () { setHi(i); },
            onMouseDown: function (e) { e.preventDefault(); add(o.name); } }, optLabel(o));
        })) : null);
  }

  // --------------------------------------------------------------- Queues
  // Queues are areas that nest ("Media › AI"). The server returns flat rows;
  // paths and subtree filters are built here.
  function queueIndex(areas) {
    const byId = {};
    areas.forEach(function (a) { byId[a.id] = a; });
    function pathOf(a) {
      const names = []; const seen = {}; let c = a;
      while (c && !seen[c.id]) { seen[c.id] = true; names.unshift(c.name); c = byId[c.parent_area_id]; }
      return names.join(" › ");
    }
    const list = areas.map(function (a) { return Object.assign({}, a, { path: pathOf(a) }); })
      .sort(function (x, y) { return x.path.toLowerCase() < y.path.toLowerCase() ? -1 : 1; });
    const pathById = {};
    list.forEach(function (q) { pathById[q.id] = q.path; });
    function subtree(id) {
      const out = {}; out[id] = true; let grew = true;
      while (grew) {
        grew = false;
        areas.forEach(function (a) {
          if (a.parent_area_id && out[a.parent_area_id] && !out[a.id]) { out[a.id] = true; grew = true; }
        });
      }
      return out;
    }
    return { list: list, pathById: pathById, subtree: subtree };
  }

  function QueueSelect(props) {
    return h("select", {
      className: inputCls, style: props.style, value: props.value || "",
      onChange: function (e) { props.onChange(e.target.value); },
    },
      h("option", { value: "" }, props.emptyLabel || "No engine"),
      props.queues.map(function (q) {
        return h("option", { key: q.id, value: q.id }, q.path + (q.scope === "WORK" ? " (work)" : ""));
      }));
  }

  // ------------------------------------------------------------- Memories
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July",
                  "August", "September", "October", "November", "December"];
  function memoryWhen(m) {
    const p = String(m.occurred_on || "").slice(0, 10).split("-");
    if (p.length !== 3) return "";
    if (m.date_precision === "YEAR") return p[0];
    if (m.date_precision === "MONTH") return MONTHS[Number(p[1]) - 1] + " " + p[0];
    const d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
  }
  function memoryDateInput(m) {
    const s = String(m.occurred_on || "").slice(0, 10);
    if (m.date_precision === "YEAR") return s.slice(0, 4);
    if (m.date_precision === "MONTH") return s.slice(0, 7);
    return s;
  }
  function patchMemory(id, body) {
    return api("/memories/" + id, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  }

  function MemoryRow(props) {
    const m = props.m;
    const [editing, setEditing] = React.useState(false);
    const [draft, setDraft] = React.useState(null);
    const suggested = m.status === "SUGGESTED";

    function act(body, message) {
      patchMemory(m.id, body).then(function () { setEditing(false); props.onChanged(message); })
        .catch(function (x) { props.onError(x.message); });
    }
    function startEdit() {
      setDraft({ title: m.title, date: memoryDateInput(m), description: m.description || "", tags: (m.tags || []).join(", ") });
      setEditing(true);
    }
    function save() {
      act({
        title: draft.title, date: draft.date, description: draft.description,
        tags: draft.tags.split(",").map(function (s) { return s.trim().toLowerCase(); }).filter(Boolean),
        status: suggested ? "CONFIRMED" : undefined,
      }, "Memory saved.");
    }

    if (editing) {
      const set = function (k, v) { setDraft(Object.assign({}, draft, (function () { const o = {}; o[k] = v; return o; })())); };
      return h("div", { className: "rounded-md border p-3 space-y-2" },
        h("input", { className: inputCls, value: draft.title, onChange: function (e) { set("title", e.target.value); } }),
        h("div", { className: "metis-fields" },
          h(Field, { label: "When (YYYY, YYYY-MM or YYYY-MM-DD)" }, h("input", { className: inputCls, value: draft.date,
            onChange: function (e) { set("date", e.target.value); } })),
          h(Field, { label: "Tags" }, h(TagPicker, { value: draft.tags,
            onChange: function (v) { set("tags", v); } }))),
        h("textarea", { className: inputCls, style: { minHeight: "4rem" }, value: draft.description, placeholder: "Details",
          onChange: function (e) { set("description", e.target.value); } }),
        h("div", { className: "flex gap-2" },
          h("button", { className: primaryCls, type: "button", onClick: save }, suggested ? "Save & keep" : "Save"),
          h("button", { className: btnCls, type: "button", onClick: function () { setEditing(false); } }, "Cancel")));
    }

    return h("div", { className: "rounded-md border p-3 flex gap-3 items-start" + (m.status === "DISMISSED" ? " opacity-60" : "") },
      h("button", {
        type: "button", title: m.starred ? "Unstar" : "Star (keeps it)",
        style: { background: "none", border: 0, cursor: "pointer", fontSize: "1.1rem", lineHeight: 1, opacity: m.starred ? 1 : 0.35 },
        onClick: function () { act({ starred: !m.starred }, m.starred ? "Unstarred." : "Starred."); },
      }, "⭐"),
      h("div", { className: "flex-1 min-w-0 space-y-1" },
        h("div", { className: "text-sm font-medium" }, m.title),
        h("div", { className: "metis-row-badges", style: { marginTop: 0 } },
          h("span", { className: "metis-badge due-normal" }, "🕰️ " + memoryWhen(m)),
          suggested ? h("span", { className: "metis-badge waiting" }, "suggested" + (m.confidence != null ? " · " + Math.round(m.confidence * 100) + "%" : "")) : null,
          m.scope === "WORK" ? h("span", { className: "metis-badge project" }, "work") : null,
          (m.people || []).map(function (p) { return h("span", { key: p, className: "metis-badge person" }, "@" + p); }),
          (m.tags || []).map(function (t) { return h("span", { key: t, className: "metis-badge tag" }, "#" + t); })),
        m.description ? h("div", { className: "text-xs text-muted-foreground", style: { whiteSpace: "pre-wrap" } }, m.description) : null,
        (props.showSource && (m.source_title || m.evidence)) ? h("div", { className: "text-xs text-muted-foreground" },
          m.source_title ? "From: " + m.source_title : null,
          m.evidence ? h("div", { style: { fontStyle: "italic" } }, "“" + m.evidence + "”") : null) : null),
      h("div", { className: "flex gap-1 shrink-0" },
        suggested ? h("button", { className: primaryCls, type: "button", onClick: function () { act({ status: "CONFIRMED" }, "Kept."); } }, "Keep") : null,
        h("button", { className: btnCls, type: "button", onClick: startEdit }, "Edit"),
        m.status !== "DISMISSED"
          ? h("button", { className: btnCls, type: "button", onClick: function () { act({ status: "DISMISSED" }, "Dismissed."); } }, "Dismiss")
          : h("button", { className: btnCls, type: "button", onClick: function () { act({ status: "CONFIRMED" }, "Restored."); } }, "Restore")));
  }

  // ------------------------------------------------------------------ About
  // Biographer questions. The catalog is data (seeded when this tab opens), and each answer
  // is Markdown saved through the same service the agent uses. Export is client-side.
  function aboutEditorName(id) {
    if (!id || id === "dashboard") return "you";
    if (id === "noodle") return "Noodle";
    if (id === "assistant-mcp") return "Hermes";
    return id;
  }
  function aboutWhen(iso) {
    const when = new Date(iso);
    return isNaN(when.getTime()) ? (iso || "") : when.toLocaleString();
  }
  function aboutEditedLine(answer) {
    if (!answer) return "";
    return "Last edited by " + aboutEditorName(answer.edited_by) + " · " + aboutWhen(answer.edited_at);
  }
  function aboutHasAnswer(q) {
    return !!(q.answer && String(q.answer.markdown || "").trim());
  }
  function aboutExportQuestions(data, includeArchived) {
    const all = [];
    (data.sections || []).forEach(function (section) {
      (section.questions || []).forEach(function (q) { all.push(q); });
    });
    if (includeArchived) (data.archived || []).forEach(function (q) { all.push(Object.assign({ archived: true }, q)); });
    all.sort(function (a, b) { return a.sort_order - b.sort_order; });
    return all;
  }
  function aboutMarkdown(data, includeArchived) {
    const lines = [];
    let section = null;
    aboutExportQuestions(data, includeArchived).forEach(function (q) {
      if (q.section !== section) {
        section = q.section;
        lines.push("## " + section, "");
      }
      lines.push("### " + q.prompt, "");
      if (q.hint) lines.push("*" + q.hint + "*", "");
      if (aboutHasAnswer(q)) {
        lines.push(String(q.answer.markdown).replace(/\s+$/, ""), "", "*" + aboutEditedLine(q.answer) + "*", "");
      }
    });
    return lines.join("\n").replace(/\n*$/, "\n");
  }
  function aboutJson(data, includeArchived) {
    const questions = aboutExportQuestions(data, includeArchived);
    return JSON.stringify({
      questions: questions.map(function (q) {
        return {
          id: q.id, section: q.section, prompt: q.prompt, hint: q.hint || null,
          sort_order: q.sort_order, scope: q.scope, origin: q.origin, archived: !!q.archived,
        };
      }),
      answers: questions.filter(aboutHasAnswer).map(function (q) {
        return {
          question_id: q.id, markdown: q.answer.markdown,
          edited_by: q.answer.edited_by, edited_at: q.answer.edited_at,
        };
      }),
    }, null, 2) + "\n";
  }
  function aboutDownload(filename, text, type) {
    const blob = new Blob([text], { type: type });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }

  function AboutEditor(props) {
    const initial = (props.question.answer && props.question.answer.markdown) || "";
    const [value, setValue] = React.useState(initial);
    const [Editor, setEditor] = React.useState(null);
    const [editorError, setEditorError] = React.useState("");
    const [status, setStatus] = React.useState("");
    const valueRef = React.useRef(initial);
    const savedRef = React.useRef(initial);
    const timer = React.useRef(null);
    const closing = React.useRef(false);
    function persist(md) {
      if (!String(md || "").trim() || md === savedRef.current) return Promise.resolve(true);
      setStatus("Saving…");
      return api("/about/answers/" + props.question.id, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content_markdown: md, mode: "replace" }),
      }).then(function () { savedRef.current = md; setStatus("Saved"); return true; })
        .catch(function (x) { setStatus(""); props.onError(x.message); return false; });
    }
    function schedule(md) {
      valueRef.current = md;
      setValue(md);
      clearTimeout(timer.current);
      timer.current = setTimeout(function () { persist(md); }, 700);
    }
    React.useEffect(function () {
      let alive = true;
      loadEditor().then(function (E) {
        if (!alive) return;
        try { setEditor(function () { return E.createEditor(React); }); }
        catch (x) { setEditorError(x.message); }
      }).catch(function (x) { if (alive) setEditorError(x.message); });
      return function () {
        alive = false;
        clearTimeout(timer.current);
        if (!closing.current) persist(valueRef.current);
      };
    }, []);
    function done() {
      closing.current = true;
      clearTimeout(timer.current);
      persist(valueRef.current).then(function (ok) { if (ok !== false) props.onClose(); });
    }
    return h("div", { className: "space-y-2" },
      editorError || !Editor
        ? h("textarea", {
            className: inputCls + " metis-about-answer", rows: 8, value: value, autoFocus: true,
            placeholder: "Write in Markdown. This saves as you go.",
            onChange: function (e) { schedule(e.target.value); },
          })
        : h("div", { className: "metis-doc border", style: { minHeight: "10rem", padding: "1rem" } },
            h(Editor, {
              getValue: function () { return valueRef.current; },
              onChange: schedule, uploadImage: uploadImageForNote,
            })),
      h("div", { className: "flex gap-2 items-center" },
        h("button", { className: primaryCls, type: "button", onClick: done }, "Done"),
        status ? h("span", { className: "text-xs text-muted-foreground" }, status) : null));
  }

  function AboutQuestion(props) {
    const q = props.question;
    const [editing, setEditing] = React.useState(false);
    const [fields, setFields] = React.useState(null);
    function patch(body) {
      return api("/about/questions/" + q.id, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      }).then(function () { props.onChanged(); }).catch(function (x) { props.onError(x.message); });
    }
    function saveFields() {
      const current = fields || { prompt: q.prompt, hint: q.hint || "", section: q.section, scope: q.scope };
      patch({
        prompt: current.prompt, hint: current.hint, section: current.section, scope: current.scope,
      }).then(function () { setFields(null); });
    }
    const manageFields = props.manage ? (fields || {
      prompt: q.prompt, hint: q.hint || "", section: q.section, scope: q.scope,
    }) : null;
    function setField(key, value) {
      const next = Object.assign({}, manageFields);
      next[key] = value;
      setFields(next);
    }
    return h("div", { className: "rounded-md border p-3 space-y-2", "data-about-question": q.id },
      props.manage ? h("div", { className: "space-y-2" },
        h("input", {
          className: inputCls, "data-about-prompt": "1", value: manageFields.prompt,
          onChange: function (e) { setField("prompt", e.target.value); },
        }),
        h("input", {
          className: inputCls, value: manageFields.hint, placeholder: "Hint",
          onChange: function (e) { setField("hint", e.target.value); },
        }),
        h("div", { className: "flex gap-2 flex-wrap" },
          h("input", {
            className: inputCls, style: { flex: 1 }, value: manageFields.section,
            onChange: function (e) { setField("section", e.target.value); },
          }),
          h("select", {
            className: inputCls, style: { maxWidth: "9rem" }, value: manageFields.scope,
            onChange: function (e) { setField("scope", e.target.value); },
          }, h("option", { value: "PERSONAL" }, "Personal"), h("option", { value: "WORK" }, "Work"))),
        h("div", { className: "flex gap-2 flex-wrap" },
          h("button", { className: primaryCls, type: "button", onClick: saveFields }, "Save question"),
          h("button", { className: btnCls, type: "button", disabled: props.index === 0, onClick: function () { props.onMove(-1); } }, "Up"),
          h("button", { className: btnCls, type: "button", disabled: props.index === props.last, onClick: function () { props.onMove(1); } }, "Down"),
          h("button", { className: btnCls, type: "button", onClick: function () { patch({ archived: true }); } }, "Archive")))
        : h("div", { className: "text-sm font-medium" }, q.prompt,
            q.scope === "WORK" ? h("span", { className: "metis-badge", style: { marginLeft: ".4rem" } }, "work") : null),
      q.hint ? h("div", { className: "text-xs text-muted-foreground", style: { fontStyle: "italic" } }, q.hint) : null,
      editing ? h(AboutEditor, {
        question: q, onClose: function () { setEditing(false); props.onChanged(); }, onError: props.onError,
      }) : h("div", { className: "space-y-1" },
        aboutHasAnswer(q) ? h(BriefMarkdown, { text: q.answer.markdown }) : null,
        aboutHasAnswer(q) ? h("div", { className: "text-xs text-muted-foreground" }, aboutEditedLine(q.answer)) : null,
        h("button", {
          className: btnCls, type: "button", onClick: function () { setEditing(true); },
        }, aboutHasAnswer(q) ? "Edit" : "Answer")));
  }

  function About() {
    const [data, setData] = React.useState(null);
    const [filter, setFilter] = React.useState("all");
    const [manage, setManage] = React.useState(false);
    const [includeArchived, setIncludeArchived] = React.useState(false);
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    const [drafts, setDrafts] = React.useState({});
    function say(text, isErr) { setMsg(text); setErr(!!isErr); }
    function load() {
      api("/about").then(function (d) { setData(d); }).catch(function (x) { say(x.message, true); });
    }
    React.useEffect(load, []);
    if (!data) {
      return h("div", { className: "space-y-3" },
        h("h2", { className: "text-lg font-semibold" }, "About"),
        err ? h(Notice, { text: msg, error: true }) : h("p", { className: "text-sm text-muted-foreground" }, "Loading…"));
    }
    const active = [];
    (data.sections || []).forEach(function (section) {
      (section.questions || []).forEach(function (q) { active.push(q); });
    });
    const indexOf = {};
    active.forEach(function (q, i) { indexOf[q.id] = i; });
    function shown(q) {
      if (filter === "answered") return aboutHasAnswer(q);
      if (filter === "unanswered") return !aboutHasAnswer(q);
      return true;
    }
    function move(id, delta) {
      const ids = active.map(function (q) { return q.id; });
      const i = ids.indexOf(id);
      const j = i + delta;
      if (i < 0 || j < 0 || j >= ids.length) return;
      const next = ids.slice();
      const swap = next[i];
      next[i] = next[j];
      next[j] = swap;
      post("/about/questions/reorder", { ids: next }).then(load).catch(function (x) { say(x.message, true); });
    }
    function addQuestion(section, scope) {
      const draft = drafts[section] || { prompt: "", hint: "", scope: scope || "PERSONAL" };
      post("/about/questions", {
        prompt: draft.prompt, hint: draft.hint, section: section, scope: draft.scope,
      }).then(function () {
        const cleared = Object.assign({}, drafts);
        cleared[section] = { prompt: "", hint: "", scope: draft.scope };
        setDrafts(cleared);
        load();
      }).catch(function (x) { say(x.message, true); });
    }
    const filters = [["all", "All"], ["unanswered", "Unanswered"], ["answered", "Answered"]];
    return h("div", { className: "space-y-4" },
      h("div", { className: "metis-tasks-toolbar" },
        h("div", { className: "flex items-baseline gap-2" },
          h("h2", { className: "text-lg font-semibold" }, "About"),
          h("span", { className: "text-xs text-muted-foreground" }, data.answered + " of " + data.total + " answered")),
        h("div", { className: "metis-toolbar-actions" },
          filters.map(function (item) {
            return h("button", {
              key: item[0], type: "button", onClick: function () { setFilter(item[0]); },
              className: "metis-view-chip" + (filter === item[0] ? " active" : ""),
            }, item[1]);
          }),
          h("button", { className: btnCls, type: "button", onClick: function () { aboutDownload("about-me.md", aboutMarkdown(data, includeArchived), "text/markdown"); } }, "Export Markdown"),
          h("button", { className: btnCls, type: "button", onClick: function () { aboutDownload("about-me.json", aboutJson(data, includeArchived), "application/json"); } }, "Export JSON"),
          h("label", { className: "flex items-center gap-1 text-sm" },
            h("input", { type: "checkbox", checked: includeArchived, onChange: function (e) { setIncludeArchived(e.target.checked); } }),
            "Include archived"),
          h("button", {
            className: manage ? primaryCls : btnCls, type: "button", onClick: function () { setManage(!manage); },
          }, manage ? "Done managing" : "Manage questions"))),
      h(Notice, { text: msg, error: err }),
      (data.sections || []).map(function (section) {
        const visible = (section.questions || []).filter(shown);
        if (!visible.length && !manage) return null;
        const draft = drafts[section.name] || { prompt: "", hint: "", scope: (section.questions[0] && section.questions[0].scope) || "PERSONAL" };
        return h("details", { key: section.name, open: true, className: "space-y-2" },
          h("summary", { className: "text-sm font-medium", style: { cursor: "pointer" } },
            section.name + " (" + section.answered + " of " + section.total + ")"),
          h("div", { className: "space-y-2 mt-2" },
            visible.map(function (q) {
              return h(AboutQuestion, {
                key: q.id, question: q, manage: manage, index: indexOf[q.id], last: active.length - 1,
                onChanged: load, onError: function (text) { say(text, true); },
                onMove: function (delta) { move(q.id, delta); },
              });
            }),
            manage ? h("form", {
              className: "rounded-md border border-dashed p-3 space-y-2",
              onSubmit: function (e) { e.preventDefault(); addQuestion(section.name, draft.scope); },
            },
              h("div", { className: "text-xs text-muted-foreground" }, "Add a question to this section"),
              h("input", {
                className: inputCls, placeholder: "New question", value: draft.prompt,
                onChange: function (e) {
                  const next = Object.assign({}, drafts);
                  next[section.name] = Object.assign({}, draft, { prompt: e.target.value });
                  setDrafts(next);
                },
              }),
              h("div", { className: "flex gap-2" },
                h("input", {
                  className: inputCls, placeholder: "Hint (optional)", value: draft.hint,
                  onChange: function (e) {
                    const next = Object.assign({}, drafts);
                    next[section.name] = Object.assign({}, draft, { hint: e.target.value });
                    setDrafts(next);
                  },
                }),
                h("button", { className: primaryCls, type: "submit" }, "Add question"))) : null));
      }),
      (data.archived || []).length ? h("details", { className: "rounded-md border p-3" },
        h("summary", { className: "text-sm font-medium", style: { cursor: "pointer" } },
          "Archived (" + data.archived.length + ")"),
        h("div", { className: "space-y-2 mt-2" }, data.archived.map(function (q) {
          return h("div", { key: q.id, className: "rounded-md border p-3 space-y-1" },
            h("div", { className: "text-sm font-medium" }, q.prompt),
            q.hint ? h("div", { className: "text-xs text-muted-foreground", style: { fontStyle: "italic" } }, q.hint) : null,
            aboutHasAnswer(q) ? h(BriefMarkdown, { text: q.answer.markdown }) : null,
            h("button", {
              className: btnCls, type: "button",
              onClick: function () {
                api("/about/questions/" + q.id, {
                  method: "PATCH", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ archived: false }),
                }).then(load).catch(function (x) { say(x.message, true); });
              },
            }, "Restore"));
        }))) : null);
  }


  function Memories() {
    const [data, setData] = React.useState({ total: 0, memories: [] });
    const [otd, setOtd] = React.useState(null);
    const [q, setQ] = React.useState("");
    const [starred, setStarred] = React.useState(false);
    const [withSuggested, setWithSuggested] = React.useState(false);
    const [adding, setAdding] = React.useState(false);
    const [form, setForm] = React.useState({ title: "", when: "", description: "", people: "", tags: "", starred: false });
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    function say(m, isErr) { setMsg(m); setErr(!!isErr); }

    function load(over) {
      const o = Object.assign({ q: q, starred: starred, withSuggested: withSuggested }, over || {});
      api("/memories?status=" + (o.withSuggested ? "CONFIRMED,SUGGESTED" : "CONFIRMED") +
          "&starred=" + (o.starred ? "true" : "false") + "&q=" + encodeURIComponent(o.q) + "&limit=300")
        .then(setData).catch(function (x) { say(x.message, true); });
    }
    React.useEffect(function () {
      load();
      api("/memories/on-this-day").then(function (d) { setOtd(d.memories || []); }).catch(function () { setOtd([]); });
    }, []);

    function add(e) {
      e.preventDefault();
      const split = function (s) { return s.split(",").map(function (x) { return x.trim(); }).filter(Boolean); };
      post("/memories", {
        title: form.title, when: form.when, description: form.description, starred: form.starred,
        people: split(form.people), tags: split(form.tags).map(function (t) { return t.toLowerCase(); }),
      }).then(function () {
        setForm({ title: "", when: "", description: "", people: "", tags: "", starred: false });
        setAdding(false); say("Memory added."); load();
      }).catch(function (x) { say(x.message, true); });
    }
    const setF = function (k, v) { const o = {}; o[k] = v; setForm(Object.assign({}, form, o)); };

    const byYear = [];
    data.memories.forEach(function (m) {
      const y = String(m.occurred_on).slice(0, 4);
      if (!byYear.length || byYear[byYear.length - 1].year !== y) byYear.push({ year: y, items: [] });
      byYear[byYear.length - 1].items.push(m);
    });

    return h("div", { className: "space-y-4" },
      otd && otd.length ? h("div", { className: "rounded-lg border p-4 space-y-1" },
        h("div", { className: "text-sm font-medium mb-1" }, "🕰️ On this day"),
        otd.map(function (m) {
          return h("div", { key: m.id, className: "text-sm" }, (m.starred ? "⭐ " : "") + m.title,
            h("span", { className: "text-xs text-muted-foreground" }, " · " + m.ago));
        })) : null,
      h("div", { className: "metis-tasks-toolbar" },
        h("div", { className: "flex items-baseline gap-2" },
          h("h2", { className: "text-lg font-semibold" }, "Memories"),
          h("span", { className: "text-xs text-muted-foreground" }, data.total + " memor" + (data.total === 1 ? "y" : "ies"))),
        h("div", { className: "metis-toolbar-actions" },
          h("form", { onSubmit: function (e) { e.preventDefault(); load(); } },
            h("input", { className: inputCls, style: { width: "13rem" }, value: q, placeholder: "Search memories…",
              onChange: function (e) { setQ(e.target.value); } })),
          h("label", { className: "flex items-center gap-1 text-sm" }, h("input", { type: "checkbox", checked: starred,
            onChange: function (e) { setStarred(e.target.checked); load({ starred: e.target.checked }); } }), "Starred only"),
          h("label", { className: "flex items-center gap-1 text-sm" }, h("input", { type: "checkbox", checked: withSuggested,
            onChange: function (e) { setWithSuggested(e.target.checked); load({ withSuggested: e.target.checked }); } }), "Include suggestions"),
          h("button", { className: primaryCls, type: "button", onClick: function () { setAdding(!adding); } }, adding ? "Close" : "+ Add memory"))),
      adding ? h("form", { onSubmit: add, className: "rounded-lg border p-4 space-y-2" },
        h("input", { className: inputCls, value: form.title, placeholder: "What happened?", autoFocus: true,
          onChange: function (e) { setF("title", e.target.value); } }),
        h("div", { className: "metis-fields" },
          h(Field, { label: "When (YYYY, YYYY-MM or YYYY-MM-DD)" }, h("input", { className: inputCls, value: form.when,
            placeholder: new Date().toISOString().slice(0, 10), onChange: function (e) { setF("when", e.target.value); } })),
          h(Field, { label: "People (comma separated names)" }, h("input", { className: inputCls, value: form.people,
            onChange: function (e) { setF("people", e.target.value); } })),
          h(Field, { label: "Tags" }, h(TagPicker, { value: form.tags,
            onChange: function (v) { setF("tags", v); } }))),
        h("textarea", { className: inputCls, style: { minHeight: "4rem" }, value: form.description, placeholder: "Details (optional)",
          onChange: function (e) { setF("description", e.target.value); } }),
        h("div", { className: "flex items-center gap-3" },
          h("label", { className: "flex items-center gap-1 text-sm" }, h("input", { type: "checkbox", checked: form.starred,
            onChange: function (e) { setF("starred", e.target.checked); } }), "⭐ Star"),
          h("button", { className: primaryCls, type: "submit" }, "Add memory"))) : null,
      h(Notice, { text: msg, error: err }),
      byYear.length ? byYear.map(function (g) {
        return h("div", { key: g.year, className: "space-y-2" },
          h("div", { className: "metis-group-header", style: { borderRadius: ".5rem" } }, h("span", null, g.year), h("span", null, g.items.length)),
          g.items.map(function (m) {
            return h(MemoryRow, { key: m.id, m: m, showSource: false,
              onChanged: function (t) { say(t); load(); }, onError: function (t) { say(t, true); } });
          }));
      }) : h("p", { className: "text-sm text-muted-foreground" },
        withSuggested ? "No memories match." : "No kept memories yet. Review the AI's suggestions in the Review tab, or add one."));
  }

  // --------------------------------------------------------------- Review
  function ProposalCard(props) {
    const p = props.p;
    const proposed = p.proposed || {};
    const [action, setAction] = React.useState(p.action);
    const [title, setTitle] = React.useState(proposed.title || "");
    const [area, setArea] = React.useState(proposed.area_id || "");
    const [takeaway, setTakeaway] = React.useState("");
    const [busy, setBusy] = React.useState(false);

    function decide(approve) {
      setBusy(true);
      let req;
      if (approve) {
        // Send only what the owner changed, so the decision records real edits.
        const body = {};
        if (action !== p.action) body.action = action;
        if (title !== (proposed.title || "")) body.title = title;
        if (action !== "DISCARD" && area !== (proposed.area_id || "")) body.area_id = area;
        if ((action === "NOTE" || action === "REFERENCE") && takeaway.trim()) body.takeaway = takeaway.trim();
        req = post("/proposals/" + p.id + "/approve", body);
      } else {
        req = post("/proposals/" + p.id + "/reject", {});
      }
      req.then(function () {
        props.onDone(approve ? "Filed as " + action.toLowerCase() + "." : "Rejected — the capture stays in the inbox.");
      }).catch(function (x) { setBusy(false); props.onError(x.message); });
    }
    // Junk captures: discard through triage (marked processed, never erased), which
    // also teaches triage that captures like this are noise.
    function discard() {
      setBusy(true);
      post("/proposals/" + p.id + "/approve", { action: "DISCARD" })
        .then(function () { props.onDone("Deleted."); })
        .catch(function (x) { setBusy(false); props.onError(x.message); });
    }

    const when = String(p.captured_at || "").slice(0, 10);
    return h("div", { className: "rounded-md border p-3 space-y-2" + (busy ? " opacity-60" : "") },
      h("div", { className: "text-sm", style: { whiteSpace: "pre-wrap", maxHeight: "8rem", overflow: "hidden" } }, p.captured_text),
      p.url ? h("a", { href: p.url, target: "_blank", rel: "noreferrer", className: "text-xs underline break-all" }, p.url) : null,
      h("div", { className: "metis-row-badges", style: { marginTop: 0 } },
        h("span", { className: "metis-badge due-normal" }, (p.capture_type || "capture") + " · " + when),
        p.confidence != null ? h("span", { className: "metis-badge tag" }, Math.round(p.confidence * 100) + "% sure") : null,
        p.scope === "WORK" ? h("span", { className: "metis-badge project" }, "work") : null),
      p.rationale ? h("div", { className: "text-xs text-muted-foreground", style: { fontStyle: "italic" } }, p.rationale) : null,
      h("div", { className: "metis-fields" },
        h(Field, { label: "File as" }, h("select", { className: inputCls, value: action, onChange: function (e) { setAction(e.target.value); } },
          ["TASK", "NOTE", "REFERENCE", "DISCARD"].map(function (a) { return h("option", { key: a, value: a }, a.charAt(0) + a.slice(1).toLowerCase()); }))),
        action !== "DISCARD" ? h(Field, { label: "Engine" }, h(QueueSelect, { queues: props.queues, value: area, onChange: setArea })) : null),
      action !== "DISCARD" ? h(Field, { label: "Title" }, h("input", { className: inputCls, value: title, onChange: function (e) { setTitle(e.target.value); } })) : null,
      (action === "NOTE" || action === "REFERENCE") ? h(Field, { label: "Takeaway (your words)" }, h("input", {
        className: inputCls, value: takeaway, placeholder: "One sentence. Sending it marks the note vetted.",
        onChange: function (e) { setTakeaway(e.target.value); } })) : null,
      h("div", { className: "flex gap-2" },
        h("button", { className: primaryCls, type: "button", disabled: busy, onClick: function () { decide(true); } }, "Approve"),
        h("button", { className: btnCls, type: "button", disabled: busy, onClick: function () { decide(false); } }, "Reject"),
        h("button", { className: btnCls, type: "button", disabled: busy, title: "Junk: discard the capture",
          style: { marginLeft: "auto", color: "#ef4444" }, onClick: discard }, "🗑 Delete")));
  }

  // Grooming (tags / references): Merge into X · Keep both · Dismiss. Decisions go through
  // the harness (grooming_decide) so every merge is aliased, audited and reversible.
  const GROOM_KINDS = [["", "All"], ["TAG_MERGE", "Tag merges"], ["TAG_TYPO", "Typos"], ["PROJECT_REF", "Project refs"],
                       ["TITLE", "Title-like tags"], ["ENTITY_ALIAS", "Entity aliases"]];
  function GroomingCard(props) {
    const s = props.s; const p = s.payload || {};
    const members = p.members || [];
    const uses = p.uses || {};
    const [into, setInto] = React.useState(p.canonical || members[0] || "");
    const [busy, setBusy] = React.useState(false);
    function decide(decision) {
      setBusy(true);
      const body = { decision: decision };
      if (decision === "merge" && into && (s.kind === "TAG_MERGE" || s.kind === "TAG_TYPO" || s.kind === "TITLE")) body.into = into;
      post("/grooming/" + s.id + "/decide", body)
        .then(function () {
          props.onDone(decision === "merge" ? (s.kind === "ENTITY_ALIAS" ? "Alias accepted." : s.kind === "PROJECT_REF" ? "Tasks linked." : "Merged into " + into + ".")
            : decision === "keep" ? "Kept both." : "Dismissed.");
        })
        .catch(function (x) { setBusy(false); props.onError(x.message); });
    }
    const tagKinds = s.kind === "TAG_MERGE" || s.kind === "TAG_TYPO" || s.kind === "TITLE";
    const chips = members.map(function (m) {
      return h("span", { key: m, className: "metis-badge tag" }, m + (uses[m] != null ? " · " + uses[m] : ""));
    });
    let merge = null;
    if (tagKinds && members.length > 1) {
      const choices = s.kind === "TITLE" ? members.slice(1) : members;
      merge = h("span", { className: "flex gap-2 items-center" },
        choices.length > 1 ? h("select", { className: "rounded-md border px-2 py-1 text-sm bg-background", value: into, disabled: busy,
          "aria-label": "Merge into", onChange: function (e) { setInto(e.target.value); } },
          choices.map(function (m) { return h("option", { key: m, value: m }, m); })) : null,
        h("button", { className: primaryCls, type: "button", disabled: busy || !into, onClick: function () { decide("merge"); } }, "Merge into " + (into || "…")));
    } else if (s.kind === "ENTITY_ALIAS") {
      merge = h("button", { className: primaryCls, type: "button", disabled: busy, onClick: function () { decide("merge"); } }, "Merge into " + (p.canonical_name || "canonical"));
    } else if (s.kind === "PROJECT_REF") {
      merge = h("button", { className: primaryCls, type: "button", disabled: busy, onClick: function () { decide("merge"); } }, "Link to " + (p.project_title || "project"));
    }
    return h("div", { className: "rounded-md border p-3 space-y-2" + (busy ? " opacity-60" : "") },
      h("div", { className: "text-sm" }, s.title),
      chips.length ? h("div", { className: "metis-row-badges", style: { marginTop: 0 } }, chips) : null,
      s.kind === "ENTITY_ALIAS" ? h("div", { className: "text-xs text-muted-foreground" },
        (p.method || "") + (p.confidence != null ? " · " + Math.round(p.confidence * 100) + "% sure" : "")) : null,
      p.reason ? h("div", { className: "text-xs text-muted-foreground", style: { fontStyle: "italic" } }, p.reason) : null,
      h("div", { className: "flex gap-2 flex-wrap items-center" },
        merge,
        h("button", { className: btnCls, type: "button", disabled: busy, onClick: function () { decide("keep"); } }, "Keep both"),
        h("button", { className: btnCls, type: "button", disabled: busy, onClick: function () { decide("dismiss"); } }, "Dismiss")));
  }

  function GroomingSection(props) {
    const [kind, setKind] = React.useState("");
    const [data, setData] = React.useState(null);
    const [limit, setLimit] = React.useState(25);
    function load() {
      api("/grooming?limit=" + limit + (kind ? "&kind=" + kind : ""))
        .then(setData).catch(function (x) { props.onError(x.message); });
    }
    React.useEffect(load, [kind, limit]);
    const counts = (data && data.counts) || {};
    const total = Object.keys(counts).reduce(function (a, k) { return a + (counts[k] || 0); }, 0);
    const list = (data && data.suggestions) || [];
    const shownTotal = kind ? (counts[kind] || 0) : total;
    function done(t) { props.onDone(t); load(); }
    return h("div", { className: "rounded-lg border p-4 space-y-3" },
      h("div", { className: "flex items-baseline gap-2 flex-wrap" },
        h("span", { className: "text-sm font-medium" }, "Grooming"),
        h("span", { className: "text-xs text-muted-foreground" }, data ? total + " to review" + (shownTotal > list.length ? " · showing " + list.length : "") : "loading…")),
      h("div", { className: "flex gap-2 flex-wrap" },
        GROOM_KINDS.map(function (k) {
          const n = k[0] ? (counts[k[0]] || 0) : total;
          return h("button", { key: k[0] || "all", type: "button", className: "rounded-md border px-2 py-1 text-xs" + (kind === k[0] ? " bg-muted font-medium" : ""),
            onClick: function () { setKind(k[0]); setLimit(25); } }, k[1] + " (" + n + ")");
        })),
      list.length
        ? list.map(function (s) { return h(GroomingCard, { key: s.id, s: s, onDone: done, onError: props.onError }); })
        : h("p", { className: "text-xs text-muted-foreground" }, data ? "Nothing to groom." : ""),
      shownTotal > list.length ? h("button", { className: btnCls, type: "button", onClick: function () { setLimit(limit + 25); } }, "Show more") : null);
  }

  function EngineCard(props) {
    const row = props.row;
    const [engine, setEngine] = React.useState("");
    const [busy, setBusy] = React.useState(false);
    function decide(accept) {
      setBusy(true);
      const body = { accept: accept };
      if (accept) body.engine = engine;
      post("/engine-migrations/" + row.id + "/decide", body)
        .then(function () { props.onDone(accept ? "Engine set." : "Left unchanged."); })
        .catch(function (x) { setBusy(false); props.onError(x.message); });
    }
    return h("div", { className: "rounded-md border p-3 space-y-2" + (busy ? " opacity-60" : "") },
      h("div", { className: "text-sm font-medium" }, row.title || row.entity_id),
      h("div", { className: "text-xs text-muted-foreground" },
        (row.entity_type || "item") + " · was " + (row.old_area_name || "unassigned")),
      row.hint ? h("div", { className: "text-xs text-muted-foreground", style: { fontStyle: "italic" } }, row.hint) : null,
      h(Field, { label: "Engine" }, h("select", { className: inputCls, value: engine,
        onChange: function (e) { setEngine(e.target.value); } },
        h("option", { value: "" }, "Choose an engine"),
        (props.engines || []).map(function (item) {
          return h("option", { key: item.slug, value: item.slug }, item.name);
        }))),
      h("div", { className: "flex gap-2" },
        h("button", { className: primaryCls, type: "button", disabled: busy || !engine, onClick: function () { decide(true); } }, "Approve"),
        h("button", { className: btnCls, type: "button", disabled: busy, onClick: function () { decide(false); } }, "Leave")));
  }

  function SystemSunday(props) {
    const [data, setData] = React.useState(null);
    const [capture, setCapture] = React.useState("");
    const [outcomes, setOutcomes] = React.useState(["", "", ""]);
    const [reflect, setReflect] = React.useState({ went_well: "", friction: "", lessons: "" });
    const [monday, setMonday] = React.useState({ first_thing: "", logistics: "" });
    const [drafts, setDrafts] = React.useState({});
    function load() {
      api("/sunday").then(function (d) {
        setData(d);
        const three = (d.plan && d.plan.big_three) || [];
        setOutcomes([0, 1, 2].map(function (i) { return (three[i] && three[i].text) || ""; }));
        const plan = d.plan || {};
        setReflect({ went_well: plan.went_well || "", friction: plan.friction || "", lessons: plan.lessons || "" });
        const prep = plan.monday_prep || {};
        setMonday({ first_thing: prep.first_thing || "", logistics: (prep.logistics || []).join("\n") });
      }).catch(function (x) { props.onError && props.onError(x.message); });
    }
    React.useEffect(load, []);
    function savePlan() {
      const big = outcomes.map(function (text) { return text.trim(); }).filter(Boolean).map(function (text) { return { text: text }; });
      put("/sunday/plan", {
        big_three: big,
        went_well: reflect.went_well,
        friction: reflect.friction,
        lessons: reflect.lessons,
        monday_prep: {
          first_thing: monday.first_thing,
          logistics: monday.logistics.split("\n").map(function (line) { return line.trim(); }).filter(Boolean),
        },
      }).then(function () { props.onDone && props.onDone("Week saved."); load(); })
        .catch(function (x) { props.onError && props.onError(x.message); });
    }
    function dump(e) {
      e.preventDefault();
      if (!capture.trim()) return;
      post("/capture", { text: capture }).then(function () {
        setCapture("");
        props.onDone && props.onDone("Captured to inbox.");
        load();
      }).catch(function (x) { props.onError && props.onError(x.message); });
    }
    if (!data) return h("div", { className: "rounded-lg border p-4" }, h("p", { className: "text-xs text-muted-foreground" }, "Loading System Sunday…"));
    const engines = data.engines || [];
    const blocks = (data.time_blocks && data.time_blocks.blocks) || [];
    const audit = data.topic_audit || {};
    const mix = (audit.note_mix && audit.note_mix.week && audit.note_mix.week.engines) || {};
    function engineSelect(value, onChange) {
      return h("select", { className: inputCls, value: value || "", onChange: onChange },
        h("option", { value: "" }, "Engine"),
        engines.map(function (engine) {
          return h("option", { key: engine.slug, value: engine.slug }, engine.name || engine.slug);
        }));
    }
    return h("div", { className: "rounded-lg border p-4 space-y-4" },
      h("div", null,
        h("div", { className: "text-sm font-medium" }, "System Sunday"),
        h("p", { className: "text-xs text-muted-foreground" },
          "The weekly ritual. Drafts stay proposals until you accept them. Time blocks are a suggestion only.")),
      h("div", { className: "space-y-2" },
        h("div", { className: "text-sm font-medium" }, "Clear & Capture"),
        h("p", { className: "text-xs text-muted-foreground" },
          (data.inbox && data.inbox.open ? data.inbox.open : 0) + " open inbox " +
          "· " + ((data.proposals || []).length) + " triage drafts · " +
          ((data.engine_migrations || []).length) + " engine migrations still waiting below"),
        h("form", { onSubmit: dump, className: "flex gap-2" },
          h("input", { className: inputCls, value: capture, placeholder: "Brain dump into the inbox",
            onChange: function (e) { setCapture(e.target.value); } }),
          h("button", { className: primaryCls, type: "submit" }, "Capture"))),
      h("div", { className: "space-y-2" },
        h("div", { className: "text-sm font-medium" }, "Weekly note triage"),
        (data.proposals || []).map(function (row) {
          const draft = drafts[row.id] || { takeaway: row.takeaway || "", engine: row.engine || "" };
          return h("div", { key: row.id, className: "rounded-md border p-2 space-y-2" },
            h("div", { className: "text-xs text-muted-foreground" },
              (row.entity_kind || "") + " · " + (row.evidence || "") + (row.model ? " · " + row.model : "")),
            h("input", { className: inputCls, value: draft.takeaway, placeholder: "Takeaway",
              onChange: function (e) {
                setDrafts(Object.assign({}, drafts, { [row.id]: Object.assign({}, draft, { takeaway: e.target.value }) }));
              } }),
            engineSelect(draft.engine, function (e) {
              setDrafts(Object.assign({}, drafts, { [row.id]: Object.assign({}, draft, { engine: e.target.value }) }));
            }),
            h("div", { className: "flex gap-2" },
              h("button", { className: primaryCls, type: "button", onClick: function () {
                post("/sunday/triage/" + row.id + "/decide", { accept: true, takeaway: draft.takeaway, engine: draft.engine || null })
                  .then(function () { props.onDone && props.onDone("Triage accepted."); load(); })
                  .catch(function (x) { props.onError && props.onError(x.message); });
              } }, "Accept"),
              h("button", { className: btnCls, type: "button", onClick: function () {
                post("/sunday/triage/" + row.id + "/decide", { accept: false })
                  .then(function () { props.onDone && props.onDone("Left as it was."); load(); })
                  .catch(function (x) { props.onError && props.onError(x.message); });
              } }, "Leave")));
        }),
        (data.candidates || []).slice(0, 12).map(function (row) {
          const key = String(row.entity_id);
          const draft = drafts[key] || { engine: row.engine || "", takeaway: "" };
          return h("div", { key: key, className: "flex gap-2 items-center" },
            h("span", { className: "text-sm", style: { minWidth: 0, flex: 1 } },
              (row.title || row.entity_kind) + (row.unassigned ? " · no engine" : "")),
            engineSelect(draft.engine, function (e) {
              setDrafts(Object.assign({}, drafts, { [key]: Object.assign({}, draft, { engine: e.target.value }) }));
            }),
            h("button", { className: btnCls, type: "button", onClick: function () {
              post("/sunday/owner", { entity_id: row.entity_id, entity_kind: row.entity_kind, engine: draft.engine || null, takeaway: draft.takeaway || null })
                .then(function () { props.onDone && props.onDone("Saved."); load(); })
                .catch(function (x) { props.onError && props.onError(x.message); });
            } }, "Save"));
        }),
        (data.proposals || []).length || (data.candidates || []).length
          ? null
          : h("p", { className: "text-xs text-muted-foreground" }, "Nothing new to triage.")),
      h("div", { className: "space-y-2" },
        h("div", { className: "text-sm font-medium" }, "Review & Reflect"),
        ["went_well", "friction", "lessons"].map(function (field) {
          const label = field === "went_well" ? "What went well" : field === "friction" ? "Friction" : "Lessons";
          return h("textarea", { key: field, className: inputCls, rows: 2, value: reflect[field], placeholder: label,
            onChange: function (e) {
              const next = Object.assign({}, reflect);
              next[field] = e.target.value;
              setReflect(next);
            } });
        }),
        h("button", { className: btnCls, type: "button", onClick: function () {
          post("/sunday/friction", {}).then(function () { props.onDone && props.onDone("Friction captured to the inbox."); load(); })
            .catch(function (x) { props.onError && props.onError(x.message); });
        } }, "File friction to inbox")),
      h("div", { className: "space-y-1" },
        h("div", { className: "text-sm font-medium" }, "Topic audit"),
        h("p", { className: "text-xs text-muted-foreground" },
          engines.map(function (engine) {
            const counts = mix[engine.slug] || {};
            return (engine.slug || "") + " " + (counts.documents || 0) + " notes";
          }).join(" · ")),
        (audit.most_read || []).length
          ? h("p", { className: "text-xs text-muted-foreground" },
            "Most read: " + audit.most_read.map(function (row) { return (row.title || "note") + " (" + row.open_count + ")"; }).join(", "))
          : null,
        (audit.tags || []).length
          ? h("p", { className: "text-xs text-muted-foreground" },
            "Tags this week: " + audit.tags.map(function (row) { return row.name; }).join(", "))
          : null),
      h("div", { className: "space-y-2" },
        h("div", { className: "text-sm font-medium" }, "Big 3"),
        outcomes.map(function (text, index) {
          return h("input", { key: index, className: inputCls, value: text, placeholder: "Outcome " + (index + 1),
            onChange: function (e) {
              const next = outcomes.slice();
              next[index] = e.target.value;
              setOutcomes(next);
            } });
        }),
        (data.insights || []).map(function (item, index) {
          return h("p", { key: index, className: "text-xs text-muted-foreground" },
            (item.text || "") + ": " + ((item.notes || []).map(function (note) { return note.title || note.takeaway; }).join(", ") || "no vetted note"));
        })),
      h("div", { className: "space-y-1" },
        h("div", { className: "text-sm font-medium" }, "Time-block & prepare"),
        h("p", { className: "text-xs text-muted-foreground" }, "Proposal only. Nothing is written to a calendar."),
        blocks.length
          ? blocks.map(function (block, index) {
            return h("p", { key: index, className: "text-xs" }, (block.label || block.kind) + " · " + String(block.start || "").slice(0, 16));
          })
          : h("p", { className: "text-xs text-muted-foreground" },
            data.time_blocks && data.time_blocks.calendar_status === "unknown"
              ? "Calendar has not synced, so no free gaps are invented."
              : "No free gap in the weekday window."),
        data.monday_hint && data.monday_hint.first_thing
          ? h("p", { className: "text-xs text-muted-foreground" }, "Monday hint (not saved): " + data.monday_hint.first_thing)
          : null,
        h("input", { className: inputCls, value: monday.first_thing, placeholder: "Monday first thing",
          onChange: function (e) { setMonday(Object.assign({}, monday, { first_thing: e.target.value })); } }),
        h("textarea", { className: inputCls, rows: 2, value: monday.logistics, placeholder: "Logistics, one line each",
          onChange: function (e) { setMonday(Object.assign({}, monday, { logistics: e.target.value })); } })),
      h("button", { className: primaryCls, type: "button", onClick: savePlan }, "Save week"));
  }

  function Review(props) {
    const [proposals, setProposals] = React.useState(null);
    const [engines, setEngines] = React.useState({ proposals: [], engines: [] });
    const [mems, setMems] = React.useState({ total: 0, memories: [] });
    const [queues, setQueues] = React.useState([]);
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    function say(m, isErr) { setMsg(m); setErr(!!isErr); }

    function load() {
      api("/proposals").then(function (d) { setProposals(d.proposals || []); }).catch(function (x) { say(x.message, true); });
      api("/engine-migrations").then(function (d) {
        setEngines({ proposals: d.proposals || [], engines: d.engines || [] });
      }).catch(function () { setEngines({ proposals: [], engines: [] }); });
      api("/memories?status=SUGGESTED&limit=25").then(setMems).catch(function (x) { say(x.message, true); });
      api("/engines").then(function (d) { setQueues(queueIndex(d.engines || []).list); }).catch(function () {});
      props.onCounts && props.onCounts();
    }
    React.useEffect(load, []);
    function changed(text) { say(text); load(); }

    function bulk(status) {
      const ids = mems.memories.map(function (m) { return m.id; });
      if (!ids.length) return;
      say(status === "CONFIRMED" ? "Keeping " + ids.length + "…" : "Dismissing " + ids.length + "…");
      post("/memories/status", { memory_ids: ids, status: status })
        .then(function (d) { changed((status === "CONFIRMED" ? "Kept " : "Dismissed ") + d.updated + "."); })
        .catch(function (x) { say(x.message, true); });
    }

    return h("div", { className: "space-y-4" },
      h(Notice, { text: msg, error: err }),
      h(SystemSunday, { onDone: changed, onError: function (t) { say(t, true); } }),
      h("div", { className: "rounded-lg border p-4 space-y-3" },
        h("div", { className: "flex items-baseline gap-2" },
          h("span", { className: "text-sm font-medium" }, "Inbox proposals"),
          h("span", { className: "text-xs text-muted-foreground" }, proposals ? proposals.length + " waiting" : "loading…")),
        proposals && proposals.length
          ? proposals.map(function (p) {
              return h(ProposalCard, { key: p.id, p: p, queues: queues, onDone: changed, onError: function (t) { say(t, true); } });
            })
          : h("p", { className: "text-xs text-muted-foreground" }, proposals ? "Nothing waiting for a decision." : "")),
      h("div", { className: "rounded-lg border p-4 space-y-3" },
        h("div", { className: "flex items-baseline gap-2" },
          h("span", { className: "text-sm font-medium" }, "Engine migrations"),
          h("span", { className: "text-xs text-muted-foreground" },
            (engines.proposals ? engines.proposals.length : 0) + " waiting")),
        engines.proposals && engines.proposals.length
          ? engines.proposals.map(function (row) {
              return h(EngineCard, {
                key: row.id, row: row, engines: engines.engines, onDone: changed,
                onError: function (t) { say(t, true); },
              });
            })
          : h("p", { className: "text-xs text-muted-foreground" },
              "No Area → Engine proposals. High-confidence moves run only when an operator applies them.")),
      h("div", { className: "rounded-lg border p-4 space-y-3" },
        h("div", { className: "flex items-center justify-between gap-2 flex-wrap" },
          h("div", { className: "flex items-baseline gap-2" },
            h("span", { className: "text-sm font-medium" }, "Suggested memories"),
            h("span", { className: "text-xs text-muted-foreground" },
              mems.total + " to review" + (mems.total > mems.memories.length ? " · showing " + mems.memories.length : ""))),
          mems.memories.length ? h("div", { className: "flex gap-2" },
            h("button", { className: btnCls, type: "button", onClick: function () { bulk("CONFIRMED"); } }, "Keep all shown"),
            h("button", { className: btnCls, type: "button", onClick: function () { bulk("DISMISSED"); } }, "Dismiss all shown")) : null),
        mems.memories.length
          ? mems.memories.map(function (m) {
              return h(MemoryRow, { key: m.id, m: m, showSource: true, onChanged: changed, onError: function (t) { say(t, true); } });
            })
          : h("p", { className: "text-xs text-muted-foreground" }, "No suggestions waiting.")),
      h(GroomingSection, { onDone: function (t) { say(t); props.onCounts && props.onCounts(); }, onError: function (t) { say(t, true); } }));
  }

  // ---------------------------------------------------------------- Today
  function newSeedKey() {
    if (window.crypto && window.crypto.randomUUID) return window.crypto.randomUUID();
    return "seed-" + Date.now().toString(16) + Math.random().toString(16).slice(2);
  }

  function Today(props) {
    const [counts, setCounts] = React.useState(null);
    const [inbox, setInbox] = React.useState([]);
    const [text, setText] = React.useState("");
    const [recs, setRecs] = React.useState(null);
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    const [uploading, setUploading] = React.useState(null);
    const [drag, setDrag] = React.useState(false);
    const fileRef = React.useRef(null);

    function load() {
      api("/today").then(function (d) { setCounts(d.counts || {}); }).catch(function () {});
      api("/inbox").then(function (d) { setInbox(d.items || []); }).catch(function () {});
    }
    React.useEffect(load, []);

    function say(m, isErr) { setMsg(m); setErr(!!isErr); }

    function doCapture(e) {
      e.preventDefault();
      if (!text.trim()) return;
      post("/capture", { text: text })
        .then(function () { setText(""); say("Captured to inbox."); load(); props.onChanged && props.onChanged(); })
        .catch(function (x) { say(x.message, true); });
    }
    // Files go to the inbox the same way the Android share sheet sends them (capture_file).
    function uploadToInbox(files) {
      if (!files || !files.length || uploading) return;
      const note = text.trim();
      say("");
      uploadEach("/inbox/upload", files, { text: note || null }, function (f, i, total, pct) {
        setUploading((total > 1 ? "(" + (i + 1) + "/" + total + ") " : "") + f.name + " — " + Math.round(pct * 100) + "%");
      })
        .then(function (replies) {
          setUploading(null);
          if (note) setText("");
          const dup = replies.filter(function (r) { return r.duplicate; }).length;
          const fresh = replies.length - dup;
          say((fresh ? "Uploaded " + fresh + " file" + (fresh > 1 ? "s" : "") + " to the inbox." : "") +
              (dup ? (fresh ? " " : "") + dup + " already captured earlier (same file), so not added again." : ""));
          load(); props.onChanged && props.onChanged();
        })
        .catch(function (x) { setUploading(null); say(x.message, true); load(); });
    }
    function pickFiles(e) { const f = e.target.files; uploadToInbox(f); e.target.value = ""; }
    function convert(id) {
      post("/inbox/" + id + "/convert", {})
        .then(function (d) { say('Created task "' + (d.title || "") + '".'); load(); props.onChanged && props.onChanged(); })
        .catch(function (x) { say(x.message, true); });
    }
    function review(id) {
      post("/inbox/" + id + "/process", {})
        .then(function () { say("Marked reviewed."); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function saveSeed(id) {
      post("/writing/seeds", { inbox_item_id: id })
        .then(function (d) { say(d.duplicate ? "Already saved as a seed." : "Saved as a seed."); })
        .catch(function (x) { say(x.message, true); });
    }
    function recommend() {
      say("Thinking…");
      post("/recommend", { limit: 5 })
        .then(function (d) { setRecs(d.recommendations || []); say(""); })
        .catch(function (x) { say(x.message, true); });
    }

    const c = counts || {};
    const cells = [["Open tasks", c.open_tasks], ["Completed", c.completed], ["Waiting", c.waiting],
                   ["Projects", c.projects], ["Notes", c.documents], ["Inbox", c.inbox], ["People", c.people]];
    return h("div", { className: "space-y-4" },
      h("div", { className: "grid grid-cols-2 md:grid-cols-3 gap-3" }, cells.map(function (kv, i) {
        return h("div", { key: i, className: "rounded-lg border p-4" },
          h("div", { className: "text-2xl font-semibold" }, kv[1] == null ? "—" : String(kv[1])),
          h("div", { className: "text-xs text-muted-foreground mt-1" }, kv[0]));
      })),
      h("div", Object.assign({ className: "rounded-lg border p-4", style: drag ? dropOn : null }, dropProps(setDrag, uploadToInbox)),
        h("div", { className: "text-sm font-medium mb-2" }, "Quick capture"),
        h("form", { onSubmit: doCapture, className: "flex gap-2" },
          h("input", { className: inputCls, value: text, placeholder: "Anything on your mind…",
            onChange: function (e) { setText(e.target.value); } }),
          h("button", { className: primaryCls, type: "submit" }, "Capture"),
          h("button", { className: btnCls, type: "button", disabled: !!uploading, title: "Upload files to the inbox (150 MB max each)",
            onClick: function () { fileRef.current && fileRef.current.click(); } }, "Upload"),
          h("input", { ref: fileRef, type: "file", multiple: true, style: { display: "none" }, onChange: pickFiles })),
        h("div", { className: "text-xs text-muted-foreground mt-2" },
          uploading ? "Uploading " + uploading
            : "Upload sends files to the inbox like the Android share sheet" +
              (window.matchMedia && window.matchMedia("(pointer:fine)").matches ? "; you can also drop files on this box" : "") +
              ". Text in the box above is saved with the file.")),
      h("div", { className: "rounded-lg border p-4" },
        h("div", { className: "flex items-center justify-between mb-2" },
          h("span", { className: "text-sm font-medium" }, "Inbox"),
          h("button", { className: btnCls, type: "button", onClick: recommend }, "What should I work on?")),
        recs ? h("div", { className: "mb-3 space-y-2" }, recs.length
          ? recs.map(function (r) {
              return h("div", { key: r.task_id, className: "rounded-md border p-2" },
                h("div", { className: "text-sm font-medium" }, r.title || r.task_id),
                h("div", { className: "text-xs text-muted-foreground" }, "score " + r.score + " · " + r.explanation));
            })
          : h("p", { className: "text-xs text-muted-foreground" }, "No ranked candidates.")) : null,
        inbox.length
          ? h("div", { className: "space-y-2" }, inbox.map(function (i) {
              return h("div", { key: i.id, className: "flex items-center justify-between gap-3 rounded-md border p-2" },
                h("span", { className: "text-sm", style: { minWidth: 0, wordBreak: "break-word" } }, i.captured_text,
                  i.attachment ? h("span", { className: "block text-xs mt-1" },
                    h("a", { className: "underline", href: API + "/inbox/" + i.id + "/file" + (/^image\/(png|jpeg|gif|webp)$|^text\/|^application\/pdf$/.test(i.attachment.content_type || "") ? "?inline=1" : ""),
                      target: "_blank", rel: "noopener" }, "📎 " + (i.attachment.filename || "file")),
                    i.attachment.size ? " · " + fmtSize(i.attachment.size) : "") : null),
                h("span", { className: "flex gap-2 shrink-0" },
                  h("button", { className: primaryCls, type: "button", onClick: function () { convert(i.id); } }, "Turn into task"),
                  h("button", { className: btnCls, type: "button", onClick: function () { saveSeed(i.id); } }, "Save as seed"),
                  h("button", { className: btnCls, type: "button", onClick: function () { review(i.id); } }, "Reviewed")));
            }))
          : h("p", { className: "text-xs text-muted-foreground" }, "Inbox is clear.")),
      h(Notice, { text: msg, error: err }));
  }

  // ---------------------------------------------------------------- Tasks
  function priorityColor(imp) {
    if (imp >= 80) return "#ef4444";
    if (imp >= 65) return "#f97316";
    if (imp >= 40) return "#3b82f6";
    return "#64748b";
  }

  function priorityLabel(imp) {
    if (imp >= 80) return "P1";
    if (imp >= 65) return "P2";
    if (imp >= 40) return "P3";
    return "P4";
  }

  function formatDue(dateStr) {
    if (!dateStr) return null;
    const s = String(dateStr).slice(0, 10);
    const parts = s.split("-");
    if (parts.length !== 3) return { label: s, type: "normal" };
    const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
    const months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const diffDays = Math.round((d.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
    const monthDay = months[d.getMonth()] + " " + d.getDate();
    if (diffDays < 0) return { label: "Overdue: " + monthDay, type: "overdue" };
    if (diffDays === 0) return { label: "Today", type: "today" };
    if (diffDays === 1) return { label: "Tomorrow", type: "today" };
    return { label: monthDay, type: "normal" };
  }

  function Tasks() {
    const [list, setList] = React.useState([]);
    const [view, setView] = React.useState("today");
    const [query, setQuery] = React.useState("");
    const [selectedProject, setSelectedProject] = React.useState("");
    const [projects, setProjects] = React.useState([]);
    const [persons, setPersons] = React.useState([]);
    const [areas, setAreas] = React.useState([]);
    const [engines, setEngines] = React.useState([]);
    const [queue, setQueue] = React.useState("");
    const [sel, setSel] = React.useState(null);
    const [creating, setCreating] = React.useState(false);
    const [quickText, setQuickText] = React.useState("");
    const [form, setForm] = React.useState({ title: "", description: "", due: "", est: "", imp: 50, urg: 50, tags: "", project: "", area: "", people: [], waiting: "" });
    const [orig, setOrig] = React.useState({ people: [], waiting: "" });
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);

    function load(nextView, nextQuery) {
      const v = nextView === undefined ? view : nextView;
      const qq = nextQuery === undefined ? query : nextQuery;
      const param = (v === "open" || v === "done" || v === "all")
        ? ("status=" + encodeURIComponent(v))
        : ("view=" + encodeURIComponent(v) + "&status=open");
      api("/tasks?" + param + "&q=" + encodeURIComponent(qq))
        .then(function (d) { setList(d.tasks || []); })
        .catch(function (x) { setMsg(x.message); setErr(true); });
      api("/projects").then(function (d) { setProjects(d.projects || []); }).catch(function () {});
      api("/people").then(function (d) { setPersons(d.people || []); }).catch(function () {});
      api("/areas").then(function (d) { setAreas(d.areas || []); }).catch(function () {});
      api("/engines").then(function (d) { setEngines(d.engines || []); }).catch(function () {});
    }
    React.useEffect(function () { load(); }, []);
    const qi = queueIndex(areas);
    const engineIndex = queueIndex(engines);
    const queueId = queue && queue !== "none" ? queue : "";

    function switchView(newView) {
      setView(newView);
      load(newView, undefined);
    }

    function runQuery(e) {
      e.preventDefault();
      load(undefined, query);
    }

    function say(m, isErr) { setMsg(m); setErr(!!isErr); }

    function openTask(t) {
      const people = (t.people || []).map(function (p) { return p.id; });
      const waiting = t.waiting_for_person_id || "";
      setCreating(false); setSel(t.id);
      setOrig({ people: people.slice(), waiting: waiting });
      setForm({
        title: t.title || "",
        description: t.description || "",
        due: t.due_at ? String(t.due_at).slice(0, 10) : (t.scheduled_at ? String(t.scheduled_at).slice(0, 10) : ""),
        est: t.estimated_minutes == null ? "" : String(t.estimated_minutes),
        imp: t.importance == null ? 50 : t.importance,
        urg: t.urgency == null ? 50 : t.urgency,
        tags: (t.tags || []).join(", "),
        project: t.project_id || "",
        area: t.area_id || "",
        people: people,
        waiting: waiting
      });
    }

    function startNew() {
      setSel(null); setCreating(true);
      setOrig({ people: [], waiting: "" });
      setForm({
        title: "", description: "", due: "", est: "", imp: 50, urg: 50, tags: "",
        project: selectedProject || "", area: queueId, people: [], waiting: ""
      });
    }

    function closeDrawer() {
      setSel(null);
      setCreating(false);
    }

    function togglePerson(id) {
      const has = form.people.indexOf(id) >= 0;
      const next = has ? form.people.filter(function (p) { return p !== id; }) : form.people.concat([id]);
      setForm(Object.assign({}, form, { people: next }));
    }

    function payload() {
      const out = {
        title: form.title,
        description: form.description || null,
        due_at: form.due ? form.due + "T00:00:00+00:00" : null,
        estimated_minutes: form.est ? Number(form.est) : null,
        importance: form.imp,
        urgency: form.urg,
        tags: form.tags.split(",").map(function (s) { return s.trim().toLowerCase(); }).filter(Boolean),
        project_id: form.project || null,
        area_id: form.area || null,
      };
      const sameSet = function (a, b) {
        return a.slice().sort().join() === b.slice().sort().join();
      };
      if (!sameSet(form.people, orig.people)) out.person_ids = form.people;
      if ((form.waiting || "") !== (orig.waiting || "")) out.waiting_for_person_id = form.waiting || null;
      return out;
    }

    function save() {
      if (!form.title.trim()) return say("A task needs a title.", true);
      say("Saving…");
      const done = function () { say("Saved."); closeDrawer(); load(); };
      (sel ? api("/tasks/" + sel, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload()) })
           : post("/tasks", payload())).then(done).catch(function (x) { say(x.message, true); });
    }

    function complete(id, e) {
      if (e) e.stopPropagation();
      post("/tasks/" + id + "/complete", {}).then(function () {
        say("Completed.");
        if (sel === id) closeDrawer();
        load();
      }).catch(function (x) { say(x.message, true); });
    }

    function deleteTask(id, e) {
      if (e) e.stopPropagation();
      say("Deleting task…");
      api("/tasks/" + id, { method: "DELETE" }).then(function () {
        say("Task deleted.");
        if (sel === id) closeDrawer();
        load();
      }).catch(function (x) { say(x.message, true); });
    }

    function doQuickAdd(e) {
      e.preventDefault();
      if (!quickText.trim()) return;
      say("Adding task…");
      post("/quick-add", { text: quickText, area_id: queueId || null })
        .then(function (d) {
          setQuickText("");
          say('Added "' + (d.title || quickText) + '".');
          load();
        })
        .catch(function (x) { say(x.message, true); });
    }

    const projectMap = {};
    projects.forEach(function (p) { projectMap[p.id] = p.title; });
    const personMap = {};
    persons.forEach(function (p) { personMap[p.id] = p.display_name; });

    let filtered = list;
    if (selectedProject) {
      filtered = filtered.filter(function (t) { return t.project_id === selectedProject; });
    }
    if (queue === "none") {
      filtered = filtered.filter(function (t) { return !t.area_id; });
    } else if (queue) {
      const inQueue = qi.subtree(queue);
      filtered = filtered.filter(function (t) { return inQueue[t.area_id]; });
    }

    const views = [
      ["today", "Today"],
      ["upcoming", "Upcoming"],
      ["next", "Next Actions"],
      ["open", "All Open"],
      ["waiting", "Waiting For"],
      ["someday", "Someday"],
      ["done", "Completed"],
      ["all", "All"]
    ];

    let groups = [];
    if (view === "today") {
      const now = new Date();
      const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
      const overdue = [];
      const todayItems = [];
      filtered.forEach(function (t) {
        const dt = t.due_at || t.scheduled_at;
        if (dt && t.status !== "DONE" && t.status !== "CANCELLED") {
          const s = String(dt).slice(0, 10).split("-");
          if (s.length === 3) {
            const taskDate = new Date(Number(s[0]), Number(s[1]) - 1, Number(s[2])).getTime();
            if (taskDate < todayStart) {
              overdue.push(t);
              return;
            }
          }
        }
        todayItems.push(t);
      });
      if (overdue.length > 0) {
        groups.push({ title: "Overdue", isOverdue: true, items: overdue });
      }
      groups.push({ title: "Today", isOverdue: false, items: todayItems });
    } else {
      const activeTabLabel = (views.find(function (v) { return v[0] === view; }) || ["", "Tasks"])[1];
      groups.push({ title: activeTabLabel, isOverdue: false, items: filtered });
    }

    function renderTaskRow(t) {
      const finished = t.status === "DONE" || t.status === "CANCELLED";
      const dueInfo = formatDue(t.due_at || t.scheduled_at);
      const prioColor = priorityColor(t.importance);
      const prioLbl = priorityLabel(t.importance);
      const projectName = t.project_id ? projectMap[t.project_id] : null;
      const queueName = t.area_id && t.area_id !== queue ? qi.pathById[t.area_id] : null;
      const isSelected = sel === t.id;

      return h("div", {
        key: t.id,
        className: "metis-task-row" + (isSelected ? " selected" : "") + (finished ? " opacity-70" : ""),
        onClick: function () { openTask(t); }
      },
        h("button", {
          type: "button",
          className: "metis-check-circle" + (finished ? " completed" : ""),
          style: finished ? {} : { borderColor: prioColor },
          title: finished ? "Completed" : "Click to complete (" + prioLbl + ")",
          onClick: function (e) { complete(t.id, e); }
        }, h("span", { className: "check-icon" }, "✓")),

        h("div", { className: "metis-row-main" },
          h("div", { className: "metis-row-top" },
            h("div", { className: "metis-task-title-text" + (finished ? " done" : "") }, t.title),
            h("div", { className: "metis-row-badges" },
              h("span", { className: "metis-badge priority " + prioLbl.toLowerCase() }, prioLbl),
              dueInfo ? h("span", {
                className: "metis-badge due-" + dueInfo.type,
                title: t.due_at ? "Due: " + String(t.due_at).slice(0, 10) : ""
              }, "📅 " + dueInfo.label) : null,
              queueName ? h("span", { className: "metis-badge queue", title: "Engine" }, "▸ " + queueName) : null,
              projectName ? h("span", {
                className: "metis-badge project",
                title: "Project: " + projectName
              }, "# " + projectName) : null,
              (t.waiting_for_person || (t.waiting_for_person_id && personMap[t.waiting_for_person_id])) ? h("span", {
                className: "metis-badge waiting",
                title: "Waiting on"
              }, "⏳ " + (t.waiting_for_person || personMap[t.waiting_for_person_id])) : null,
              (t.people && t.people.length) ? t.people.map(function (p) {
                return h("span", { key: p.id, className: "metis-badge person" }, "@" + (p.name || personMap[p.id] || "person"));
              }) : null,
              t.estimated_minutes ? h("span", { className: "metis-badge est" }, "⏱️ " + t.estimated_minutes + "m") : null,
              t.recurrence_rule ? h("span", { className: "metis-badge recurr", title: t.recurrence_rule }, "🔁") : null,
              (t.tags && t.tags.length) ? t.tags.map(function (tg) {
                return h("span", { key: tg, className: "metis-badge tag" }, "#" + tg);
              }) : null
            )
          ),
          t.description ? h("div", { className: "metis-task-desc-text" }, t.description) : null
        ),

        h("button", {
          type: "button",
          className: "metis-row-delete",
          title: "Delete task",
          onClick: function (e) { deleteTask(t.id, e); }
        }, "🗑")
      );
    }

    const editing = creating || sel;

    return h("div", { className: "metis-tasks-container" + (editing ? " with-drawer" : "") },
      h("div", { className: "space-y-3" },
        h("div", { className: "metis-tasks-toolbar" },
          h("div", { className: "flex items-baseline gap-2" },
            h("h2", { className: "text-lg font-semibold" }, "Tasks"),
            h("span", { className: "text-xs text-muted-foreground" }, filtered.length + " item(s)")
          ),
          h("div", { className: "metis-toolbar-actions" },
            h("form", { onSubmit: runQuery, className: "flex gap-1" },
              h("input", {
                className: inputCls, style: { width: "13rem" },
                value: query, placeholder: "Search tasks…",
                onChange: function (e) { setQuery(e.target.value); }
              })
            ),
            h("select", {
              className: inputCls, style: { width: "11rem" },
              value: selectedProject,
              onChange: function (e) { setSelectedProject(e.target.value); }
            },
              h("option", { value: "" }, "All Projects"),
              projects.map(function (p) { return h("option", { key: p.id, value: p.id }, p.title); })
            ),
            h("button", {
              type: "button",
              className: primaryCls,
              onClick: startNew
            }, "+ New task")
          )
        ),

        engineIndex.list.length ? h("div", { className: "metis-views-bar" },
          [["", "All engines"]].concat(engineIndex.list.map(function (q) { return [q.id, q.path]; })).concat([["none", "No engine"]])
            .map(function (c) {
              return h("button", {
                key: c[0] || "all", type: "button",
                className: "metis-view-chip" + (queue === c[0] ? " active" : ""),
                onClick: function () { setQueue(c[0]); }
              }, c[1]);
            })
        ) : null,

        h("div", { className: "metis-views-bar" },
          views.map(function (v) {
            return h("button", {
              key: v[0],
              type: "button",
              className: "metis-view-chip" + (view === v[0] ? " active" : ""),
              onClick: function () { switchView(v[0]); }
            }, v[1]);
          })
        ),

        h("form", { onSubmit: doQuickAdd, className: "metis-quick-add" },
          h("span", { style: { color: "#818cf8", fontSize: "1.1rem", paddingLeft: "0.25rem", fontWeight: "bold" } }, "+"),
          h("input", {
            value: quickText,
            placeholder: "Add task (e.g. 'Review proposal tomorrow 3pm #finance @James p1')…",
            onChange: function (e) { setQuickText(e.target.value); }
          }),
          h("button", { type: "submit", className: btnCls, style: { padding: "0.25rem 0.65rem", fontSize: "0.8rem" } }, "Add")
        ),

        h("div", { className: "metis-task-table" },
          filtered.length === 0
            ? h("div", { style: { padding: "3rem 1rem", textAlign: "center", color: "#9ca3af", fontSize: "0.875rem" } },
                "No tasks found for this view.")
            : groups.map(function (g, gi) {
                if (g.items.length === 0) return null;
                return h(React.Fragment, { key: gi },
                  h("div", { className: "metis-group-header" + (g.isOverdue ? " overdue" : "") },
                    h("span", null, g.title),
                    h("span", { style: { opacity: 0.75 } }, g.items.length)
                  ),
                  g.items.map(renderTaskRow)
                );
              })
        ),
        h(Notice, { text: msg, error: err })
      ),

      editing ? h("div", { className: "metis-drawer" },
        h("div", { className: "metis-drawer-header" },
          h("div", { className: "metis-drawer-title" }, creating ? "New Task" : "Edit Task"),
          h("button", {
            type: "button",
            className: "metis-drawer-close",
            title: "Close panel",
            onClick: closeDrawer
          }, "✕")
        ),
        h(Field, { label: "Title" }, h("input", {
          className: inputCls, value: form.title, autoFocus: true,
          onChange: function (e) { setForm(Object.assign({}, form, { title: e.target.value })); }
        })),
        h(Field, { label: "Notes" }, h("textarea", {
          className: inputCls, style: { minHeight: "6rem" }, value: form.description,
          onChange: function (e) { setForm(Object.assign({}, form, { description: e.target.value })); }
        })),
        h("div", { className: "metis-fields" },
          h(Field, { label: "Due date" }, h("input", {
            type: "date", className: inputCls, value: form.due,
            onChange: function (e) { setForm(Object.assign({}, form, { due: e.target.value })); }
          })),
          h(Field, { label: "Est. minutes" }, h("input", {
            type: "number", min: "0", className: inputCls, value: form.est,
            onChange: function (e) { setForm(Object.assign({}, form, { est: e.target.value })); }
          })),
          h(Field, { label: "Importance" }, h(Select, {
            value: presetOf(form.imp),
            onChange: function (v) { setForm(Object.assign({}, form, { imp: v })); }
          })),
          h(Field, { label: "Urgency" }, h(Select, {
            value: presetOf(form.urg),
            onChange: function (v) { setForm(Object.assign({}, form, { urg: v })); }
          }))
        ),
        h(Field, { label: "Project" }, h("select", {
          className: inputCls, value: form.project,
          onChange: function (e) { setForm(Object.assign({}, form, { project: e.target.value })); }
        },
          h("option", { value: "" }, "No project"),
          projects.map(function (p) { return h("option", { key: p.id, value: p.id }, p.title); })
        )),
        h(Field, { label: "Engine" }, h(QueueSelect, {
          queues: engineIndex.list.concat(qi.list.filter(function (q) {
            return form.area && q.id === form.area && !engineIndex.list.some(function (e) { return e.id === q.id; });
          })),
          value: form.area,
          onChange: function (v) { setForm(Object.assign({}, form, { area: v })); }
        })),
        h(Field, { label: "Tags" }, h(TagPicker, {
          value: form.tags, placeholder: "Add tags… (type to search existing)",
          onChange: function (v) { setForm(Object.assign({}, form, { tags: v })); }
        })),
        h("div", { className: "metis-fields" },
          h(Field, { label: "Waiting for" }, h("select", {
            className: inputCls, value: form.waiting,
            onChange: function (e) { setForm(Object.assign({}, form, { waiting: e.target.value })); }
          },
            h("option", { value: "" }, "Nobody"),
            persons.map(function (p) { return h("option", { key: p.id, value: p.id }, p.display_name); })
          )),
          h(Field, { label: "People (" + form.people.length + " selected)" },
            persons.length ? h("div", { className: "metis-list", style: { maxHeight: "7rem" } },
              persons.map(function (p) {
                return h("label", { key: p.id, className: "flex items-center gap-2 text-sm py-0.5 cursor-pointer" },
                  h("input", {
                    type: "checkbox",
                    checked: form.people.indexOf(p.id) >= 0,
                    onChange: function () { togglePerson(p.id); }
                  }),
                  h("span", null, p.display_name + (p.organization ? " · " + p.organization : ""))
                );
              })
            ) : h("p", { className: "text-xs text-muted-foreground" }, "No people yet.")
          )
        ),
        h("div", { className: "flex gap-2 pt-2" },
          h("button", { className: primaryCls + " flex-1", type: "button", onClick: save },
            creating ? "Create task" : "Save changes"),
          sel ? h("button", { className: btnCls, type: "button", onClick: function () { complete(sel); } }, "Complete") : null,
          sel ? h("button", { className: btnCls, type: "button", onClick: function () { deleteTask(sel); } }, "Delete") : null,
          h("button", { className: btnCls, type: "button", onClick: closeDrawer }, "Cancel")
        ),
        h(Notice, { text: msg, error: err })
      ) : null
    );
  }

  // ------------------------------------------------------------ Knowledge
  function Marked(props) {
    const parts = []; let cur = 0;
    (props.highlights || []).forEach(function (r, i) {
      if (r[0] > cur) parts.push(props.text.slice(cur, r[0]));
      parts.push(h("mark", { key: i }, props.text.slice(r[0], r[1])));
      cur = r[1];
    });
    parts.push(props.text.slice(cur));
    return h(React.Fragment, null, parts);
  }

  function uploadImageForNote(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onerror = function () { reject(new Error("could not read the image file")); };
      reader.onload = function () {
        var dataUrl = String(reader.result || "");
        var comma = dataUrl.indexOf(",");
        post("/image", {
          data_b64: comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl,
          mime_type: file.type || "image/png",
          filename: file.name || "image",
        }).then(function (r) { resolve({ url: r.url }); }).catch(reject);
      };
      reader.readAsDataURL(file);
    });
  }

  // Unsaved note edits are kept in localStorage on every keystroke until the note is saved, so
  // walking away mid-note (another tab, a closed window, a phone reload) loses nothing. Keyed by
  // note id, or "new" for a note not created yet; DRAFT_LAST reopens it when Knowledge mounts.
  const _UUID_RE = /^[0-9a-fA-F-]{36}$/;
  const DRAFT_PREFIX = "metis-note-draft:";
  const DRAFT_LAST = "metis-note-draft-last";
  function readDraft(key) {
    try { return JSON.parse(localStorage.getItem(DRAFT_PREFIX + key) || "null"); } catch (x) { return null; }
  }
  function writeDraft(key, d) {
    try { localStorage.setItem(DRAFT_PREFIX + key, JSON.stringify(d)); localStorage.setItem(DRAFT_LAST, key); } catch (x) {}
  }
  function clearDraft(key) {
    try {
      localStorage.removeItem(DRAFT_PREFIX + key);
      if (localStorage.getItem(DRAFT_LAST) === key) localStorage.removeItem(DRAFT_LAST);
    } catch (x) {}
  }
  function lastDraftKey() { try { return localStorage.getItem(DRAFT_LAST); } catch (x) { return null; } }

  // ------------------------------------------------------ note attachments
  // Files attached to a saved knowledge document: stored in the capture S3 bucket, served back
  // only through this session. Images show inline, text/CSV get a preview, the rest download.
  function parseCsv(text, maxRows) {
    const rows = []; let row = []; let cell = ""; let q = false;
    const delim = text.indexOf("\t") >= 0 && text.indexOf(",") < 0 ? "\t" : ",";
    for (let i = 0; i < text.length && rows.length < maxRows; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; }
        else cell += c;
      } else if (c === '"') q = true;
      else if (c === delim) { row.push(cell); cell = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(cell); rows.push(row); row = []; cell = "";
      } else cell += c;
    }
    if ((cell || row.length) && rows.length < maxRows) { row.push(cell); rows.push(row); }
    return rows;
  }
  function AttachmentPreview(props) {
    const a = props.item; const p = props.preview;
    if (p.error) return h("p", { className: "text-xs text-red-500" }, p.error);
    if (p.text == null) return h("p", { className: "text-xs text-muted-foreground" }, "Loading preview…");
    const isCsv = /\.(csv|tsv)$/i.test(a.filename) || /csv|tab-separated/.test(a.content_type);
    const note = p.truncated ? h("p", { className: "text-xs text-muted-foreground" }, "Preview shows the first 64 KB. Download for the whole file.") : null;
    if (isCsv) {
      const rows = parseCsv(p.text, 51);
      return h("div", { className: "space-y-1" },
        h("div", { style: { overflow: "auto", maxHeight: "22rem", border: "1px solid rgba(127,127,127,.25)", borderRadius: ".4rem" } },
          h("table", { style: { borderCollapse: "collapse", fontSize: ".75rem", width: "max-content", minWidth: "100%" } },
            h("tbody", null, rows.map(function (r, i) {
              return h("tr", { key: i, style: i === 0 ? { fontWeight: 600, background: "rgba(127,127,127,.1)" } : null },
                r.map(function (c, j) { return h("td", { key: j, style: { border: "1px solid rgba(127,127,127,.2)", padding: ".2rem .45rem", whiteSpace: "nowrap" } }, c); }));
            })))),
        rows.length > 50 ? h("p", { className: "text-xs text-muted-foreground" }, "First 50 rows.") : null, note);
    }
    return h("div", { className: "space-y-1" },
      h("pre", { style: { overflow: "auto", maxHeight: "22rem", fontSize: ".75rem", lineHeight: 1.45, padding: ".6rem .75rem", borderRadius: ".4rem", border: "1px solid rgba(127,127,127,.25)", background: "rgba(127,127,127,.06)", whiteSpace: "pre", margin: 0 } }, p.text),
      note);
  }
  function Attachments(props) {
    const id = props.documentId;
    const [items, setItems] = React.useState(null);
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    const [progress, setProgress] = React.useState(null);
    const [drag, setDrag] = React.useState(false);
    const [previews, setPreviews] = React.useState({});
    const inputRef = React.useRef(null);
    const idRef = React.useRef(id);
    idRef.current = id;
    function say(m, isErr) { setMsg(m); setErr(!!isErr); }
    function rel(url) { return url.indexOf(API) === 0 ? url.slice(API.length) : url; }
    function load() {
      const want = id;
      api("/note/" + want + "/attachments")
        .then(function (d) { if (idRef.current === want) setItems(d.attachments || []); })
        .catch(function (x) { if (idRef.current === want) { setItems([]); say(x.message, true); } });
    }
    React.useEffect(function () { setItems(null); setPreviews({}); say(""); load(); }, [id]);
    function upload(files) {
      if (!files || !files.length || progress) return;
      const n = files.length;
      say("");
      uploadEach("/note/" + id + "/attachments", files, null, function (f, i, total, pct) {
        setProgress((total > 1 ? "(" + (i + 1) + "/" + total + ") " : "") + f.name + " — " + Math.round(pct * 100) + "%");
      })
        .then(function () { setProgress(null); say("Attached " + n + " file" + (n > 1 ? "s" : "") + "."); load(); })
        .catch(function (x) { setProgress(null); say(x.message, true); load(); });
    }
    function pick(e) { const f = e.target.files; upload(f); e.target.value = ""; }
    function remove(a) {
      if (!window.confirm('Remove "' + a.filename + '" from this note?\n\nIt disappears from the note; the stored file is kept, so it can be restored.')) return;
      api("/note/" + id + "/attachments/" + a.id, { method: "DELETE" })
        .then(function () { say('Removed "' + a.filename + '".'); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function togglePreview(a) {
      if (previews[a.id]) { const next = Object.assign({}, previews); delete next[a.id]; return setPreviews(next); }
      setPreviews(Object.assign({}, previews, { [a.id]: {} }));
      request(rel(a.preview_url))
        .then(function (d) { setPreviews(function (p) { return Object.assign({}, p, { [a.id]: d }); }); })
        .catch(function (x) { setPreviews(function (p) { return Object.assign({}, p, { [a.id]: { error: x.message } }); }); });
    }
    function copyLink(a) {
      const md = a.kind === "image" ? "![" + a.filename + "](" + a.inline_url + ")" : "[" + a.filename + "](" + a.url + ")";
      const ok = function () { say("Markdown link copied — paste it into the note body."); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(md).then(ok, function () { window.prompt("Copy this link:", md); });
      else window.prompt("Copy this link:", md);
    }
    const smallBtn = "rounded-md border px-2 py-1 text-xs";
    return h("div", Object.assign({ className: "space-y-2 rounded-lg border p-3", style: drag ? dropOn : null }, dropProps(setDrag, upload)),
      h("div", { className: "flex items-center justify-between gap-2" },
        h("span", { className: "text-sm font-medium" }, "Attachments" + (items && items.length ? " (" + items.length + ")" : "")),
        h("span", { className: "flex gap-2 items-center" },
          progress ? h("span", { className: "text-xs text-muted-foreground" }, "Uploading " + progress) : null,
          h("button", { className: btnCls, type: "button", disabled: !!progress,
            onClick: function () { inputRef.current && inputRef.current.click(); } }, "Attach files"),
          h("input", { ref: inputRef, type: "file", multiple: true, style: { display: "none" }, onChange: pick }))),
      items === null ? h("p", { className: "text-xs text-muted-foreground" }, "Loading attachments…")
        : items.length === 0 ? h("p", { className: "text-xs text-muted-foreground" }, "No files yet. Use Attach files" + (window.matchMedia && window.matchMedia("(pointer:fine)").matches ? " or drop files here" : "") + " (150 MB max each).")
        : h("div", { className: "space-y-2" }, items.map(function (a) {
            const when = a.created_at ? new Date(a.created_at).toLocaleString() : "";
            const openHref = a.inline_url || a.url;
            return h("div", { key: a.id, className: "rounded-md border p-2 space-y-2" },
              h("div", { className: "flex items-start justify-between gap-2", style: { flexWrap: "wrap" } },
                h("div", { style: { minWidth: 0, flex: "1 1 12rem" } },
                  h("a", { href: openHref, target: a.inline_url ? "_blank" : null, rel: "noopener",
                    download: a.inline_url ? null : a.filename,
                    className: "text-sm font-medium underline", style: { wordBreak: "break-all" } }, a.filename),
                  h("div", { className: "text-xs text-muted-foreground" }, fmtSize(a.size) + (when ? " · uploaded " + when : ""))),
                h("span", { className: "flex gap-1", style: { flexWrap: "wrap" } },
                  a.preview_url ? h("button", { className: smallBtn, type: "button", onClick: function () { togglePreview(a); } }, previews[a.id] ? "Hide preview" : "Preview") : null,
                  h("a", { className: smallBtn, href: a.url, download: a.filename }, "Download"),
                  h("button", { className: smallBtn, type: "button", onClick: function () { copyLink(a); } }, "Copy link"),
                  h("button", { className: smallBtn, type: "button", onClick: function () { remove(a); } }, "Delete"))),
              a.kind === "image" ? h("a", { href: a.inline_url, target: "_blank", rel: "noopener" },
                h("img", { src: a.inline_url, alt: a.filename, loading: "lazy",
                  style: { maxWidth: "100%", maxHeight: "22rem", borderRadius: ".4rem", border: "1px solid rgba(127,127,127,.25)" } })) : null,
              previews[a.id] ? h(AttachmentPreview, { item: a, preview: previews[a.id] }) : null);
          })),
      h(Notice, { text: msg, error: err }));
  }

  function Knowledge() {
    const [notes, setNotes] = React.useState([]);
    const [hits, setHits] = React.useState(null);
    const [q, setQ] = React.useState("");
    const [mode, setMode] = React.useState("lexical");
    const [openId, setOpenId] = React.useState(null);
    const [draft, setDraft] = React.useState({ title: "", body: "", tags: "" });
    const [creating, setCreating] = React.useState(false);
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    const [Editor, setEditor] = React.useState(null);
    const [editorError, setEditorError] = React.useState("");
    const [dirty, setDirty] = React.useState(false);
    const [loaded, setLoaded] = React.useState(false);
    const bodyRef = React.useRef("");
    const draftRef = React.useRef(draft);
    draftRef.current = draft;
    const draftKeyRef = React.useRef(null);
    const [restoredAt, setRestoredAt] = React.useState(null);
    const [editorRev, setEditorRev] = React.useState(0);

    function keep(d) {
      if (!draftKeyRef.current) return;
      writeDraft(draftKeyRef.current, { title: d.title, body: bodyRef.current, tags: d.tags, at: Date.now() });
    }
    // Load a kept draft over what was fetched; returns true when one was found.
    function restore(key) {
      const kept = readDraft(key);
      if (!kept) return false;
      setDraft({ title: kept.title || "", body: kept.body || "", tags: kept.tags || "" });
      bodyRef.current = kept.body || "";
      setDirty(true); setRestoredAt(kept.at || Date.now());
      return true;
    }
    function discardDraft() {
      const key = draftKeyRef.current;
      clearDraft(key);
      if (key === "new") { startNew(); setEditorRev(editorRev + 1); } else open(key);
    }

    React.useEffect(function () {
      const key = lastDraftKey();
      if (key === "new" && readDraft("new")) startNew();
      else if (key && _UUID_RE.test(key) && readDraft(key)) open(key);
    }, []);

    React.useEffect(function () {
      let alive = true;
      loadEditor().then(function (E) {
        if (!alive) return;
        try { setEditor(function () { return E.createEditor(React); }); }
        catch (x) { setEditorError(x.message); }
      }).catch(function (x) { if (alive) setEditorError(x.message); });
      return function () { alive = false; };
    }, []);

    function load() { api("/notes").then(function (d) { setNotes(d.notes || []); }).catch(function () {}); }
    React.useEffect(load, []);
    function say(m, isErr) { setMsg(m); setErr(!!isErr); }

    function open(id) {
      setCreating(false); setOpenId(id); setDraft({ title: "", body: "", tags: "" }); setDirty(false); setLoaded(false); say("");
      bodyRef.current = ""; draftKeyRef.current = id; setRestoredAt(null);
      api("/note/" + id).then(function (d) {
        if (draftKeyRef.current !== id) return;
        setDraft({
          title: d.note.title || "",
          body: d.note.content_markdown || "",
          tags: (d.note.tags || []).join(", "),
        });
        bodyRef.current = d.note.content_markdown || "";
        restore(id);
        setLoaded(true);
      })
        .catch(function (x) { say(x.message, true); setLoaded(true); });
    }
    function startNew() {
      setCreating(true); setOpenId(null);
      setDraft({ title: "", body: "", tags: "" }); bodyRef.current = ""; setDirty(false); setLoaded(true); say("");
      draftKeyRef.current = "new"; setRestoredAt(null);
      restore("new");
    }
    function onBodyChange(md) { bodyRef.current = md; setDirty(true); keep(draftRef.current); }
    function editMeta(field, value) {
      const next = Object.assign({}, draft); next[field] = value;
      setDraft(next); setDirty(true); keep(next);
    }
    function snapshot() { return JSON.stringify([draftRef.current.title, bodyRef.current, draftRef.current.tags]); }
    function save() {
      if (!bodyRef.current.trim()) return say("A note needs content.", true);
      const keyAtSave = draftKeyRef.current;
      const sent = snapshot();
      const tags = (draft.tags || "").split(",").map(function (t) { return t.trim().toLowerCase(); }).filter(Boolean);
      say("Saving…");
      const done = function (saved) {
        const id = openId || saved.id;
        const after = function () {
          if (draftKeyRef.current !== keyAtSave) return load();  // switched notes mid-save
          say("Saved."); setCreating(false); setRestoredAt(null);
          clearDraft(keyAtSave);
          draftKeyRef.current = id || keyAtSave;
          // typed while the save was in flight: still unsaved, keep it under the note's id
          if (snapshot() === sent) setDirty(false); else keep(draftRef.current);
          // keep the editor mounted with the saved content (docReady needs it)
          setDraft(function (d) { return Object.assign({}, d, { body: bodyRef.current }); });
          if (id) setOpenId(id);
          load();
        };
        if (!id) return after();
        api("/note/" + id + "/tags", { method: "PUT", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tags: tags }) }).then(after).catch(function (x) { say(x.message, true); });
      };
      (openId
        ? api("/note/" + openId, { method: "PATCH", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: draft.title, content_markdown: bodyRef.current }) })
        : post("/notes", { title: draft.title || null, content_markdown: bodyRef.current, tags: tags })
      ).then(done).catch(function (x) { say(x.message, true); });
    }
    function search(e) {
      e.preventDefault();
      if (!q.trim()) return;
      say("Searching…");
      post("/search", { query: q, mode: mode, limit: 25 })
        .then(function (d) { setHits(d.results || []); say(""); })
        .catch(function (x) { say(x.message, true); });
    }
    function clearSearch() { setHits(null); setQ(""); }
    function reindex() {
      if (!openId) return;
      say("Indexing…");
      post("/note/" + openId + "/index", {})
        .then(function (d) {
          say("Indexed " + d.embedded_chunks + " chunk(s) with " + d.model + ".");
        })
        .catch(function (x) { say(x.message, true); });
    }
    // Server-rendered PDF of the saved note: the same file Hermes sends (assistant.knowledge.pdf).
    function downloadPdf() {
      say("Rendering PDF…");
      fetch(API + "/note/" + openId + "/pdf", { credentials: "same-origin" })
        .then(function (r) {
          if (!r.ok) return r.json().catch(function () { return {}; }).then(function (b) { throw new Error(b.detail || "request failed: " + r.status); });
          const m = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "");
          return r.blob().then(function (blob) {
            const a = document.createElement("a");
            a.href = URL.createObjectURL(blob);
            a.download = m ? m[1] : "note.pdf";
            a.click();
            setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
            say("");
          });
        })
        .catch(function (x) { say(x.message, true); });
    }

    const listed = hits !== null
      ? hits.map(function (r) { return { id: r.document_id, title: r.title, snippet: r.snippet, highlights: r.highlights, count: r.match_count, type: r.match_type, score: r.score }; })
      : notes.map(function (n) { return { id: n.id, title: n.title, tags: n.tags, updated: n.updated_at ? String(n.updated_at).slice(0, 10) : "" }; });

    const docReady = (openId || creating) && loaded;

    return h("div", { className: "metis-split" },
      h("div", { className: "metis-index" },
        h("form", { onSubmit: search, className: "space-y-2" },
          h("input", { className: inputCls, value: q, placeholder: "Search notes…",
            onChange: function (e) { setQ(e.target.value); } }),
          h("div", { className: "flex gap-2" },
            h("select", { className: inputCls, value: mode, onChange: function (e) { setMode(e.target.value); } },
              ["lexical", "semantic", "hybrid"].map(function (m) { return h("option", { key: m, value: m }, m); })),
            h("button", { className: primaryCls, type: "submit" }, "Search"))),
        h("div", { className: "flex gap-2" },
          h("button", { className: primaryCls + " flex-1", type: "button", onClick: startNew }, "New note"),
          hits !== null ? h("button", { className: btnCls, type: "button", onClick: clearSearch }, "Clear") : null),
        h("div", { className: "text-xs text-muted-foreground" },
          hits !== null ? hits.length + " match(es)" : notes.length + " note(s)"),
        h("div", { className: "metis-list" }, listed.map(function (n) {
          return h("button", { key: n.id, type: "button", className: "metis-item",
            "aria-current": openId === n.id, onClick: function () { open(n.id); } },
            h("div", { className: "metis-item-title" }, n.title || "Untitled note"),
            n.tags && n.tags.length ? h("div", { className: "metis-item-sub" }, n.tags.join(", ")) : null,
            n.snippet ? h("div", { className: "metis-item-sub" },
              h(Marked, { text: n.snippet, highlights: n.highlights })) : null,
            h("div", { className: "metis-item-sub" },
              n.count ? n.type + (n.count > 1 ? " · " + n.count + " matches" : "") : (n.updated || "")));
        }))),
      h("div", { className: "metis-doc border" },
        docReady
          ? h(React.Fragment, null,
              h("input", { className: "metis-doc-title", value: draft.title, placeholder: "Untitled note",
                onChange: function (e) { editMeta("title", e.target.value); } }),
              h("div", { className: "metis-rule" }),
              editorError
                ? h("div", { className: "space-y-2" },
                    h("p", { className: "text-sm text-red-500" }, "Rich editor failed to load (" + editorError + "). Falling back to plain markdown:"),
                    h("textarea", { className: "metis-doc-body", value: bodyRef.current,
                      onChange: function (e) { onBodyChange(e.target.value); } }))
                : Editor
                  ? h(Editor, { key: (openId || "__new__") + ":" + editorRev,
                      getValue: function () { return draft.body || ""; },
                      onChange: onBodyChange,
                      uploadImage: uploadImageForNote })
                  : h("p", { className: "metis-empty text-sm" }, "Loading editor…"),
              h(TagPicker, { value: draft.tags, placeholder: "Add tags… (type to search existing)",
                onChange: function (v) { editMeta("tags", v); } }),
              h("div", { className: "metis-rule" }),
              h("div", { className: "metis-actions" },
                h("button", { className: primaryCls, type: "button", onClick: save },
                  (creating ? "Create note" : "Save note") + (dirty ? " •" : "")),
                !creating ? h("button", { className: btnCls, type: "button", onClick: reindex }, "Re-index for semantic search") : null,
                !creating ? h("button", { className: btnCls, type: "button", onClick: downloadPdf, disabled: dirty,
                  title: dirty ? "Save first: the PDF is rendered from the saved note" : "" }, "Download PDF") : null,
                h(Notice, { text: msg, error: err })),
              restoredAt ? h("p", { className: "text-xs text-muted-foreground" },
                "Restored unsaved changes from " + new Date(restoredAt).toLocaleString() + ". ",
                h("button", { type: "button", className: "underline", onClick: discardDraft }, "Discard them")) : null,
              dirty ? h("p", { className: "text-xs text-muted-foreground" },
                "Unsaved changes are kept on this device until you save.") : null,
              !creating ? h("p", { className: "text-xs text-muted-foreground" },
                "Editing the body re-derives chunks and clears this note's embeddings, so re-index it before semantic search finds it again.") : null,
              !creating && openId ? h(Attachments, { documentId: openId })
                : h("p", { className: "text-xs text-muted-foreground" }, "Create the note first, then attach files to it."))
          : h(React.Fragment, null,
              h("p", { className: "metis-empty" }, "Select a note, search, or create a new one."),
              h(Notice, { text: msg, error: err }))));
  }


  // ---------------------------------------------------------------- People
  // Minimal Markdown for AI briefs: headings, bullets, **bold**. Text only, never HTML.
  function inlineBold(line) {
    return line.split(/(\*\*[^*]+\*\*)/).map(function (part, i) {
      return /^\*\*[^*]+\*\*$/.test(part) ? h("strong", { key: i }, part.slice(2, -2)) : part;
    });
  }
  function BriefMarkdown(props) {
    return h("div", { className: "text-sm space-y-1" }, String(props.text || "").split("\n").map(function (raw, i) {
      const line = raw.trimEnd();
      if (!line.trim()) return null;
      const bullet = /^\s*[-*]\s+/.test(line);
      const heading = /^#+\s+/.test(line);
      const body = line.replace(/^\s*[-*]\s+/, "").replace(/^#+\s+/, "");
      return h("div", { key: i, style: bullet ? { paddingLeft: "1rem", textIndent: "-.6rem" } : (heading ? { fontWeight: 600 } : null) },
        bullet ? "• " : null, inlineBold(body));
    }));
  }
  function DossierList(props) {
    if (!props.items || !props.items.length) return null;
    return h(React.Fragment, null,
      h("div", { className: "text-sm font-medium" }, props.title + " (" + props.items.length + ")"),
      h("div", { className: "space-y-1" }, props.items.map(props.render)));
  }

  function People(props) {
    const [list, setList] = React.useState([]);
    const [dossier, setDossier] = React.useState(null);
    const [suggestions, setSuggestions] = React.useState([]);
    const [briefBusy, setBriefBusy] = React.useState(false);
    const [aliasDraft, setAliasDraft] = React.useState(null);
    const [q, setQ] = React.useState("");
    const [sel, setSel] = React.useState(null);
    const [detail, setDetail] = React.useState(null);
    const [creating, setCreating] = React.useState(false);
    const [form, setForm] = React.useState({});
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);

    function load(nextQ) {
      const qq = nextQ === undefined ? q : nextQ;
      api("/people" + (qq ? "?q=" + encodeURIComponent(qq) : ""))
        .then(function (d) { setList(d.people || []); })
        .catch(function (x) { say(x.message, true); });
    }
    function loadSuggestions() {
      api("/people/suggestions").then(function (d) { setSuggestions(d.suggestions || []); }).catch(function () {});
    }
    React.useEffect(function () { load(); loadSuggestions(); }, []);
    function say(m, isErr) { setMsg(m); setErr(!!isErr); }
    function set(key, v) { setForm(Object.assign({}, form, (function (o) { o[key] = v; return o; })({}))); }

    function open(p) {
      setCreating(false); setSel(p.id); setMsg(""); setDossier(null); setAliasDraft(null);
      api("/person/" + p.id).then(function (d) { setDetail(d.person); })
        .catch(function (x) { say(x.message, true); });
      api("/person/" + p.id + "/dossier").then(function (d) { setDossier(d.dossier); })
        .catch(function (x) { say(x.message, true); });
    }
    function startNew(prefill) {
      setSel(null); setDetail(null); setDossier(null); setCreating(true);
      setForm({ display_name: prefill ? prefill.name : "", relationship_kind: "PERSONAL", organization: "", job_title: "",
                email: "", phone: "", notes: "", aliasText: prefill ? prefill.name : "" });
    }
    function sameAs(name, personId) {
      if (!personId) return;
      post("/person/" + personId + "/aliases", { alias: name })
        .then(function () { say('"' + name + '" now counts as that person.'); loadSuggestions(); if (sel === personId) open({ id: sel }); })
        .catch(function (x) { say(x.message, true); });
    }
    function ignoreName(name) {
      post("/people/suggestions/ignore", { name: name })
        .then(function () { say('Won\'t suggest "' + name + '" again.'); loadSuggestions(); })
        .catch(function (x) { say(x.message, true); });
    }
    function brief() {
      setBriefBusy(true); say("Writing a brief…");
      post("/person/" + sel + "/brief", {})
        .then(function (d) { setDossier(Object.assign({}, dossier, { brief: d.brief })); say(""); setBriefBusy(false); })
        .catch(function (x) { setBriefBusy(false); say(x.message, true); });
    }
    function saveAliases() {
      const aliases = aliasDraft.split(",").map(function (a) { return a.trim(); }).filter(Boolean);
      api("/person/" + sel + "/aliases", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ aliases: aliases }) })
        .then(function () { setAliasDraft(null); say("Aliases saved."); open({ id: sel }); loadSuggestions(); })
        .catch(function (x) { say(x.message, true); });
    }
    function submit(e) {
      e.preventDefault();
      if (!form.display_name.trim()) return say("A person needs a name.", true);
      if (form.relationship_kind === "BUSINESS" && !(form.organization || "").trim())
        return say("A business relationship needs a company.", true);
      const aliases = (form.aliasText || "").split(",").map(function (a) { return a.trim(); }).filter(Boolean);
      const body = Object.assign({}, form, { aliases: aliases });
      delete body.aliasText;
      post("/people", body)
        .then(function (d) { say("Added " + d.display_name + "."); setCreating(false); load(); loadSuggestions(); open({ id: d.id }); })
        .catch(function (x) { say(x.message, true); });
    }
    function saveEdits() {
      say("Saving…");
      api("/person/" + sel, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(form) })
        .then(function () { say("Saved."); open({ id: sel }); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function archive() {
      api("/person/" + sel, { method: "DELETE" })
        .then(function () { say("Removed."); setSel(null); setDetail(null); setCreating(false); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function runSearch(e) { e.preventDefault(); load(q); }

    const editing = creating || sel;
    const kindBadge = function (kind) { return kind === "BUSINESS" ? "Business" : "Personal"; };
    return h("div", { className: "metis-split" },
      h("div", { className: "metis-index" },
        h("button", { className: primaryCls + " w-full", type: "button", onClick: function () { startNew(); } }, "New person"),
        h("form", { onSubmit: runSearch, className: "flex gap-2" },
          h("input", { className: inputCls, value: q, placeholder: "Search name, company, notes…",
            onChange: function (e) { setQ(e.target.value); } }),
          h("button", { className: btnCls, type: "submit" }, "Go")),
        h("div", { className: "text-xs text-muted-foreground" }, list.length + " person(s)"),
        h("div", { className: "metis-list" }, list.map(function (p) {
          return h("button", { key: p.id, type: "button", className: "metis-item",
            "aria-current": sel === p.id, onClick: function () { open(p); } },
            h("div", { className: "metis-item-title" }, p.display_name),
            h("div", { className: "metis-item-sub" },
              kindBadge(p.relationship_kind) + (p.organization ? " · " + p.organization : "") +
              (p.job_title ? " · " + p.job_title : "")),
            h("div", { className: "metis-item-sub" },
              p.open_task_count ? p.open_task_count + " open task(s)" : ""));
        })),
        suggestions.length ? h("div", { className: "space-y-2", style: { marginTop: ".5rem" } },
          h("div", { className: "text-xs font-medium text-muted-foreground" }, "Suggested from your notes"),
          suggestions.map(function (sug) {
            return h("div", { key: sug.key, className: "rounded-md border p-2 space-y-1" },
              h("div", { className: "text-sm" }, sug.name,
                h("span", { className: "text-xs text-muted-foreground" }, " · " + sug.mentions + " notes")),
              (sug.seen_in || []).length ? h("div", { className: "text-xs text-muted-foreground", style: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
                "e.g. " + sug.seen_in.join("; ")) : null,
              h("div", { className: "flex gap-1 items-center" },
                h("button", { className: btnCls, type: "button", style: { padding: ".15rem .5rem" }, onClick: function () { startNew(sug); } }, "Add"),
                list.length ? h("select", { className: inputCls, style: { padding: ".15rem .3rem" }, value: "",
                  onChange: function (e) { sameAs(sug.name, e.target.value); } },
                  h("option", { value: "" }, "Same as…"),
                  list.map(function (p) { return h("option", { key: p.id, value: p.id }, p.display_name); })) : null,
                h("button", { className: btnCls, type: "button", style: { padding: ".15rem .5rem" }, onClick: function () { ignoreName(sug.name); } }, "Ignore")));
          })) : null),
      h("div", { className: "metis-pane border" },
        creating ? h("form", { onSubmit: submit, className: "space-y-3" },
          h(Field, { label: "Name" }, h("input", { className: inputCls, value: form.display_name || "", autoFocus: true,
            onChange: function (e) { set("display_name", e.target.value); } })),
          h(Field, { label: "Also known as (comma separated — names your notes use, e.g. JP)" },
            h("input", { className: inputCls, value: form.aliasText || "", placeholder: "JP, Jean-Pierre",
              onChange: function (e) { set("aliasText", e.target.value); } })),
          (function () {
            const current = (form.aliasText || "").split(",").map(function (a) { return a.trim().toLowerCase(); });
            const others = suggestions.filter(function (sug) { return current.indexOf(sug.name.toLowerCase()) < 0; });
            return others.length ? h("div", { className: "flex gap-1 flex-wrap items-center" },
              h("span", { className: "text-xs text-muted-foreground" }, "Same person?"),
              others.slice(0, 10).map(function (sug) {
                return h("button", { key: sug.key, type: "button", className: "metis-view-chip", style: { padding: ".15rem .5rem" },
                  title: sug.mentions + " notes" + ((sug.seen_in || []).length ? " — e.g. " + sug.seen_in.join("; ") : ""),
                  onClick: function () { set("aliasText", [form.aliasText, sug.name].filter(function (x) { return x && x.trim(); }).join(", ")); } },
                  "+ " + sug.name);
              })) : null;
          })(),
          h(Field, { label: "Relationship" }, h("select", { className: inputCls, value: form.relationship_kind,
            onChange: function (e) { set("relationship_kind", e.target.value); } },
            h("option", { value: "PERSONAL" }, "Personal"),
            h("option", { value: "BUSINESS" }, "Business (needs company)"))),
          form.relationship_kind === "BUSINESS" ? h("div", { className: "metis-fields" },
            h(Field, { label: "Company" }, h("input", { className: inputCls, value: form.organization || "",
              onChange: function (e) { set("organization", e.target.value); } })),
            h(Field, { label: "Role / title" }, h("input", { className: inputCls, value: form.job_title || "",
              onChange: function (e) { set("job_title", e.target.value); } }))) : null,
          h("div", { className: "metis-fields" },
            h(Field, { label: "Email" }, h("input", { type: "email", className: inputCls, value: form.email || "",
              onChange: function (e) { set("email", e.target.value); } })),
            h(Field, { label: "Phone" }, h("input", { className: inputCls, value: form.phone || "",
              onChange: function (e) { set("phone", e.target.value); } }))),
          h(Field, { label: "Notes" }, h("textarea", { className: inputCls, style: { minHeight: "4rem" }, value: form.notes || "",
            onChange: function (e) { set("notes", e.target.value); } })),
          h("div", { className: "flex gap-2" }, h("button", { className: primaryCls, type: "submit" }, "Add person")))
        : detail ? h(React.Fragment, null,
            h("div", { className: "flex items-baseline justify-between gap-3 flex-wrap" },
              h("h2", { className: "text-lg font-semibold" }, detail.display_name),
              h("span", { className: "text-xs text-muted-foreground" },
                kindBadge(detail.relationship_kind) + (detail.organization ? " · " + detail.organization : "") +
                (detail.job_title ? " · " + detail.job_title : ""))),
            (detail.email || detail.phone) ? h("div", { className: "text-sm" },
              [detail.email, detail.phone].filter(Boolean).join(" · ")) : null,
            detail.notes ? h("p", { className: "text-sm text-muted-foreground whitespace-pre-wrap" }, detail.notes) : null,
            dossier ? h("div", { className: "text-xs text-muted-foreground" },
              aliasDraft === null
                ? h(React.Fragment, null, "Known in notes as: " + dossier.aliases.join(", ") + " · mentioned in " + dossier.mentioned_in + " notes ",
                    h("button", { type: "button", className: "underline", style: { background: "none", border: 0, color: "inherit", cursor: "pointer" },
                      onClick: function () { setAliasDraft(dossier.aliases.join(", ")); } }, "edit"))
                : h("div", { className: "flex gap-2" },
                    h("input", { className: inputCls, value: aliasDraft, onChange: function (e) { setAliasDraft(e.target.value); } }),
                    h("button", { className: btnCls, type: "button", onClick: saveAliases }, "Save"),
                    h("button", { className: btnCls, type: "button", onClick: function () { setAliasDraft(null); } }, "Cancel")))
              : h("div", { className: "text-xs text-muted-foreground" }, "Loading dossier…"),
            dossier ? h("div", { className: "rounded-md border p-3 space-y-2" },
              h("div", { className: "flex items-center justify-between gap-2" },
                h("span", { className: "text-sm font-medium" }, "Brief"),
                h("button", { className: btnCls, type: "button", disabled: briefBusy, onClick: brief },
                  briefBusy ? "Writing…" : (dossier.brief ? "Refresh brief" : "Brief me"))),
              dossier.brief
                ? h(React.Fragment, null, h(BriefMarkdown, { text: dossier.brief.markdown }),
                    h("div", { className: "text-xs text-muted-foreground" },
                      "Written " + String(dossier.brief.generated_at || "").slice(0, 10) + " by " + dossier.brief.model + " from the dossier below."))
                : h("p", { className: "text-xs text-muted-foreground" }, "An AI summary of who they are, open threads and talking points.")) : null,
            dossier ? h(DossierList, { title: "Decisions", items: dossier.decisions, render: function (i) {
              return h("div", { key: i.id, className: "text-sm rounded-md border px-2 py-1" }, i.statement,
                h("div", { className: "text-xs text-muted-foreground" }, (i.occurred_on ? String(i.occurred_on).slice(0, 10) + " · " : "") + (i.source_title || "")));
            } }) : null,
            dossier ? h(DossierList, { title: "Open questions", items: dossier.open_questions, render: function (i) {
              return h("div", { key: i.id, className: "text-sm rounded-md border px-2 py-1" }, i.statement,
                h("div", { className: "text-xs text-muted-foreground" }, i.source_title || ""));
            } }) : null,
            dossier ? h(DossierList, { title: "What you know", items: dossier.knowledge.slice(0, 10), render: function (i) {
              return h("div", { key: i.id, className: "text-sm rounded-md border px-2 py-1" },
                h("span", { className: "metis-badge tag", style: { marginRight: ".4rem" } }, i.type.toLowerCase()), i.statement);
            } }) : null,
            dossier ? h(DossierList, { title: "Tasks that mention them", items: dossier.tasks_mentioning_them, render: function (t) {
              return h("div", { key: t.id, className: "text-sm rounded-md border px-2 py-1" }, t.title);
            } }) : null,
            dossier ? h(DossierList, { title: "Memories", items: dossier.memories, render: function (m) {
              return h("div", { key: m.id, className: "text-sm rounded-md border px-2 py-1" }, (m.starred ? "⭐ " : "") + m.title,
                h("span", { className: "text-xs text-muted-foreground" }, " · " + memoryWhen(m)));
            } }) : null,
            dossier ? h(DossierList, { title: "Recent notes", items: dossier.recent_notes, render: function (n) {
              return h("div", { key: n.id, className: "text-xs", style: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
                "• " + String(n.title || "(untitled)").slice(0, 120));
            } }) : null,
            h("div", { className: "metis-rule" }),
            h("div", { className: "text-sm font-medium" }, "Open tasks (" + (detail.tasks || []).length + ")"),
            (detail.tasks || []).length
              ? h("div", { className: "space-y-1" }, detail.tasks.map(function (t) {
                  return h("div", { key: t.id, className: "text-sm rounded-md border px-2 py-1" }, t.title);
                }))
              : h("p", { className: "text-xs text-muted-foreground" }, "None."),
            h("div", { className: "text-sm font-medium" }, "Waiting on this person (" + (detail.waiting_for_tasks || []).length + ")"),
            (detail.waiting_for_tasks || []).length
              ? h("div", { className: "space-y-1" }, detail.waiting_for_tasks.map(function (t) {
                  return h("div", { key: t.id, className: "text-sm rounded-md border px-2 py-1" }, t.title);
                }))
              : h("p", { className: "text-xs text-muted-foreground" }, "Nothing is blocked on them."),
            (detail.projects || []).length ? h(React.Fragment, null,
              h("div", { className: "text-sm font-medium" }, "Projects"),
              h("div", { className: "text-xs" }, detail.projects.map(function (p) { return p.title; }).join(", "))) : null,
            h("div", { className: "metis-rule" }),
            h(Field, { label: "Edit notes" }, h("textarea", { className: inputCls, style: { minHeight: "3.5rem" },
              value: form.notes === undefined ? (detail.notes || "") : form.notes,
              onChange: function (e) { set("notes", e.target.value); } })),
            h("div", { className: "flex gap-2" },
              h("button", { className: primaryCls, type: "button", onClick: saveEdits }, "Save"),
              h("button", { className: btnCls, type: "button", onClick: archive }, "Remove"),
              props.onOpenMap ? h("button", { className: btnCls, type: "button", onClick: function () { props.onOpenMap("p:" + sel); } }, "Open in map") : null))
        : h("p", { className: "text-sm text-muted-foreground" }, "Select a person, or add one."),
        h(Notice, { text: msg, error: err })));
  }

  // ------------------------------------------------------------------ Map
  // Explore map: a centre and what appears with it in the same notes, laid out radially
  // (kinds grouped around the ring). Plain SVG; no layout library.
  const KIND_COLORS = { person: "#7c3aed", organization: "#0891b2", project: "#4f46e5",
                        product: "#059669", topic: "#d97706", place: "#dc2626" };
  const KIND_ORDER = ["person", "organization", "project", "product", "topic", "place"];
  function kindColor(kind) { return KIND_COLORS[kind] || "#64748b"; }
  function shortName(name, max) { const s = String(name || ""); return s.length > max ? s.slice(0, max - 1) + "…" : s; }

  function MindMap(props) {
    const [center, setCenter] = React.useState(null);
    const [nodes, setNodes] = React.useState([]);
    const [selected, setSelected] = React.useState(null);
    const [link, setLink] = React.useState(null);
    const [trail, setTrail] = React.useState([]);
    const [q, setQ] = React.useState("");
    const [results, setResults] = React.useState([]);
    const [hidden, setHidden] = React.useState({});
    const [busy, setBusy] = React.useState(false);
    const [msg, setMsg] = React.useState("");
    const [depth, setDepth] = React.useState(2);

    function search(text) {
      api("/map/search?q=" + encodeURIComponent(text || "")).then(function (d) { setResults(d.results || []); })
        .catch(function (x) { setMsg(x.message); });
    }
    function go(nodeId, keepTrail, levels) {
      setBusy(true); setSelected(null); setLink(null); setMsg("");
      api("/map/node?id=" + encodeURIComponent(nodeId) + "&depth=" + (levels || depth)).then(function (d) {
        setBusy(false); setNodes(d.neighbours || []);
        setCenter(d.center);
        setTrail(function (t) {
          const base = keepTrail === undefined ? t : t.slice(0, keepTrail);
          if (base.length && base[base.length - 1].id === d.center.id) return base;  // depth change
          return base.concat([{ id: d.center.id, name: d.center.name }]);
        });
      }).catch(function (x) { setBusy(false); setMsg(x.message); });
    }
    React.useEffect(function () {
      if (props.initialCenter) go(props.initialCenter); else search("");
    }, []);
    function pick(node) {
      setSelected(node); setLink(null);
      api("/map/link?a=" + encodeURIComponent(node.parent || center.id) + "&b=" + encodeURIComponent(node.id))
        .then(setLink).catch(function (x) { setMsg(x.message); });
    }

    // Radial tree: each first-level node owns a slice of the circle and its children fan out
    // inside that slice on the next ring, so branches never cross.
    const byId = {};
    nodes.forEach(function (n) { byId[n.id] = n; });
    function shown(n) {
      for (let c = n; c; c = byId[c.parent]) if (hidden[c.kind]) return false;
      return true;
    }
    const visible = nodes.filter(shown);
    const levels = visible.reduce(function (m, n) { return Math.max(m, n.level || 1); }, 1);
    const W = levels === 1 ? 820 : (levels === 2 ? 920 : 1120);
    const H = levels === 1 ? 600 : (levels === 2 ? 800 : 1000);
    const cx = W / 2, cy = H / 2;
    const RINGS = levels === 1 ? [0, 205] : [0, 150, 275, 390];
    const maxBy = {}, maxShared = {};
    visible.forEach(function (n) {
      const lv = n.level || 1;
      maxBy[lv] = Math.max(maxBy[lv] || 0.001, n.score);
      maxShared[lv] = Math.max(maxShared[lv] || 1, n.shared);
    });
    const firsts = visible.filter(function (n) { return (n.level || 1) === 1; }).sort(function (a, b) {
      const ka = KIND_ORDER.indexOf(a.kind), kb = KIND_ORDER.indexOf(b.kind);
      return ka !== kb ? ka - kb : b.score - a.score;
    });
    const pos = {};
    if (center) pos[center.id] = { x: cx, y: cy };
    const placed = [];
    function place(list, a0, a1, lv) {
      list.forEach(function (n, j) {
        const lo = a0 + (j / list.length) * (a1 - a0), hi = a0 + ((j + 1) / list.length) * (a1 - a0);
        const angle = (lo + hi) / 2;
        const ring = levels === 1 && list.length > 14 && j % 2 ? 250 : RINGS[lv];
        const size = [0, 13, 8, 5][lv];
        const p = { x: cx + ring * Math.cos(angle), y: cy + ring * Math.sin(angle), cos: Math.cos(angle),
                    sin: Math.sin(angle), deg: angle * 180 / Math.PI,
                    r: [0, 6, 4, 3][lv] + size * Math.sqrt(n.score / maxBy[lv]) };
        pos[n.id] = p;
        placed.push(Object.assign({}, n, p, { level: lv }));
        const kids = visible.filter(function (c) { return c.parent === n.id; });
        if (kids.length) place(kids, lo, hi, lv + 1);
      });
    }
    if (center) place(firsts, -Math.PI / 2, 1.5 * Math.PI, 1);
    const kindsPresent = KIND_ORDER.filter(function (k) { return nodes.some(function (n) { return n.kind === k; }); });

    const searchBar = h("form", { className: "flex gap-2", onSubmit: function (e) { e.preventDefault(); search(q); } },
      h("input", { className: inputCls, value: q, placeholder: "Find a person, project, product, topic…",
        onChange: function (e) { setQ(e.target.value); } }),
      h("button", { className: btnCls, type: "submit" }, "Search"));
    const resultChips = results.length ? h("div", { className: "metis-views-bar", style: { flexWrap: "wrap" } },
      results.map(function (r) {
        return h("button", { key: r.id, type: "button", className: "metis-view-chip", onClick: function () { setResults([]); go(r.id, 0); } },
          h("span", { style: { width: ".55rem", height: ".55rem", borderRadius: "50%", background: kindColor(r.kind), display: "inline-block" } }),
          r.name + (r.mentions ? " · " + r.mentions : ""));
      })) : null;

    if (!center) {
      return h("div", { className: "space-y-3" },
        h("h2", { className: "text-lg font-semibold" }, "Map"),
        h("p", { className: "text-sm text-muted-foreground" },
          "Pick a centre to see what appears with it in your notes. Click a node to see what connects them; re-centre to keep exploring."),
        searchBar, busy ? h("p", { className: "text-xs text-muted-foreground" }, "Loading…") : resultChips, h(Notice, { text: msg, error: true }));
    }

    return h("div", { className: "space-y-3" },
      h("div", { className: "flex items-baseline gap-2 flex-wrap" },
        h("h2", { className: "text-lg font-semibold" }, "Map"),
        trail.map(function (t, i) {
          return h(React.Fragment, { key: i + t.id }, i ? h("span", { className: "text-xs text-muted-foreground" }, "›") : null,
            h("button", { type: "button", className: "text-sm" + (i === trail.length - 1 ? " font-semibold" : " underline"),
              style: { background: "none", border: 0, color: "inherit", cursor: "pointer", padding: 0 },
              onClick: function () { if (i < trail.length - 1) go(t.id, i); } }, t.name));
        })),
      searchBar, resultChips,
      h("div", { className: "metis-views-bar" },
        h("span", { className: "text-xs text-muted-foreground", style: { alignSelf: "center" } }, "Levels"),
        [1, 2, 3].map(function (d) {
          return h("button", { key: "d" + d, type: "button", className: "metis-view-chip" + (depth === d ? " active" : ""),
            onClick: function () { setDepth(d); go(center.id, undefined, d); } }, String(d));
        }),
        h("span", { style: { width: ".75rem" } }),
        kindsPresent.map(function (k) {
        return h("button", { key: k, type: "button", className: "metis-view-chip" + (hidden[k] ? "" : " active"),
          onClick: function () { const o = Object.assign({}, hidden); o[k] = !o[k]; setHidden(o); } },
          h("span", { style: { width: ".55rem", height: ".55rem", borderRadius: "50%", background: kindColor(k), display: "inline-block" } }),
          k + "s");
      })),
      h("div", { className: "metis-map-grid" },
        h("div", { className: "rounded-lg border", style: { position: "relative", opacity: busy ? 0.5 : 1 } },
          h("svg", { viewBox: "0 0 " + W + " " + H, style: { width: "100%", height: "auto", display: "block" }, role: "img",
            "aria-label": "Map centred on " + center.name },
            placed.map(function (n) {
              const from = pos[n.parent] || pos[center.id];
              return h("line", { key: "l" + n.id, x1: from.x, y1: from.y, x2: n.x, y2: n.y, stroke: kindColor(n.kind),
                strokeOpacity: selected && selected.id === n.id ? 0.9 : [0, 0.35, 0.25, 0.18][n.level],
                strokeWidth: [0, 1, 0.8, 0.6][n.level] + [0, 3, 1.5, 0.8][n.level] * (n.shared / maxShared[n.level]) });
            }),
            h("circle", { cx: cx, cy: cy, r: 38, fill: kindColor(center.kind), fillOpacity: 0.18, stroke: kindColor(center.kind), strokeWidth: 2 }),
            h("text", { x: cx, y: cy - 2, textAnchor: "middle", fontSize: 14, fontWeight: 600, fill: "currentColor" }, shortName(center.name, 20)),
            h("text", { x: cx, y: cy + 15, textAnchor: "middle", fontSize: 10, fill: "currentColor", opacity: 0.6 }, center.docs + " notes"),
            placed.map(function (n) {
              const isSel = selected && selected.id === n.id;
              // Outer ring labels point outward along their branch (flipped on the left so they read
              // left-to-right); inner labels sit beside or above/below their node.
              const radial = n.level === 3 || (n.level === 2 && Math.abs(n.cos) < 0.35);
              const edge = 0.25;
              const anchor = radial ? (n.cos >= 0 ? "start" : "end")
                : (n.cos > edge ? "start" : (n.cos < -edge ? "end" : "middle"));
              const gap = n.r + 4;
              const dx = radial ? gap * n.cos : (anchor === "start" ? n.r + 5 : (anchor === "end" ? -n.r - 5 : 0));
              const dy = radial ? gap * n.sin + 3 : (anchor === "middle" ? (n.y < cy ? -n.r - 6 : n.r + 13) : 4);
              const rotate = radial ? "rotate(" + (n.cos >= 0 ? n.deg : n.deg + 180) + " " + (n.x + dx) + " " + (n.y + dy - 3) + ")" : undefined;
              const parentName = n.parent && byId[n.parent] ? byId[n.parent].name : center.name;
              return h("g", { key: n.id, style: { cursor: "pointer" }, onClick: function () { pick(n); },
                onDoubleClick: function () { go(n.id); } },
                h("title", null, n.name + " — " + n.shared + " notes with " + parentName),
                h("circle", { cx: n.x, cy: n.y, r: n.r, fill: kindColor(n.kind), fillOpacity: isSel ? 0.95 : [0, 0.75, 0.6, 0.5][n.level],
                  stroke: isSel ? "currentColor" : "none", strokeWidth: 2 }),
                h("text", { x: n.x + dx, y: n.y + dy, textAnchor: anchor, transform: rotate, fontSize: [0, 12, 10, 9][n.level], fill: "currentColor",
                  opacity: [0, 1, 0.85, 0.7][n.level], fontWeight: isSel ? 600 : 400 }, shortName(n.name, [0, 22, 18, 16][n.level])));
            })),
          !placed.length ? h("p", { className: "text-sm text-muted-foreground", style: { position: "absolute", top: "45%", width: "100%", textAlign: "center" } },
            "Nothing appears with " + center.name + " in at least two notes yet.") : null),
        h("div", { className: "rounded-lg border p-3 space-y-2" },
          selected ? h(React.Fragment, null,
            h("div", { className: "flex items-center justify-between gap-2" },
              h("div", null,
                h("div", { className: "text-sm font-semibold" },
                  (selected.parent && byId[selected.parent] ? byId[selected.parent].name : center.name) + " ↔ " + selected.name),
                h("div", { className: "text-xs text-muted-foreground" }, selected.kind + " · level " + selected.level + " · " + selected.shared + " shared notes")),
              h("button", { className: primaryCls, type: "button", onClick: function () { go(selected.id); } }, "Re-centre")),
            !link ? h("p", { className: "text-xs text-muted-foreground" }, "Loading…") : h(React.Fragment, null,
              link.items.length ? h("div", { className: "space-y-1" }, link.items.map(function (i) {
                return h("div", { key: i.id, className: "text-sm rounded-md border px-2 py-1" },
                  h("span", { className: "metis-badge tag", style: { marginRight: ".4rem" } }, i.type.toLowerCase()), i.statement,
                  h("div", { className: "text-xs text-muted-foreground" }, (i.occurred_on ? String(i.occurred_on).slice(0, 10) + " · " : "") + (i.source_title || "")));
              })) : h("p", { className: "text-xs text-muted-foreground" }, "No extracted decisions or facts name them yet (knowledge items fill in nightly)."),
              link.notes.length ? h(React.Fragment, null,
                h("div", { className: "text-xs font-medium" }, "Shared notes" + (link.shared_notes > link.notes.length ? " (latest " + link.notes.length + " of " + link.shared_notes + ")" : "")),
                link.notes.map(function (n) {
                  return h("div", { key: n.id, className: "text-xs", style: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
                    "• " + shortName(n.title || "(untitled)", 110));
                })) : null))
          : h("p", { className: "text-sm text-muted-foreground" },
              "Click a node to see what connects it to " + center.name + ". Double-click, or use Re-centre, to move the map."),
          h(Notice, { text: msg, error: true }))));
  }

  // --------------------------------------------------------------- Planning
  function Planning() {
    const [data, setData] = React.useState(null);
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    const [seed, setSeed] = React.useState({ title: "", note: "", engine: "" });
    const [focus, setFocus] = React.useState({ engine: "", notes: "" });
    function say(text, isErr) { setMsg(text); setErr(!!isErr); }
    function load() {
      api("/planning").then(function (d) {
        setData(d);
        const current = d.focus || {};
        setFocus({ engine: current.engine || "", notes: current.notes || "" });
      }).catch(function (x) { say(x.message, true); });
    }
    React.useEffect(load, []);
    function addSeed(e) {
      e.preventDefault();
      post("/planning/seeds", { title: seed.title, note: seed.note, engine: seed.engine })
        .then(function () { setSeed({ title: "", note: "", engine: "" }); say("Saved in your head."); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function promote(id) {
      post("/planning/seeds/" + id + "/promote", { kind: "project" })
        .then(function () { say("Promoted to a project. Outcome and dates stay empty until you fill them."); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function discard(id) {
      post("/planning/seeds/" + id + "/discard", {})
        .then(function () { say("Discarded."); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function saveScore(slug, score, notes) {
      post("/planning/scores", { engine: slug, score: Number(score), notes: notes })
        .then(function () { say("Score recorded."); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function saveDefinition(slug, description) {
      api("/planning/engines/" + encodeURIComponent(slug) + "/definition", {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ description: description }),
      }).then(function () { say("Definition saved."); load(); }).catch(function (x) { say(x.message, true); });
    }
    function saveFocus(e) {
      e.preventDefault();
      api("/planning/focus", {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ engine: focus.engine, notes: focus.notes }),
      }).then(function () { say("Seasonal focus saved."); load(); }).catch(function (x) { say(x.message, true); });
    }
    if (!data) {
      return h("div", { className: "space-y-3" },
        h("h2", { className: "text-lg font-semibold" }, "Planning"),
        err ? h(Notice, { text: msg, error: true }) : h("p", { className: "text-sm text-muted-foreground" }, "Loading…"));
    }
    const engines = data.engines || [];
    const present = engines.filter(function (row) { return row.present; });
    const mix = data.note_mix || {};
    const week = (mix.week && mix.week.engines) || {};
    const quarter = (mix.quarter && mix.quarter.engines) || {};
    const projects = data.projects_by_engine || {};
    const lowest = data.lowest;
    function mixCount(bucket, slug) {
      const row = bucket[slug] || {};
      return (row.documents || 0) + " notes · " + (row.items || 0) + " items";
    }
    return h("div", { className: "space-y-4" },
      h("div", null,
        h("h2", { className: "text-lg font-semibold" }, "Planning"),
        h("p", { className: "text-sm text-muted-foreground" },
          "Projects and systems still in your head, then the Life Engine audit. Metis does not invent a score. " +
          (data.quarter ? "Quarter " + data.quarter + ". " : "") +
          "A routine checklist waits for a later slice; promotion creates a project with DRIVE fields empty.")),
      h("div", { className: "rounded-lg border p-4 space-y-3" },
        h("div", { className: "text-sm font-medium" }, "Stuck in my head"),
        (data.seeds || []).length ? h("div", { className: "space-y-1" }, (data.seeds || []).map(function (row) {
          return h("div", { key: row.id, className: "flex items-center justify-between gap-2 rounded-md border p-2" },
            h("div", { className: "min-w-0" },
              h("div", { className: "text-sm" }, row.title, h("span", { className: "text-xs text-muted-foreground" }, " · " + (row.engine || ""))),
              row.note ? h("div", { className: "text-xs text-muted-foreground" }, row.note) : null),
            h("div", { className: "flex gap-1 shrink-0" },
              h("button", { className: primaryCls, type: "button", onClick: function () { promote(row.id); } }, "Promote to project"),
              h("button", { className: btnCls, type: "button", onClick: function () { discard(row.id); } }, "Discard")));
        })) : h("p", { className: "text-xs text-muted-foreground" }, "Nothing parked here."),
        h("form", { onSubmit: addSeed, className: "metis-fields", style: { alignItems: "end" } },
          h(Field, { label: "Title" }, h("input", { className: inputCls, value: seed.title, placeholder: "A project or system",
            onChange: function (e) { setSeed(Object.assign({}, seed, { title: e.target.value })); } })),
          h(Field, { label: "Note" }, h("input", { className: inputCls, value: seed.note,
            onChange: function (e) { setSeed(Object.assign({}, seed, { note: e.target.value })); } })),
          h(Field, { label: "Engine" }, h("select", { className: inputCls, value: seed.engine,
            onChange: function (e) { setSeed(Object.assign({}, seed, { engine: e.target.value })); } },
            h("option", { value: "" }, "Required"),
            present.map(function (row) { return h("option", { key: row.slug, value: row.slug }, row.name); }))),
          h("button", { className: primaryCls, type: "submit" }, "Add"))),
      h("div", { className: "rounded-lg border p-4 space-y-3" },
        h("div", { className: "text-sm font-medium" }, "Life Engine audit"),
        h("p", { className: "text-xs text-muted-foreground" },
          lowest
            ? "Lowest recorded score is " + lowest.score + " (" + lowest.engines.join(", ") + "). That is the engine to inspect — Meer calls a weak engine multiplying by zero. Only scores you enter are shown."
            : "No scores yet. The first quarterly audit starts from a blank history."),
        engines.map(function (row) {
          return h("form", { key: row.slug, className: "rounded-md border p-2 space-y-2",
            onSubmit: function (e) {
              e.preventDefault();
              const form = e.target;
              if (!row.present) { say("That engine is not in Metis yet.", true); return; }
              saveDefinition(row.slug, form.definition.value);
              if (form.score.value) saveScore(row.slug, form.score.value, form.notes.value);
            } },
            h("div", { className: "text-sm font-medium" }, row.name, h("span", { className: "text-xs text-muted-foreground" }, " · " + row.slug)),
            h("div", { className: "text-xs text-muted-foreground" },
              "This week " + mixCount(week, row.slug) + " · this quarter " + mixCount(quarter, row.slug) +
              (row.latest_score ? " · latest " + row.latest_score.score + " on " + row.latest_score.scored_on : " · no score yet")),
            row.present ? h("input", { className: inputCls, name: "definition", defaultValue: row.description || "", placeholder: "10/10 looks like…" }) : h("p", { className: "text-xs text-muted-foreground" }, "Not created yet."),
            row.present ? h("div", { className: "flex gap-2" },
              h("input", { className: inputCls, name: "score", type: "number", min: "1", max: "10", placeholder: "1–10", style: { maxWidth: "6rem" } }),
              h("input", { className: inputCls, name: "notes", placeholder: "Ripple / surplus", defaultValue: "" }),
              h("button", { className: primaryCls, type: "submit" }, "Save")) : null);
        })),
      h("div", { className: "rounded-lg border p-4 space-y-3" },
        h("div", { className: "text-sm font-medium" }, "Seasonal focus"),
        h("p", { className: "text-xs text-muted-foreground" }, "One engine for this quarter. Editable anytime. It does not hide the others."),
        h("form", { onSubmit: saveFocus, className: "metis-fields", style: { alignItems: "end" } },
          h(Field, { label: "Engine" }, h("select", { className: inputCls, value: focus.engine,
            onChange: function (e) { setFocus(Object.assign({}, focus, { engine: e.target.value })); } },
            h("option", { value: "" }, "Choose"),
            present.map(function (row) { return h("option", { key: row.slug, value: row.slug }, row.name); }))),
          h(Field, { label: "Notes" }, h("input", { className: inputCls, value: focus.notes,
            onChange: function (e) { setFocus(Object.assign({}, focus, { notes: e.target.value })); } })),
          h("button", { className: primaryCls, type: "submit" }, "Save focus"))),
      h("div", { className: "rounded-lg border p-4 space-y-2" },
        h("div", { className: "text-sm font-medium" }, "DRIVE projects by engine"),
        Object.keys(projects).length ? Object.keys(projects).map(function (slug) {
          return h("div", { key: slug },
            h("div", { className: "text-xs font-medium" }, slug),
            projects[slug].map(function (project) {
              return h("div", { key: project.id, className: "text-sm" }, project.title,
                h("span", { className: "text-xs text-muted-foreground" },
                  " · " + project.status + (project.target_date ? " · " + project.target_date : "") +
                  (project.desired_outcome ? "" : " · outcome empty")));
            }));
        }) : h("p", { className: "text-xs text-muted-foreground" }, "No current projects.")),
      h(Notice, { text: msg, error: err }));
  }

  // ---------------------------------------------------------------- Admin
  function Admin() {
    const [areas, setAreas] = React.useState([]);
    const [engineRows, setEngineRows] = React.useState([]);
    const [projects, setProjects] = React.useState([]);
    const [tasks, setTasks] = React.useState([]);
    const [engineForm, setEngineForm] = React.useState({ slug: "", description: "" });
    const [areaForm, setAreaForm] = React.useState({ name: "", parent: "", description: "", work: false });
    const [editQueue, setEditQueue] = React.useState(null);
    const [proj, setProj] = React.useState({ title: "", area: "" });
    const [dep, setDep] = React.useState({ task: "", on: "" });
    const [imp, setImp] = React.useState("");
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);

    function load() {
      api("/areas").then(function (d) { setAreas(d.areas || []); }).catch(function () {});
      api("/engines").then(function (d) { setEngineRows(d.engines || []); }).catch(function () {});
      api("/projects").then(function (d) { setProjects(d.projects || []); }).catch(function () {});
      api("/tasks").then(function (d) { setTasks(d.tasks || []); }).catch(function () {});
    }
    React.useEffect(load, []);
    function say(m, isErr) { setMsg(m); setErr(!!isErr); }

    const LIFE_ENGINES = [
      ["physical-health", "Physical Health"], ["emotions", "Emotions"], ["mind", "Mind"],
      ["relationships", "Relationships"], ["career", "Career"], ["money", "Money"],
      ["environment", "Environment"],
    ];
    function addEngine(e) {
      e.preventDefault();
      const chosen = LIFE_ENGINES.filter(function (row) { return row[0] === engineForm.slug; })[0];
      if (!chosen) { say("Pick one of the seven Life Engines.", true); return; }
      post("/areas", {
        name: chosen[1], engine: engineForm.slug, description: engineForm.description, scope: "PERSONAL",
      }).then(function () {
        setEngineForm({ slug: "", description: "" }); say("Engine created."); load();
      }).catch(function (x) { say(x.message, true); });
    }
    function addArea(e) {
      e.preventDefault();
      post("/areas", {
        name: areaForm.name, parent_area_id: areaForm.parent || null, description: areaForm.description,
        scope: !areaForm.parent && areaForm.work ? "WORK" : "PERSONAL",
      }).then(function () {
        setAreaForm({ name: "", parent: "", description: "", work: false }); say("Legacy area created."); load();
      }).catch(function (x) { say(x.message, true); });
    }
    function saveQueue() {
      api("/areas/" + editQueue.id, { method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: editQueue.name, description: editQueue.description }) })
        .then(function () { setEditQueue(null); say("Engine saved."); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function archiveQueue(id) {
      api("/areas/" + id, { method: "DELETE" }).then(function () { say("Engine archived."); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    const queues = queueIndex(areas).list;
    const engineChoices = queueIndex(engineRows).list;
    function addProject(e) {
      e.preventDefault();
      post("/projects", { title: proj.title, area_id: proj.area || null })
        .then(function () { setProj({ title: "", area: "" }); say("Project created."); load(); })
        .catch(function (x) { say(x.message, true); });
    }
    function addDep(e) {
      e.preventDefault();
      post("/dependencies", { task_id: dep.task, depends_on_task_id: dep.on })
        .then(function () { setDep({ task: "", on: "" }); say("Dependency added."); })
        .catch(function (x) { say(x.message, true); });
    }
    function runImport(e) {
      e.preventDefault();
      say("Importing… this can take a while.");
      post("/imports", { source_path: imp })
        .then(function (d) {
          say(d.status + ": " + d.items_seen + " seen, " + d.items_created + " created, " +
              d.items_updated + " updated, " + d.items_skipped + " skipped, " + d.items_failed + " failed.");
        })
        .catch(function (x) { say(x.message, true); });
    }

    const taskOpts = tasks.map(function (t) { return h("option", { key: t.id, value: t.id }, t.title); });
    const legacyList = queues.filter(function (q) { return !(q.slug && String(q.slug).trim()); });
    const missingEngines = LIFE_ENGINES.filter(function (row) {
      return !engineRows.some(function (item) { return item.slug === row[0]; });
    });
    function queueRow(q) {
      if (editQueue && editQueue.id === q.id) {
        return h("div", { key: q.id, className: "rounded-md border p-2 space-y-2" },
          h("input", { className: inputCls, value: editQueue.name,
            onChange: function (e) { setEditQueue(Object.assign({}, editQueue, { name: e.target.value })); } }),
          h("input", { className: inputCls, value: editQueue.description, placeholder: "What belongs here (guides triage)",
            onChange: function (e) { setEditQueue(Object.assign({}, editQueue, { description: e.target.value })); } }),
          h("div", { className: "flex gap-2" },
            h("button", { className: primaryCls, type: "button", onClick: saveQueue }, "Save"),
            h("button", { className: btnCls, type: "button", onClick: function () { setEditQueue(null); } }, "Cancel")));
      }
      return h("div", { key: q.id, className: "flex items-center justify-between gap-2 rounded-md border p-2" },
        h("div", { className: "min-w-0" },
          h("div", { className: "text-sm" }, q.path,
            q.slug ? h("span", { className: "text-xs text-muted-foreground" }, " · " + q.slug) : h("span", { className: "metis-badge", style: { marginLeft: ".5rem" } }, "legacy area"),
            q.scope === "WORK" ? h("span", { className: "metis-badge project", style: { marginLeft: ".5rem" } }, "work") : null,
            h("span", { className: "text-xs text-muted-foreground" }, " · " + (q.open_tasks || 0) + " open")),
          q.description ? h("div", { className: "text-xs text-muted-foreground" }, q.description) : null),
        h("div", { className: "flex gap-1 shrink-0" },
          h("button", { className: btnCls, type: "button",
            onClick: function () { setEditQueue({ id: q.id, name: q.name, description: q.description || "" }); } }, "Edit"),
          h("button", { className: btnCls, type: "button", onClick: function () { archiveQueue(q.id); } }, "Archive")));
    }
    return h("div", { className: "grid md:grid-cols-2 gap-3" },
      h("div", { className: "rounded-lg border p-4 space-y-3 md:col-span-2" },
        h("div", { className: "text-sm font-medium" }, "Engines"),
        h("p", { className: "text-xs text-muted-foreground" },
          "A Life Engine has one of the seven slugs. Add engine creates that row. A legacy area has no slug and does not appear in engine pickers."),
        engineChoices.length ? h("div", { className: "space-y-1" }, engineChoices.map(queueRow)) : h("p", { className: "text-xs text-muted-foreground" }, "No engines yet. Add one below, or run life_engines apply."),
        missingEngines.length ? h("form", { onSubmit: addEngine, className: "metis-fields", style: { alignItems: "end" } },
          h(Field, { label: "New engine" }, h("select", { className: inputCls, value: engineForm.slug,
            onChange: function (e) { setEngineForm(Object.assign({}, engineForm, { slug: e.target.value })); } },
            h("option", { value: "" }, "Choose an engine"),
            missingEngines.map(function (row) { return h("option", { key: row[0], value: row[0] }, row[1]); }))),
          h(Field, { label: "10/10 definition" }, h("input", { className: inputCls, value: engineForm.description,
            onChange: function (e) { setEngineForm(Object.assign({}, engineForm, { description: e.target.value })); } })),
          h("button", { className: primaryCls, type: "submit" }, "Add engine")) : h("p", { className: "text-xs text-muted-foreground" }, "All seven Life Engines exist."),
        h("div", { className: "text-sm font-medium" }, "Legacy areas"),
        h("p", { className: "text-xs text-muted-foreground" },
          "This is not a Life Engine. Use it only for an older area that is still waiting on a proposal."),
        legacyList.length ? h("div", { className: "space-y-1" }, legacyList.map(queueRow)) : h("p", { className: "text-xs text-muted-foreground" }, "No legacy areas."),
        h("form", { onSubmit: addArea, className: "metis-fields", style: { alignItems: "end" } },
          h(Field, { label: "Legacy area" }, h("input", { className: inputCls, value: areaForm.name, placeholder: "Name",
            onChange: function (e) { setAreaForm(Object.assign({}, areaForm, { name: e.target.value })); } })),
          h(Field, { label: "Inside" }, h(QueueSelect, { queues: queues, value: areaForm.parent, emptyLabel: "Top level",
            onChange: function (v) { setAreaForm(Object.assign({}, areaForm, { parent: v })); } })),
          h(Field, { label: "Description" }, h("input", { className: inputCls, value: areaForm.description,
            onChange: function (e) { setAreaForm(Object.assign({}, areaForm, { description: e.target.value })); } })),
          h("div", { className: "flex items-center gap-3" },
            areaForm.parent ? null : h("label", { className: "flex items-center gap-1 text-sm" },
              h("input", { type: "checkbox", checked: areaForm.work,
                onChange: function (e) { setAreaForm(Object.assign({}, areaForm, { work: e.target.checked })); } }), "Work"),
            h("button", { className: primaryCls, type: "submit" }, "Add area")))),
      h("div", { className: "rounded-lg border p-4 space-y-2" },
        h("div", { className: "text-sm font-medium" }, "New project"),
        h("form", { onSubmit: addProject, className: "space-y-2" },
          h("input", { className: inputCls, value: proj.title, placeholder: "Project title",
            onChange: function (e) { setProj(Object.assign({}, proj, { title: e.target.value })); } }),
          h(QueueSelect, { queues: engineChoices, value: proj.area, emptyLabel: "No engine",
            onChange: function (v) { setProj(Object.assign({}, proj, { area: v })); } }),
          h("button", { className: primaryCls, type: "submit" }, "Add project")),
        h("div", { className: "text-xs text-muted-foreground" }, projects.length + " project(s)")),
      h("div", { className: "rounded-lg border p-4 space-y-2" },
        h("div", { className: "text-sm font-medium" }, "Task dependency"),
        h("form", { onSubmit: addDep, className: "space-y-2" },
          h(Field, { label: "Task" }, h("select", { className: inputCls, value: dep.task,
            onChange: function (e) { setDep(Object.assign({}, dep, { task: e.target.value })); } },
            h("option", { value: "" }, "Select a task"), taskOpts)),
          h(Field, { label: "Depends on" }, h("select", { className: inputCls, value: dep.on,
            onChange: function (e) { setDep(Object.assign({}, dep, { on: e.target.value })); } },
            h("option", { value: "" }, "Select a task"), taskOpts)),
          h("button", { className: primaryCls, type: "submit" }, "Add dependency")),
        h("p", { className: "text-xs text-muted-foreground" }, "Cycles are rejected before anything is written.")),
      h("div", { className: "rounded-lg border p-4 space-y-2" },
        h("div", { className: "text-sm font-medium" }, "Import Mem export"),
        h("form", { onSubmit: runImport, className: "flex gap-2" },
          h("input", { className: inputCls, value: imp, placeholder: "exports/mem",
            onChange: function (e) { setImp(e.target.value); } }),
          h("button", { className: primaryCls, type: "submit" }, "Import")),
        h("p", { className: "text-xs text-muted-foreground" },
          "Path is relative to the server import root. Imports are idempotent, so re-running skips unchanged notes.")),
      h("div", { className: "md:col-span-2" }, h(Notice, { text: msg, error: err })));
  }

  // ------------------------------------------------------------------ Travel
  // Flights and hotel stays Outlook added to the work calendar (metis_travel_sync.py), plus
  // hotel totals and charges (AA extras, Uber) from personal Gmail (travel_email.py), for
  // expense reports. Booked, not proof of travel; corporate ticket fares are not included.
  // The month opens on every item. Work/Personal is a tag James can change; re-syncs keep it.
  const AIRLINES = { united: "United", american: "American", delta: "Delta" };
  function airlineName(slug) {
    return AIRLINES[slug] || slug.split("-").map(function (w) { return w.charAt(0).toUpperCase() + w.slice(1); }).join(" ");
  }

  function monthRange(ym) {
    const y = Number(ym.slice(0, 4)), m = Number(ym.slice(5, 7));
    const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
    return [ym + "-01", ym + "-" + String(last).padStart(2, "0")];
  }
  function shiftMonth(ym, delta) {
    const d = new Date(Date.UTC(Number(ym.slice(0, 4)), Number(ym.slice(5, 7)) - 1 + delta, 1));
    return d.toISOString().slice(0, 7);
  }
  function nights(stay) {
    return Math.round((Date.parse(stay.check_out) - Date.parse(stay.check_in)) / 86400000);
  }
  function shortDate(iso) {
    return new Date(iso + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }
  const SCOPES = [["WORK", "Work"], ["PERSONAL", "Personal"], ["ALL", "All"]];
  function money(total, currency) {
    if (total == null) return "";
    return currency === "USD" ? "$" + Number(total).toFixed(2) : Number(total).toFixed(2) + " " + (currency || "");
  }
  function sumByCurrency(rows) {
    const sums = {};
    rows.forEach(function (r) { if (r.total != null) sums[r.currency] = (sums[r.currency] || 0) + Number(r.total); });
    return Object.keys(sums).map(function (c) { return money(sums[c], c); }).join(" + ");
  }
  function travelCsv(flights, stays, charges) {
    const head = ["Type", "Scope", "Date", "End date", "Airline / Hotel / Provider", "From", "To", "Flight",
      "Confirmation", "Description", "Amount", "Currency"];
    const cell = function (v) { const t = v == null ? "" : String(v); return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t; };
    const rows = stays.map(function (s) {
      return ["Hotel", s.scope, s.check_in, s.check_out, s.hotel, "", "", "", s.confirmation_code,
        "Estimated stay total", s.total, s.currency];
    }).concat(flights.filter(function (f) { return !f.not_flown; }).map(function (f) {
      return ["Flight", f.scope, f.flight_date, "", airlineName(f.airline), f.origin, f.destination, f.flight_number,
        f.confirmation_code, "", f.fare_total, f.currency];
    })).concat((charges || []).map(function (c) {
      return [c.kind === "ride" ? "Ride" : "Airline extra", c.scope, c.charge_date, "", airlineName(c.provider), "", "", "",
        c.confirmation_code, c.description, c.total, c.currency];
    })).sort(function (x, y) { return x[2] < y[2] ? -1 : x[2] > y[2] ? 1 : 0; });
    return [head].concat(rows).map(function (r) { return r.map(cell).join(","); }).join("\n") + "\n";
  }

  function Travel() {
    const [month, setMonth] = React.useState(new Date().toISOString().slice(0, 7));
    const [scope, setScope] = React.useState("ALL");
    const [data, setData] = React.useState(null);
    const [err, setErr] = React.useState("");
    React.useEffect(function () {
      const r = monthRange(month);
      setData(null); setErr("");
      api("/travel?start=" + r[0] + "&end=" + r[1] + "&scope=" + scope).then(setData).catch(function (e) { setErr(e.message); });
    }, [month, scope]);
    const flights = (data && data.flights) || [];
    const stays = (data && data.stays) || [];
    const charges = (data && data.charges) || [];
    function setItemScope(kind, item, next) {
      setErr("");
      api("/travel/" + kind + "/" + item.id + "/scope", { method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scope: next }) })
        .then(function (r) {
          const key = kind === "flight" ? "flights" : kind === "stay" ? "stays" : "charges";
          setData(Object.assign({}, data, { [key]: data[key].flatMap(function (x) {
            if (x.id !== item.id) return [x];
            if (scope !== "ALL" && r.scope !== scope) return [];
            return [Object.assign({}, x, { scope: r.scope })];
          }) }));
        })
        .catch(function (e) { setErr(e.message); });
    }
    function scopeTag(kind, item) {
      const next = item.scope === "PERSONAL" ? "WORK" : "PERSONAL";
      const label = item.scope === "PERSONAL" ? "Personal" : "Work";
      return h("button", { className: "rounded-md border px-2 py-0.5 text-xs", type: "button",
        style: { marginLeft: ".4rem" },
        title: next === "WORK" ? "Mark as work" : "Mark as personal",
        onClick: function () { setItemScope(kind, item, next); } }, label);
    }
    const flown = flights.filter(function (f) { return !f.not_flown; });
    function toggleFlown(f) {
      setErr("");
      api("/travel/flights/" + f.id + "/not-flown", { method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ not_flown: !f.not_flown }) })
        .then(function (r) {
          setData(Object.assign({}, data, { flights: data.flights.map(function (x) {
            return x.id === f.id ? Object.assign({}, x, { not_flown: r.not_flown }) : x;
          }) }));
        })
        .catch(function (e) { setErr(e.message); });
    }
    const byDate = {};
    flights.forEach(function (f) { (byDate[f.flight_date] = byDate[f.flight_date] || []).push(f); });
    const days = Object.keys(byDate).sort();
    function exportCsv() {
      const blob = new Blob([travelCsv(flights, stays, charges)], { type: "text/csv" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "travel-" + month + "-" + scope.toLowerCase() + ".csv";
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    }
    const synced = data && data.last_synced ? new Date(data.last_synced).toLocaleString() : "never";
    const plural = function (n, w) { return n + " " + w + (n === 1 ? "" : "s"); };
    return h("div", { className: "space-y-3" },
      h("div", { className: "flex items-center gap-2 flex-wrap" },
        h("h2", { className: "text-lg font-semibold mr-2" }, "Travel"),
        h("button", { className: btnCls, type: "button", "aria-label": "Previous month", onClick: function () { setMonth(shiftMonth(month, -1)); } }, "‹"),
        h("input", { className: btnCls, type: "month", value: month, "aria-label": "Month",
          onChange: function (e) { if (e.target.value) setMonth(e.target.value); } }),
        h("button", { className: btnCls, type: "button", "aria-label": "Next month", onClick: function () { setMonth(shiftMonth(month, 1)); } }, "›"),
        SCOPES.map(function (sc) {
          return h("button", { key: sc[0], type: "button", onClick: function () { setScope(sc[0]); },
            className: "metis-view-chip" + (scope === sc[0] ? " active" : "") }, sc[1]);
        }),
        h("button", { className: primaryCls, type: "button", disabled: !(flights.length || stays.length || charges.length), onClick: exportCsv }, "Export CSV")),
      h("p", { className: "text-xs text-muted-foreground" },
        plural(flown.length, "flight") + (flights.length > flown.length ? " (+" + (flights.length - flown.length) + " not flown)" : "") +
        " · " + plural(stays.length, "hotel stay") + " · " + plural(charges.length, "charge") + " · last synced " + synced +
        " · itineraries from your work calendar (booked, not proof of travel); totals and charges from Gmail"),
      err ? h(Notice, { text: err, error: true }) : null,
      !data && !err ? h("p", { className: "text-sm text-muted-foreground" }, "Loading…") : null,
      data && !flights.length && !stays.length && !charges.length ? h("p", { className: "text-sm text-muted-foreground" }, "No travel this month.") : null,
      stays.length ? h("div", { className: "metis-task-table" },
        h("div", { className: "metis-group-header" }, "Hotels"),
        stays.map(function (s) {
          return h("div", { key: s.id || s.hotel + s.check_in, className: "metis-task-row", style: { cursor: "default" } },
            h("div", { className: "text-sm font-medium", style: { minWidth: "9rem" } },
              shortDate(s.check_in) + " – " + shortDate(s.check_out)),
            h("div", { className: "text-sm", style: { flex: 1 } }, s.hotel, scopeTag("stay", s),
              s.address ? h("div", { className: "text-xs text-muted-foreground" }, s.address) : null),
            h("div", { className: "text-sm text-muted-foreground" },
              [plural(nights(s), "night"), s.confirmation_code ? "Conf " + s.confirmation_code : null].filter(Boolean).join(" · ")),
            h("div", { className: "text-sm", style: { minWidth: "5rem", textAlign: "right" } }, money(s.total, s.currency)));
        })) : null,
      days.length ? h("div", { className: "metis-task-table" },
        days.map(function (d) {
          return h(React.Fragment, { key: d },
            h("div", { className: "metis-group-header" },
              new Date(d + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })),
            byDate[d].map(function (f) {
              const time = f.departs_at ? new Date(f.departs_at).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" }) : "";
              return h("div", { key: f.id, className: "metis-task-row", style: { cursor: "default", opacity: f.not_flown ? 0.5 : 1 } },
                h("div", { className: "text-sm text-muted-foreground", style: { minWidth: "4.5rem" } }, time),
                h("div", { className: "text-sm font-medium", style: { minWidth: "6rem", textDecoration: f.not_flown ? "line-through" : "none" } }, f.origin + " → " + f.destination),
                h("div", { className: "text-sm", style: { minWidth: "7rem" } }, airlineName(f.airline) + (f.flight_number ? " " + f.flight_number : "")),
                h("div", { className: "text-sm text-muted-foreground", style: { flex: 1 } },
                  f.confirmation_code ? "Conf " + f.confirmation_code : "", scopeTag("flight", f)),
                h("div", { className: "text-sm" }, f.fare_total != null ? f.fare_total + " " + (f.currency || "") : ""),
                h("button", { className: "rounded-md border px-2 py-0.5 text-xs", type: "button",
                  title: f.not_flown ? "Count this flight again" : "Booked but not taken: leave it out of the CSV",
                  onClick: function () { toggleFlown(f); } }, f.not_flown ? "Mark flown" : "Not flown"));
            }));
        })) : null,
      charges.length ? h("div", { className: "metis-task-table" },
        h("div", { className: "metis-group-header" }, h("span", null, "Charges"), h("span", null, sumByCurrency(charges))),
        charges.map(function (c, i) {
          return h("div", { key: c.id || c.charge_date + c.description + i, className: "metis-task-row", style: { cursor: "default" } },
            h("div", { className: "text-sm text-muted-foreground", style: { minWidth: "4.5rem" } }, shortDate(c.charge_date)),
            h("div", { className: "text-sm", style: { minWidth: "7rem" } }, c.kind === "ride" ? "Uber" : airlineName(c.provider)),
            h("div", { className: "text-sm", style: { flex: 1 } }, c.description, scopeTag("charge", c)),
            h("div", { className: "text-sm", style: { minWidth: "5rem", textAlign: "right" } }, money(c.total, c.currency)));
        })) : null);
  }


  // ---------------------------------------------------------------- Activity
  // Workouts, steps, sleep and weight. Quick log ("11 push-ups"), edit/delete, the steps goal
  // that decides streak days, and the Samsung Health export upload (idempotent import).
  const ACT_MAX_UPLOAD = 300 * 1024 * 1024;
  function actMiles(m) { return m == null ? "" : (m / 1609.344).toFixed(m < 16093 ? 2 : 1) + " mi"; }
  function actLb(kg) { return kg == null ? "" : (kg * 2.20462).toFixed(1) + " lb"; }
  function actDur(s) {
    if (!s) return "";
    const m = Math.round(s / 60);
    if (s < 120) return s + " s";
    return m >= 60 ? Math.floor(m / 60) + " h " + (m % 60 ? (m % 60) + " min" : "") : m + " min";
  }
  function actSleep(min) { return min == null ? "—" : Math.floor(min / 60) + "h " + String(min % 60).padStart(2, "0") + "m"; }
  function actAmount(a) {
    return [a.sets && a.reps ? a.sets + " × " + a.reps : (a.reps ? a.reps + " reps" : null),
      a.duration_s ? actDur(a.duration_s) : null, a.distance_m ? actMiles(a.distance_m) : null,
      a.avg_hr ? a.avg_hr + " bpm" : null].filter(Boolean).join(" · ");
  }
  function actTodayISO() {
    return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Chicago" }).format(new Date());
  }
  function ActCard(props) {
    return h("div", { className: "metis-pane", style: { minHeight: 0, padding: ".9rem 1rem", gap: ".25rem" } },
      h("div", { className: "text-xs text-muted-foreground" }, props.title),
      h("div", { className: "text-2xl font-semibold" }, props.value),
      props.sub ? h("div", { className: "text-xs text-muted-foreground" }, props.sub) : null);
  }
  function ActStepsChart(props) {
    const pts = props.points || [], goal = props.goal || 8000;
    const max = Math.max(goal * 1.15, ...pts.map(function (p) { return p.steps || 0; }));
    const W = 600, H = 140, bw = W / Math.max(pts.length, 1);
    const y = function (v) { return H - (v / max) * (H - 10); };
    return h("svg", { viewBox: "0 0 " + W + " " + (H + 16), style: { width: "100%", height: "auto" }, role: "img",
      "aria-label": "Steps for the last 30 days" },
      pts.map(function (p, i) {
        const v = p.steps || 0;
        return h("g", { key: p.date },
          h("rect", { x: i * bw + 2, y: y(v), width: bw - 4, height: H - y(v), rx: 2,
            fill: p.qualifies ? "rgba(34,197,94,.75)" : "rgba(127,127,127,.45)" },
            h("title", null, p.date + ": " + (p.steps == null ? "no data" : p.steps.toLocaleString() + " steps" + (p.steps_source === "manual" ? " (manual)" : "")) +
              (p.workouts ? " · " + p.workouts + " workout" + (p.workouts === 1 ? "" : "s") : ""))),
          p.workouts ? h("circle", { cx: i * bw + bw / 2, cy: H + 8, r: 3, fill: "rgba(99,102,241,.9)" }) : null);
      }),
      h("line", { x1: 0, x2: W, y1: y(goal), y2: y(goal), stroke: "currentColor", strokeDasharray: "4 4", opacity: 0.5 }),
      h("text", { x: W - 4, y: y(goal) - 4, textAnchor: "end", fontSize: 11, fill: "currentColor", opacity: 0.7 },
        "goal " + goal.toLocaleString()));
  }
  function ActWeightChart(props) {
    const pts = props.points || [];
    if (pts.length < 2) return h("p", { className: "text-xs text-muted-foreground" },
      pts.length ? "One weighing so far: " + actLb(pts[0].weight_kg) + " on " + shortDate(pts[0].date) + "." : "No weight yet: enter it above or import from Samsung Health.");
    const vals = pts.map(function (p) { return p.weight_kg; });
    const lo = Math.min.apply(null, vals) - 0.5, hi = Math.max.apply(null, vals) + 0.5;
    const W = 600, H = 100;
    const t0 = new Date(pts[0].date).getTime(), t1 = new Date(pts[pts.length - 1].date).getTime() || t0 + 1;
    const xy = pts.map(function (p) {
      return [((new Date(p.date).getTime() - t0) / Math.max(t1 - t0, 1)) * (W - 20) + 10, H - ((p.weight_kg - lo) / (hi - lo)) * (H - 10) - 5];
    });
    return h("svg", { viewBox: "0 0 " + W + " " + H, style: { width: "100%", height: "auto" }, role: "img", "aria-label": "Weight, last 90 days" },
      h("polyline", { points: xy.map(function (p) { return p.join(","); }).join(" "), fill: "none", stroke: "rgba(99,102,241,.9)", strokeWidth: 2 }),
      xy.map(function (p, i) { return h("circle", { key: i, cx: p[0], cy: p[1], r: 3, fill: "rgba(99,102,241,.9)" }, h("title", null, pts[i].date + ": " + actLb(pts[i].weight_kg) + (pts[i].source === "manual" ? " (manual)" : ""))); }));
  }
  function ActImportReport(props) {
    const r = props.report;
    if (!r) return null;
    if (r.skipped) return h(Notice, { text: "Already imported " + (r.previous && r.previous.imported_at ? new Date(r.previous.imported_at).toLocaleString() : "") + ": this exact file was imported before, so nothing changed. Tick “import again” to re-apply it (still no duplicates)." });
    const files = r.files || {};
    const unknown = Object.keys(r.unknown_exercise_types || {});
    const rejected = Object.keys(r.rejected_rows || {});
    return h("div", { className: "text-xs space-y-1", "data-testid": "act-import-report" },
      h("div", { className: "font-medium text-sm" }, "Imported " + (r.file || "") + (r.forced ? " (again)" : "")),
      h("div", null, (r.workouts_added || 0) + " new workouts, " + (r.days_added || 0) + " new days" +
        " (file had " + (r.workouts_in_file || 0) + " workouts over " + (r.days_in_file || 0) + " days" +
        (r.first_day ? ", " + shortDate(r.first_day) + " – " + shortDate(r.last_day) : "") + "; existing rows updated, none duplicated)"),
      h("div", { className: "text-muted-foreground" }, "Rows read: " + Object.keys(files).map(function (k) { return k.replace("_", " ") + " " + files[k]; }).join(", ")),
      rejected.length ? h("div", { className: "text-muted-foreground" }, "Skipped unusable rows: " + rejected.map(function (k) { return k + " " + r.rejected_rows[k]; }).join(", ")) : null,
      unknown.length ? h("div", null, "Unrecognised exercise type codes (saved as “other”): " + unknown.map(function (k) { return k + " ×" + r.unknown_exercise_types[k]; }).join(", ")) : null,
      (r.unrecognised || []).length ? h("details", null,
        h("summary", { style: { cursor: "pointer" } }, r.unrecognised.length + " file" + (r.unrecognised.length === 1 ? "" : "s") + " not used (not tracked yet)"),
        h("div", { className: "text-muted-foreground", style: { maxHeight: "8rem", overflowY: "auto" } },
          r.unrecognised.map(function (u) { return u.type; }).join(", "))) : null);
  }
  function actLbIn(x) { return x == null ? "" : String(Math.round(x * 10) / 10); }
  // Manual steps / weight for one day (stored as the day's "manual" row; wins over Samsung imports).
  function ActDaily(props) {
    const [day, setDay] = React.useState(actTodayISO());
    const [rec, setRec] = React.useState(null);
    const [steps, setSteps] = React.useState("");
    const [lb, setLb] = React.useState("");
    const [busy, setBusy] = React.useState(false);
    function fill(r) { const mn = r.manual || {}; setRec(r); setSteps(mn.steps == null ? "" : String(mn.steps)); setLb(actLbIn(mn.weight_lb)); }
    React.useEffect(function () {
      let live = true; setRec(null);
      api("/activity/daily?date=" + encodeURIComponent(day)).then(function (r) { if (live) fill(r); }).catch(function (e) { props.onError(e.message); });
      return function () { live = false; };
    }, [day, props.version]);
    function save(e) {
      if (e) e.preventDefault();
      if (!rec) return;
      const mn = rec.manual || {}, body = { date: day }, say = [];
      const sv = steps.trim(), wv = lb.trim();
      if (sv !== (mn.steps == null ? "" : String(mn.steps))) {
        if (sv === "") { body.steps = null; say.push("clear the manual steps"); }
        else { const n = Number(sv); if (!Number.isInteger(n) || n < 0 || n > 100000) { props.onError("Steps must be a whole number from 0 to 100,000"); return; }
          body.steps = n; say.push(n.toLocaleString() + " steps"); }
      }
      if (wv !== actLbIn(mn.weight_lb)) {
        if (wv === "") { body.weight_lb = null; say.push("clear the manual weight"); }
        else { const w = Number(wv); if (!isFinite(w) || w < 50 || w > 700) { props.onError("Weight must be between 50 and 700 lb"); return; }
          body.weight_lb = w; say.push(w + " lb"); }
      }
      if (!say.length) { props.onMessage("Nothing changed."); return; }
      if (!window.confirm("Save for " + shortDate(day) + ": " + say.join(", ") + "?")) return;
      setBusy(true);
      api("/activity/daily", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
        .then(function (r) { fill(r); props.onMessage("Saved " + shortDate(day) + ": " + say.join(", ") + "."); props.onSaved(); })
        .catch(function (e2) { props.onError(e2.message); }).then(function () { setBusy(false); });
    }
    const mn = (rec && rec.manual) || {}, im = (rec && rec.imported) || {};
    const hasManual = mn.steps != null || mn.weight_lb != null;
    const imp = [im.steps != null ? im.steps.toLocaleString() + " steps" : null, im.weight_lb != null ? im.weight_lb.toFixed(1) + " lb" : null].filter(Boolean);
    return h("form", { className: "metis-pane", style: { minHeight: 0 }, onSubmit: save, "data-testid": "act-daily" },
      h("div", { className: "text-sm font-medium" }, "Steps & weight (manual entry)"),
      h("div", { className: "flex items-center gap-2 flex-wrap" },
        h("input", { className: btnCls, type: "date", value: day, max: actTodayISO(), "aria-label": "Date for steps and weight",
          onChange: function (e) { const v = e.target.value || actTodayISO(); if (v <= actTodayISO()) setDay(v); } }),
        h("input", { className: inputCls, style: { width: "8rem" }, type: "number", min: 0, max: 100000, step: 1, placeholder: "steps", value: steps,
          "aria-label": "Steps (manual)", onChange: function (e) { setSteps(e.target.value); } }),
        h("input", { className: inputCls, style: { width: "8rem" }, type: "number", min: 50, max: 700, step: 0.1, placeholder: "weight (lb)", value: lb,
          "aria-label": "Weight in lb (manual)", onChange: function (e) { setLb(e.target.value); } }),
        h("button", { className: primaryCls, type: "submit", disabled: !rec || busy }, "Save")),
      h("p", { className: "text-xs text-muted-foreground" },
        !rec ? "Loading…" : (hasManual ? "Manual entry saved for this day. " : "") +
          (imp.length ? "Imported from Samsung Health: " + imp.join(" · ") + (hasManual ? " (manual wins)." : ".") : "Nothing imported for this day.") +
          " A manual value overrides the import for that day; clear a field and save to go back to the imported value."));
  }
  function Activity() {
    const [data, setData] = React.useState(null);
    const [dailyVersion, setDailyVersion] = React.useState(0);
    const [err, setErr] = React.useState("");
    const [msg, setMsg] = React.useState("");
    const [line, setLine] = React.useState("");
    const [day, setDay] = React.useState(actTodayISO());
    const [editing, setEditing] = React.useState(null);
    const [goal, setGoal] = React.useState("");
    const [upload, setUpload] = React.useState(null);
    const [report, setReport] = React.useState(null);
    const [force, setForce] = React.useState(false);
    const [drag, setDrag] = React.useState(false);
    const fileRef = React.useRef(null);
    function load() {
      setErr("");
      return api("/activity/summary").then(function (d) { setData(d); setGoal(String(d.steps_goal)); setDailyVersion(function (v) { return v + 1; }); })
        .catch(function (e) { setErr(e.message); });
    }
    React.useEffect(function () { load(); }, []);
    function log(e) {
      e.preventDefault();
      if (!line.trim()) return;
      setErr(""); setMsg("");
      post("/activity/log", { text: line, activity_date: day }).then(function (r) {
        setLine(""); setMsg("Logged " + r.label + (actAmount(r) ? ": " + actAmount(r) : "") + (r.activity_date !== actTodayISO() ? " on " + shortDate(r.activity_date) : ""));
        load();
      }).catch(function (e2) { setErr(e2.message); });
    }
    function saveEdit() {
      const v = editing;
      setErr("");
      api("/activity/" + v.id, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        activity_type: v.activity_type, activity_date: v.activity_date, reps: v.reps === "" ? null : v.reps,
        sets: v.sets === "" ? null : v.sets, duration_s: v.minutes === "" ? null : Math.round(parseFloat(v.minutes) * 60), notes: v.notes || null }) })
        .then(function () { setEditing(null); setMsg("Saved."); load(); }).catch(function (e) { setErr(e.message); });
    }
    function remove(a) {
      if (!window.confirm("Delete " + a.label + " (" + (actAmount(a) || "no amount") + ") on " + shortDate(a.activity_date) + "?")) return;
      setErr("");
      api("/activity/" + a.id, { method: "DELETE" }).then(function () { setMsg("Deleted."); load(); }).catch(function (e) { setErr(e.message); });
    }
    function saveGoal() {
      const n = parseInt(goal, 10);
      if (!n || n < 500 || n > 100000) { setErr("Steps goal must be between 500 and 100,000"); return; }
      if (n === data.steps_goal) return;
      if (!window.confirm("Change the daily steps goal from " + data.steps_goal.toLocaleString() + " to " + n.toLocaleString() + "? Streaks are recalculated with the new goal.")) return;
      api("/activity/goal", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ steps_goal: n }) })
        .then(function () { setMsg("Steps goal is now " + n.toLocaleString() + "."); load(); }).catch(function (e) { setErr(e.message); });
    }
    function sendZip(files) {
      const f = files && files[0];
      if (!f) return;
      if (!/\.zip$/i.test(f.name)) { setErr("Choose the Samsung Health export .zip"); return; }
      setErr(""); setReport(null); setUpload({ name: f.name, pct: 0 });
      uploadFile("/activity/upload", f, { force: force ? "1" : null }, function (p) { setUpload({ name: f.name, pct: p }); }, ACT_MAX_UPLOAD)
        .then(function (r) { setUpload(null); setReport(r); setForce(false); load(); })
        .catch(function (e) { setUpload(null); setErr(e.message); })
        .then(function () { if (fileRef.current) fileRef.current.value = ""; });
    }
    if (!data) return h("div", { className: "space-y-3" }, h("h2", { className: "text-lg font-semibold" }, "Activity"),
      err ? h(Notice, { text: err, error: true }) : h("p", { className: "text-sm text-muted-foreground" }, "Loading…"));
    const t = data.today || {}, m = t.metrics || {}, wk = data.week || {}, st = data.streak || {};
    const weights = data.weight_90d || [];
    const lastW = weights.length ? weights[weights.length - 1] : null;
    const firstW = weights.length > 1 ? weights[0] : null;
    const li = data.last_import;
    return h("div", { className: "space-y-4", "data-testid": "activity-tab" },
      h("div", { className: "flex items-center gap-2 flex-wrap" },
        h("h2", { className: "text-lg font-semibold mr-2" }, "Activity"),
        h("span", { className: "text-xs text-muted-foreground" }, new Date(data.date + "T12:00:00").toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" })),
        h("button", { className: btnCls, type: "button", onClick: load }, "Refresh")),
      h("div", { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(10rem,1fr))", gap: ".75rem" } },
        h(ActCard, { title: "Today", value: (t.activities || []).length + " workout" + ((t.activities || []).length === 1 ? "" : "s"),
          sub: (m.steps != null ? m.steps.toLocaleString() + " / " + data.steps_goal.toLocaleString() + " steps" + (m.steps_source === "manual" ? " (manual)" : "") : "no steps yet") + " · sleep " + actSleep(m.sleep_minutes) }),
        h(ActCard, { title: "This week (" + shortDate(wk.start) + " – " + shortDate(wk.end) + ")", value: (wk.active_days || 0) + " / 7 active days",
          sub: (wk.workouts || 0) + " workouts" + (wk.steps_avg != null ? " · avg " + wk.steps_avg.toLocaleString() + " steps" : "") }),
        h(ActCard, { title: "Streak", value: (st.current || 0) + " day" + (st.current === 1 ? "" : "s"),
          sub: "best " + (st.best_365d || 0) + " · " + (t.qualifies ? "today counts ✓" : "today not yet") }),
        h(ActCard, { title: "Weight", value: lastW ? actLb(lastW.weight_kg) : "—",
          sub: lastW ? shortDate(lastW.date) + (lastW.source === "manual" ? " · manual" : "") + (firstW ? " · " + ((lastW.weight_kg - firstW.weight_kg) * 2.20462 >= 0 ? "+" : "") + ((lastW.weight_kg - firstW.weight_kg) * 2.20462).toFixed(1) + " lb in 90 days" : "") : "enter it below or import" })),
      h("form", { className: "flex items-center gap-2 flex-wrap", onSubmit: log },
        h("input", { className: inputCls, style: { flex: "1 1 16rem", width: "auto" }, value: line, placeholder: "Log a workout: 11 push-ups · 3x12 squats · ran 5k in 28 min · 45 min walk",
          "aria-label": "Log a workout", onChange: function (e) { setLine(e.target.value); } }),
        h("input", { className: btnCls, type: "date", value: day, max: actTodayISO(), "aria-label": "Workout date", onChange: function (e) { setDay(e.target.value || actTodayISO()); } }),
        h("button", { className: primaryCls, type: "submit", disabled: !line.trim() }, "Log")),
      h(ActDaily, { version: dailyVersion, onSaved: function () { load(); }, onError: function (t2) { setMsg(""); setErr(t2); }, onMessage: function (t2) { setErr(""); setMsg(t2); } }),
      err ? h(Notice, { text: err, error: true }) : null,
      msg ? h(Notice, { text: msg }) : null,
      h("div", { className: "metis-pane", style: { minHeight: 0 } },
        h("div", { className: "flex items-center justify-between" }, h("div", { className: "text-sm font-medium" }, "Steps, last 30 days"),
          h("div", { className: "text-xs text-muted-foreground" }, "green = streak day (" + st.rule + ") · dot = workout")),
        h(ActStepsChart, { points: data.steps_30d, goal: data.steps_goal })),
      h("div", { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(18rem,1fr))", gap: ".75rem" } },
        h("div", { className: "metis-task-table" },
          h("div", { className: "metis-group-header" }, h("span", null, "Last 30 days by activity"), h("span", null, "sessions · total")),
          (data.totals_30d || []).length ? data.totals_30d.map(function (r) {
            return h("div", { key: r.activity_type, className: "metis-task-row", style: { cursor: "default" } },
              h("div", { className: "text-sm font-medium", style: { flex: 1 } }, r.label),
              h("div", { className: "text-sm text-muted-foreground" }, r.sessions + " · " + [r.reps ? r.reps.toLocaleString() + " reps" : null, r.duration_s ? actDur(r.duration_s) : null, r.distance_m ? actMiles(r.distance_m) : null].filter(Boolean).join(" · ")));
          }) : h("div", { className: "metis-task-row text-sm text-muted-foreground", style: { cursor: "default" } }, "Nothing logged in the last 30 days.")),
        h("div", { className: "metis-pane", style: { minHeight: 0 } }, h("div", { className: "text-sm font-medium" }, "Weight, last 90 days"), h(ActWeightChart, { points: weights }))),
      h("div", { className: "metis-task-table" },
        h("div", { className: "metis-group-header" }, "Recent workouts"),
        (data.recent || []).length ? data.recent.map(function (a) {
          if (editing && editing.id === a.id) {
            const set = function (k) { return function (e) { const o = Object.assign({}, editing); o[k] = e.target.value; setEditing(o); }; };
            return h("div", { key: a.id, className: "metis-task-row", style: { cursor: "default", flexWrap: "wrap", gap: ".4rem" } },
              h("input", { className: inputCls, style: { width: "9rem" }, type: "date", value: editing.activity_date, onChange: set("activity_date"), "aria-label": "Date" }),
              h("input", { className: inputCls, style: { width: "9rem" }, value: editing.activity_type, onChange: set("activity_type"), "aria-label": "Activity" }),
              h("input", { className: inputCls, style: { width: "5rem" }, type: "number", min: 0, placeholder: "sets", value: editing.sets, onChange: set("sets"), "aria-label": "Sets" }),
              h("input", { className: inputCls, style: { width: "5rem" }, type: "number", min: 0, placeholder: "reps", value: editing.reps, onChange: set("reps"), "aria-label": "Reps" }),
              h("input", { className: inputCls, style: { width: "6rem" }, type: "number", min: 0, step: "any", placeholder: "minutes", value: editing.minutes, onChange: set("minutes"), "aria-label": "Minutes" }),
              h("input", { className: inputCls, style: { flex: 1, minWidth: "8rem" }, placeholder: "notes", value: editing.notes, onChange: set("notes"), "aria-label": "Notes" }),
              h("button", { className: primaryCls, type: "button", onClick: saveEdit }, "Save"),
              h("button", { className: btnCls, type: "button", onClick: function () { setEditing(null); } }, "Cancel"));
          }
          return h("div", { key: a.id, className: "metis-task-row", style: { cursor: "default" } },
            h("div", { className: "text-sm text-muted-foreground", style: { minWidth: "4.5rem" } }, shortDate(a.activity_date)),
            h("div", { className: "text-sm font-medium", style: { minWidth: "8rem" } }, a.label),
            h("div", { className: "text-sm", style: { flex: 1 } }, actAmount(a), a.notes ? h("span", { className: "text-xs text-muted-foreground" }, " — " + a.notes) : null),
            a.source !== "manual" ? h("span", { className: "metis-badge" }, a.source === "samsung_health" ? "Samsung" : a.source) : null,
            h("button", { className: "rounded-md border px-2 py-0.5 text-xs", type: "button", onClick: function () {
              setEditing({ id: a.id, activity_type: a.activity_type, activity_date: a.activity_date, reps: a.reps == null ? "" : String(a.reps),
                sets: a.sets == null ? "" : String(a.sets), minutes: a.duration_s ? String(Math.round(a.duration_s / 6) / 10) : "", notes: a.notes || "" });
            } }, "Edit"),
            h("button", { className: "rounded-md border px-2 py-0.5 text-xs", type: "button", onClick: function () { remove(a); } }, "Delete"));
        }) : h("div", { className: "metis-task-row text-sm text-muted-foreground", style: { cursor: "default" } }, "No workouts yet. Log one above or upload a Samsung Health export.")),
      h("div", { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(18rem,1fr))", gap: ".75rem" } },
        h("div", Object.assign({ className: "metis-pane", style: Object.assign({ minHeight: 0 }, drag ? dropOn : {}) }, dropProps(setDrag, sendZip)),
          h("div", { className: "text-sm font-medium" }, "Samsung Health import"),
          h("p", { className: "text-xs text-muted-foreground" }, "In Samsung Health: Settings → Download personal data. Upload or drop the .zip here; it is kept in the import folder and imported straight away. Re-uploading the same or an overlapping export never duplicates anything."),
          h("div", { className: "flex items-center gap-2 flex-wrap" },
            h("input", { ref: fileRef, type: "file", accept: ".zip,application/zip", "aria-label": "Samsung Health export zip", className: "text-sm",
              disabled: !!upload, onChange: function (e) { sendZip(e.target.files); } }),
            h("label", { className: "text-xs flex items-center gap-1" }, h("input", { type: "checkbox", checked: force, onChange: function (e) { setForce(e.target.checked); } }), "import again if already imported")),
          upload ? h(Notice, { text: "Uploading " + upload.name + "… " + Math.round(upload.pct * 100) + "%" + (upload.pct >= 1 ? " (importing)" : "") }) : null,
          h(ActImportReport, { report: report }),
          li && !report ? h("p", { className: "text-xs text-muted-foreground" }, "Last import: " + li.file_name + ", " + new Date(li.imported_at).toLocaleString()) : null),
        h("div", { className: "metis-pane", style: { minHeight: 0 } },
          h("div", { className: "text-sm font-medium" }, "Daily steps goal"),
          h("p", { className: "text-xs text-muted-foreground" }, "A day counts toward the streak if it has any workout, or at least this many steps."),
          h("div", { className: "flex items-center gap-2" },
            h("input", { className: inputCls, style: { width: "8rem" }, type: "number", min: 500, max: 100000, step: 500, value: goal, "aria-label": "Daily steps goal",
              onChange: function (e) { setGoal(e.target.value); } }),
            h("button", { className: btnCls, type: "button", disabled: String(data.steps_goal) === goal, onClick: saveGoal }, "Save goal")))));
  }


  // ---------------------------------------------------------------- Daily (Wave 2)
  // The Daily View inside Metis: the morning priorities snapshot (done-state live), James's
  // notes, today's meetings each with their own notes (MEETING documents), promote-to-task,
  // and the digest / On This Day / quiz. Days before the cutover show read-only.
  function localDay(offsetDays, from) {
    const d = from ? new Date(from + "T12:00:00") : new Date();
    d.setDate(d.getDate() + (offsetDays || 0));
    const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 10);
  }

  function DailyMeeting(props) {
    const m = props.meeting;
    const [open, setOpen] = React.useState(false);
    const [draft, setDraft] = React.useState(m.notes || "");
    const [busy, setBusy] = React.useState(false);
    const [attended, setAttended] = React.useState(m.attended === true);
    React.useEffect(function () { setDraft(m.notes || ""); setAttended(m.attended === true); }, [m.notes, m.attended]);
    function save() {
      setBusy(true);
      api("/daily/meeting", { method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ date: props.date, title: m.title, notes: draft, manual: m.manual,
          time: m.manual ? m.time : null, who: m.who || null, is_work: m.is_work }) })
        .then(function () { setBusy(false); setOpen(false); props.onSaved("Meeting notes saved."); })
        .catch(function (x) { setBusy(false); props.onError(x.message); });
    }
    function toggleAttended(e) {
      const value = e.target.checked;
      setAttended(value);
      api("/daily/attended", { method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ date: props.date, title: m.title, attended: value, manual: m.manual, is_work: m.is_work }) })
        .catch(function (x) { setAttended(!value); props.onError(x.message); });
    }
    const hasNotes = !!(m.notes && m.notes.trim());
    return h("div", { className: "rounded-md border p-2 space-y-1" },
      h("div", { className: "flex items-center gap-2 flex-wrap" },
        props.editable ? h("label", { className: "flex items-center gap-1 text-xs", title: "Did you attend this meeting?" },
          h("input", { type: "checkbox", checked: attended, onChange: toggleAttended }), "Attended") : null,
        h("span", { className: "text-xs text-muted-foreground", style: { display: "inline-block", minWidth: "3.2rem" } }, m.time || ""),
        h("span", { className: "text-sm font-medium", style: { flex: 1 } }, m.title,
          m.is_work ? h("span", { className: "metis-badge", style: { marginLeft: ".4rem" } }, "work") : null,
          m.manual ? h("span", { className: "metis-badge", style: { marginLeft: ".4rem" } }, "manual" + (m.who ? " · " + m.who : "")) : null),
        props.editable && !open ? h("button", { className: btnCls, type: "button", style: { padding: ".1rem .6rem" },
          onClick: function () { setOpen(true); } }, hasNotes ? "📝 Edit notes" : "📝 Add notes") : null),
      hasNotes && !open ? h(BriefMarkdown, { text: m.notes.replace(/^(\s*)- \[ \] /gm, "$1- ☐ ").replace(/^(\s*)- \[[xX]\] /gm, "$1- ☑ ") }) : null,
      open ? h("div", { className: "space-y-1" },
        h("textarea", { className: inputCls, rows: 6, value: draft, autoFocus: true,
          placeholder: "Notes from this meeting. Decisions, numbers, follow-ups. A line starting with - [ ] becomes a to-do you can promote, and carries to tomorrow if left open.",
          onChange: function (e) { setDraft(e.target.value); } }),
        h("div", { className: "flex gap-2" },
          h("button", { className: primaryCls, type: "button", disabled: busy, onClick: save }, busy ? "Saving…" : "Save notes"),
          h("button", { className: btnCls, type: "button", onClick: function () { setOpen(false); setDraft(m.notes || ""); } }, "Cancel"))) : null);
  }

  function Daily() {
    const [day, setDay] = React.useState(localDay(0));
    const [data, setData] = React.useState(null);
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    const [dirty, setDirty] = React.useState(false);
    const [Editor, setEditor] = React.useState(null);
    const [editorError, setEditorError] = React.useState("");
    const [manual, setManual] = React.useState({ title: "", time: "", who: "" });
    const [busy, setBusy] = React.useState(false);
    const notesRef = React.useRef("");
    function say(m, isErr) { setMsg(m); setErr(!!isErr); }

    React.useEffect(function () {
      let alive = true;
      loadEditor().then(function (E) {
        if (!alive) return;
        try { setEditor(function () { return E.createEditor(React); }); }
        catch (x) { setEditorError(x.message); }
      }).catch(function (x) { if (alive) setEditorError(x.message); });
      return function () { alive = false; };
    }, []);

    function load(target, keepMsg) {
      setData(null); setDirty(false); if (!keepMsg) say("");
      api("/daily?date=" + encodeURIComponent(target)).then(function (d) {
        setData(d); notesRef.current = d.notes || "";
      }).catch(function (x) { say(x.message, true); });
    }
    React.useEffect(function () { load(day); }, [day]);

    function saved(text) { say(text); load(day, true); }
    function saveNotes() {
      setBusy(true);
      api("/daily/notes", { method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ date: day, notes: notesRef.current }) })
        .then(function () { setBusy(false); saved("Notes saved."); })
        .catch(function (x) { setBusy(false); say(x.message, true); });
    }
    function saveSelection() {
      var text = "";
      var active = document.activeElement;
      if (active && active.tagName === "TEXTAREA" && active.selectionStart != null && active.selectionEnd != null) {
        text = active.value.slice(active.selectionStart, active.selectionEnd);
      }
      if (!text.trim() && window.getSelection) text = String(window.getSelection());
      text = text.trim();
      if (!text) return say("Select the words to save as a seed.", true);
      post("/writing/seeds", { body: text, idempotency_key: newSeedKey(), source: "DAILY", date: day })
        .then(function (d) { say(d.duplicate ? "Already saved as a seed." : "Saved selection as a seed."); })
        .catch(function (x) { say(x.message, true); });
    }
    function complete(item) {
      post("/tasks/" + item.id + "/complete", {}).then(function () { saved('Done: "' + item.title + '".'); })
        .catch(function (x) { say(x.message, true); });
    }
    function promote(item) {
      if (dirty) return say("Save your notes first.", true);
      post("/daily/promote", { date: day, source: item.source, text: item.text, meeting: item.meeting || null })
        .then(function (d) { saved('Promoted "' + d.title + '" to a task.'); })
        .catch(function (x) { say(x.message, true); });
    }
    function refresh() {
      post("/daily/refresh", { date: day }).then(function (d) { saved("Priorities re-snapshotted (" + d.count + ")."); })
        .catch(function (x) { say(x.message, true); });
    }
    function addManual(e) {
      e.preventDefault();
      if (!manual.title.trim()) return;
      api("/daily/meeting", { method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ date: day, title: manual.title, notes: "", manual: true, time: manual.time || null,
          who: manual.who || null, is_work: true }) })
        .then(function () { setManual({ title: "", time: "", who: "" }); saved("Meeting added."); })
        .catch(function (x) { say(x.message, true); });
    }

    const nav = h("div", { className: "flex gap-2 items-center flex-wrap" },
      h("button", { className: btnCls, type: "button", onClick: function () { setDay(localDay(-1, day)); } }, "◀"),
      h("input", { className: inputCls, type: "date", value: day, style: { maxWidth: "11rem" },
        onChange: function (e) { if (e.target.value) setDay(e.target.value); } }),
      h("button", { className: btnCls, type: "button", onClick: function () { setDay(localDay(1, day)); } }, "▶"),
      day !== localDay(0) ? h("button", { className: btnCls, type: "button", onClick: function () { setDay(localDay(0)); } }, "Today") : null,
      h(Notice, { text: msg, error: err }));

    if (!data) return h("div", { className: "space-y-3" }, nav, h("p", { className: "text-sm text-muted-foreground" }, "Loading…"));
    if (data.legacy_markdown) {
      return h("div", { className: "space-y-3" }, nav,
        h("p", { className: "text-xs text-muted-foreground" }, "Before the new Daily View: shown read-only, as it was saved."),
        h("div", { className: "metis-pane border" }, h(BriefMarkdown, { text: data.legacy_markdown })));
    }
    if (!data.editable) {
      return h("div", { className: "space-y-3" }, nav,
        h("p", { className: "text-sm text-muted-foreground" }, "No Daily View for this day."));
    }
    const pr = data.priorities || [];
    const open = pr.filter(function (p) { return !p.done; });
    return h("div", { className: "space-y-4" }, nav,
      data.one_thing ? h("div", { className: "rounded-md border p-3" },
        h("div", { className: "text-xs text-muted-foreground" }, "☀️ One thing"),
        h("div", { className: "text-sm" }, data.one_thing)) : null,
      h("div", { className: "metis-split" },
        h("div", { className: "space-y-2" },
          h("div", { className: "flex items-center gap-2" },
            h("div", { className: "text-sm font-medium" }, "🎯 Priorities " + (pr.length ? "(" + open.length + " open)" : "")),
            data.v2 ? h("button", { className: btnCls, type: "button", style: { padding: ".1rem .5rem" }, onClick: refresh,
              title: "Take a fresh snapshot (priorities are a morning snapshot)" }, "↻") : null),
          pr.length ? h("div", { className: "metis-scroll" }, pr.map(function (p) {
            return h("div", { key: p.id, className: "flex items-start gap-2 text-sm", style: { opacity: p.done ? 0.5 : 1 } },
              h("button", { className: btnCls, type: "button", disabled: p.done, style: { padding: "0 .4rem" },
                title: p.done ? "Done" : "Mark done", onClick: function () { complete(p); } }, p.done ? "✓" : "○"),
              h("div", { style: { textDecoration: p.done ? "line-through" : "none" } }, p.title,
                p.when ? h("span", { className: "text-xs", style: { marginLeft: ".4rem", color: p.overdue ? "#dc2626" : "inherit", opacity: p.overdue ? 1 : 0.65 } }, p.when) : null));
          })) : h("p", { className: "text-sm text-muted-foreground" }, data.v2 ? "No open tasks." : "Priorities are snapshotted at the morning rollover.")),
        h("div", { className: "space-y-2" },
          h("div", { className: "text-sm font-medium" }, "📝 Your notes for today"),
          h("div", { className: "text-xs text-muted-foreground" }, "Click in the box and type. Lines starting with - [ ] (or the To-do button) carry to tomorrow until checked. Save when done."),
          editorError || !Editor
            ? h("textarea", { className: inputCls, rows: 10, defaultValue: data.notes || "",
                placeholder: "Anything left as - [ ] carries to tomorrow.",
                onChange: function (e) { notesRef.current = e.target.value; setDirty(true); } })
            : h("div", { className: "metis-doc border", style: { minHeight: "12rem", padding: "1rem" } },
                h(Editor, { key: day, getValue: function () { return data.notes || ""; },
                  onChange: function (md) { notesRef.current = md; setDirty(true); }, uploadImage: uploadImageForNote })),
          h("div", { className: "flex gap-2 flex-wrap" },
            h("button", { className: primaryCls, type: "button", disabled: busy || !dirty, onClick: saveNotes },
              busy ? "Saving…" : "Save notes" + (dirty ? " •" : "")),
            h("button", { className: btnCls, type: "button", onClick: saveSelection }, "Save selection as seed")))),
      (data.promotables || []).length ? h("div", { className: "space-y-1" },
        h("div", { className: "text-sm font-medium" }, "Open items you could promote to tasks"),
        data.promotables.map(function (it, i) {
          return h("div", { key: i, className: "flex items-center gap-2 text-sm" },
            h("button", { className: btnCls, type: "button", style: { padding: ".1rem .5rem" }, onClick: function () { promote(it); } }, "→ task"),
            h("span", null, (it.meeting ? "[" + it.meeting + "] " : "") + it.text));
        })) : null,
      h("div", { className: "space-y-2" },
        h("div", { className: "text-sm font-medium" }, "📅 Meetings"),
        (data.meetings || []).length ? (data.meetings || []).map(function (m) {
          return h(DailyMeeting, { key: m.key, meeting: m, date: day, editable: data.editable,
            onSaved: saved, onError: function (t) { say(t, true); } });
        }) : h("p", { className: "text-sm text-muted-foreground" }, "No meetings on the calendar."),
        data.editable ? h("form", { className: "flex gap-2 flex-wrap", onSubmit: addManual },
          h("input", { className: inputCls, style: { maxWidth: "16rem" }, placeholder: "Add a meeting not on the calendar", value: manual.title,
            onChange: function (e) { setManual(Object.assign({}, manual, { title: e.target.value })); } }),
          h("input", { className: inputCls, style: { maxWidth: "6rem" }, placeholder: "time", value: manual.time,
            onChange: function (e) { setManual(Object.assign({}, manual, { time: e.target.value })); } }),
          h("input", { className: inputCls, style: { maxWidth: "10rem" }, placeholder: "who", value: manual.who,
            onChange: function (e) { setManual(Object.assign({}, manual, { who: e.target.value })); } }),
          h("button", { className: btnCls, type: "submit" }, "Add")) : null),
      data.digest ? h("details", { className: "rounded-md border p-2" },
        h("summary", { className: "text-sm font-medium", style: { cursor: "pointer" } }, "🤖 AI digest highlights"),
        h(BriefMarkdown, { text: data.digest })) : null,
      (data.on_this_day || []).length ? h("div", { className: "space-y-1" },
        h("div", { className: "text-sm font-medium" }, "🕰️ On This Day"),
        data.on_this_day.map(function (m, i) {
          return h("div", { key: i, className: "text-sm" }, (m.starred ? "⭐ " : "") + (m.ago || "") + " — " + m.title);
        })) : null,
      data.quiz && data.quiz.question ? h("details", { className: "rounded-md border p-2" },
        h("summary", { className: "text-sm", style: { cursor: "pointer" } }, "🧪 " + data.quiz.question),
        h(BriefMarkdown, { text: data.quiz.answer })) : null);
  }

  // ----------------------------------------------------------- Engagements
  // Career clients. An engagement is an existing project linked to the client.
  const ENV_TYPES = ["prod", "dev", "uat", "sit", "test", "console", "sharepoint", "other"];

  function Engagements() {
    const [clients, setClients] = React.useState([]);
    const [selected, setSelected] = React.useState("");
    const [profile, setProfile] = React.useState(null);
    const [projects, setProjects] = React.useState([]);
    const [people, setPeople] = React.useState([]);
    const [notes, setNotes] = React.useState([]);
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    const [draft, setDraft] = React.useState({ name: "", short_name: "", status: "active", notes: "" });
    const [edit, setEdit] = React.useState({ name: "", short_name: "", status: "active", notes: "" });
    const [wbsForm, setWbsForm] = React.useState({ id: "", code: "", description: "", project_id: "", effective_from: "", effective_to: "", active: true, notes: "" });
    const [envForm, setEnvForm] = React.useState({ id: "", name: "", env_type: "dev", url: "", identifier: "", project_id: "", notes: "" });
    const [personForm, setPersonForm] = React.useState({ person_id: "", role: "" });
    const [noteId, setNoteId] = React.useState("");
    const [projectId, setProjectId] = React.useState("");
    function say(text, isErr) { setMsg(text); setErr(!!isErr); }
    function send(method, path, body) {
      const opts = { method: method, headers: { "Content-Type": "application/json" } };
      if (body !== undefined) opts.body = JSON.stringify(body);
      return api(path, opts);
    }
    function refresh(id) {
      api("/engagements").then(function (d) { setClients(d.clients || []); }).catch(function (x) { say(x.message, true); });
      if (!id) { setProfile(null); return; }
      api("/engagements/" + id).then(function (p) {
        setProfile(p);
        const c = p.client || {};
        setEdit({ name: c.name || "", short_name: c.short_name || "", status: c.status || "active", notes: c.notes || "" });
      }).catch(function (x) { say(x.message, true); });
    }
    React.useEffect(function () {
      refresh("");
      api("/projects").then(function (d) { setProjects(d.projects || []); }).catch(function () {});
      api("/people").then(function (d) { setPeople(d.people || []); }).catch(function () {});
      api("/notes").then(function (d) { setNotes(d.notes || []); }).catch(function () {});
    }, []);
    React.useEffect(function () { if (selected) refresh(selected); }, [selected]);
    function addClient(e) {
      e.preventDefault();
      post("/engagements", draft).then(function (row) {
        setDraft({ name: "", short_name: "", status: "active", notes: "" });
        say("Client saved.");
        setSelected(row.id);
        refresh(row.id);
      }).catch(function (x) { say(x.message, true); });
    }
    function saveClient(e) {
      e.preventDefault();
      send("PATCH", "/engagements/" + selected, edit)
        .then(function () { say("Client updated."); refresh(selected); })
        .catch(function (x) { say(x.message, true); });
    }
    function removeClient() {
      send("DELETE", "/engagements/" + selected)
        .then(function () { say("Client deleted."); setSelected(""); setProfile(null); refresh(""); })
        .catch(function (x) { say(x.message, true); });
    }
    function linkProject(e) {
      e.preventDefault();
      post("/engagements/" + selected + "/projects", { project_id: projectId })
        .then(function () { setProjectId(""); say("Engagement linked."); refresh(selected); })
        .catch(function (x) { say(x.message, true); });
    }
    function unlinkProject(id) {
      send("DELETE", "/engagements/" + selected + "/projects/" + id)
        .then(function () { say("Engagement unlinked."); refresh(selected); })
        .catch(function (x) { say(x.message, true); });
    }
    function saveWbs(e) {
      e.preventDefault();
      const body = {
        code: wbsForm.code, description: wbsForm.description, project_id: wbsForm.project_id || null,
        effective_from: wbsForm.effective_from || null, effective_to: wbsForm.effective_to || null,
        active: !!wbsForm.active, notes: wbsForm.notes,
      };
      const path = "/engagements/" + selected + "/wbs" + (wbsForm.id ? "/" + wbsForm.id : "");
      send(wbsForm.id ? "PATCH" : "POST", path, body)
        .then(function () {
          setWbsForm({ id: "", code: "", description: "", project_id: "", effective_from: "", effective_to: "", active: true, notes: "" });
          say("WBS saved."); refresh(selected);
        }).catch(function (x) { say(x.message, true); });
    }
    function saveEnv(e) {
      e.preventDefault();
      const body = {
        name: envForm.name, env_type: envForm.env_type, url: envForm.url, identifier: envForm.identifier,
        project_id: envForm.project_id || null, notes: envForm.notes,
      };
      const path = "/engagements/" + selected + "/environments" + (envForm.id ? "/" + envForm.id : "");
      send(envForm.id ? "PATCH" : "POST", path, body)
        .then(function () {
          setEnvForm({ id: "", name: "", env_type: "dev", url: "", identifier: "", project_id: "", notes: "" });
          say("Environment saved."); refresh(selected);
        }).catch(function (x) { say(x.message, true); });
    }
    function linkPerson(e) {
      e.preventDefault();
      post("/engagements/" + selected + "/people", personForm)
        .then(function () { setPersonForm({ person_id: "", role: "" }); say("Contact linked."); refresh(selected); })
        .catch(function (x) { say(x.message, true); });
    }
    function linkNote(e) {
      e.preventDefault();
      post("/engagements/" + selected + "/knowledge", { document_id: noteId })
        .then(function () { setNoteId(""); say("Note linked."); refresh(selected); })
        .catch(function (x) { say(x.message, true); });
    }
    const projectOptions = projects.map(function (row) {
      return h("option", { key: row.id, value: row.id }, row.title);
    });
    const client = profile && profile.client;
    return h("div", { className: "space-y-4" },
      h("div", null,
        h("h2", { className: "text-lg font-semibold" }, "Engagements"),
        h("p", { className: "text-sm text-muted-foreground" },
          "Career clients. An engagement is a project you already have, linked here. WBS codes, environment links, contacts, and notes stay on the client.")),
      h("div", { className: "metis-split" },
        h("div", { className: "space-y-3" },
          h("div", { className: "text-sm font-medium" }, "Clients"),
          clients.length ? h("div", { className: "metis-list" }, clients.map(function (row) {
            return h("button", { key: row.id, type: "button", className: "metis-item",
              "aria-current": selected === row.id, onClick: function () { setSelected(row.id); } },
              h("div", { className: "metis-item-title" }, row.name),
              h("div", { className: "metis-item-sub" }, (row.short_name ? row.short_name + " · " : "") + row.status));
          })) : h("p", { className: "text-xs text-muted-foreground" }, "No clients yet."),
          h("form", { onSubmit: addClient, className: "space-y-2" },
            h(Field, { label: "New client" }, h("input", { className: inputCls, value: draft.name, placeholder: "Client name",
              onChange: function (e) { setDraft(Object.assign({}, draft, { name: e.target.value })); } })),
            h(Field, { label: "Short name" }, h("input", { className: inputCls, value: draft.short_name,
              onChange: function (e) { setDraft(Object.assign({}, draft, { short_name: e.target.value })); } })),
            h(Field, { label: "Status" }, h("select", { className: inputCls, value: draft.status,
              onChange: function (e) { setDraft(Object.assign({}, draft, { status: e.target.value })); } },
              h("option", { value: "active" }, "active"), h("option", { value: "past" }, "past"))),
            h(Field, { label: "Notes" }, h("input", { className: inputCls, value: draft.notes,
              onChange: function (e) { setDraft(Object.assign({}, draft, { notes: e.target.value })); } })),
            h("button", { className: primaryCls, type: "submit" }, "Add client"))),
        h("div", { className: "space-y-3" },
          !client ? h("p", { className: "text-sm text-muted-foreground" }, "Select a client.") : h("div", { className: "space-y-3" },
            h("form", { onSubmit: saveClient, className: "rounded-lg border p-4 space-y-2" },
              h("div", { className: "text-sm font-medium" }, "Client"),
              h(Field, { label: "Name" }, h("input", { className: inputCls, value: edit.name,
                onChange: function (e) { setEdit(Object.assign({}, edit, { name: e.target.value })); } })),
              h(Field, { label: "Short name" }, h("input", { className: inputCls, value: edit.short_name,
                onChange: function (e) { setEdit(Object.assign({}, edit, { short_name: e.target.value })); } })),
              h(Field, { label: "Status" }, h("select", { className: inputCls, value: edit.status,
                onChange: function (e) { setEdit(Object.assign({}, edit, { status: e.target.value })); } },
                h("option", { value: "active" }, "active"), h("option", { value: "past" }, "past"))),
              h(Field, { label: "Notes" }, h("input", { className: inputCls, value: edit.notes,
                onChange: function (e) { setEdit(Object.assign({}, edit, { notes: e.target.value })); } })),
              h("div", { className: "flex gap-2" },
                h("button", { className: primaryCls, type: "submit" }, "Save"),
                h("button", { className: btnCls, type: "button", onClick: removeClient }, "Delete"))),
            h("div", { className: "rounded-lg border p-4 space-y-2" },
              h("div", { className: "text-sm font-medium" }, "Engagements"),
              (profile.engagements || []).length ? (profile.engagements || []).map(function (row) {
                return h("div", { key: row.id, className: "flex items-center justify-between gap-2 text-sm" },
                  h("span", null, row.title, h("span", { className: "text-xs text-muted-foreground" }, " · " + row.status)),
                  h("button", { className: btnCls, type: "button", onClick: function () { unlinkProject(row.id); } }, "Unlink"));
              }) : h("p", { className: "text-xs text-muted-foreground" }, "No projects linked."),
              h("form", { onSubmit: linkProject, className: "flex gap-2" },
                h("select", { className: inputCls, value: projectId, onChange: function (e) { setProjectId(e.target.value); } },
                  h("option", { value: "" }, "Link a project"), projectOptions),
                h("button", { className: primaryCls, type: "submit" }, "Link"))),
            h("div", { className: "rounded-lg border p-4 space-y-2" },
              h("div", { className: "text-sm font-medium" }, "WBS codes"),
              (profile.wbs_codes || []).length ? h("div", { className: "metis-task-table" }, (profile.wbs_codes || []).map(function (row) {
                return h("div", { key: row.id, className: "metis-task-row", style: { cursor: "default" } },
                  h("div", { className: "text-sm", style: { flex: 1 } },
                    h("span", { className: "font-medium" }, row.code),
                    row.description ? h("span", null, " · " + row.description) : null,
                    h("div", { className: "text-xs text-muted-foreground" },
                      (row.active ? "active" : "inactive") +
                      (row.effective_from ? " · " + row.effective_from : "") +
                      (row.effective_to ? " – " + row.effective_to : "") +
                      (row.notes ? " · " + row.notes : ""))),
                  h("button", { className: btnCls, type: "button", onClick: function () {
                    setWbsForm({ id: row.id, code: row.code || "", description: row.description || "", project_id: row.project_id || "",
                      effective_from: row.effective_from || "", effective_to: row.effective_to || "", active: !!row.active, notes: row.notes || "" });
                  } }, "Edit"),
                  h("button", { className: btnCls, type: "button", onClick: function () {
                    send("DELETE", "/engagements/" + selected + "/wbs/" + row.id)
                      .then(function () { say("WBS deleted."); refresh(selected); })
                      .catch(function (x) { say(x.message, true); });
                  } }, "Delete"));
              })) : h("p", { className: "text-xs text-muted-foreground" }, "No charge codes."),
              h("form", { onSubmit: saveWbs, className: "metis-fields", style: { alignItems: "end" } },
                h(Field, { label: "Code" }, h("input", { className: inputCls, value: wbsForm.code,
                  onChange: function (e) { setWbsForm(Object.assign({}, wbsForm, { code: e.target.value })); } })),
                h(Field, { label: "Description" }, h("input", { className: inputCls, value: wbsForm.description,
                  onChange: function (e) { setWbsForm(Object.assign({}, wbsForm, { description: e.target.value })); } })),
                h(Field, { label: "Notes" }, h("input", { className: inputCls, value: wbsForm.notes,
                  onChange: function (e) { setWbsForm(Object.assign({}, wbsForm, { notes: e.target.value })); } })),
                h(Field, { label: "From" }, h("input", { className: inputCls, type: "date", value: wbsForm.effective_from,
                  onChange: function (e) { setWbsForm(Object.assign({}, wbsForm, { effective_from: e.target.value })); } })),
                h(Field, { label: "To" }, h("input", { className: inputCls, type: "date", value: wbsForm.effective_to,
                  onChange: function (e) { setWbsForm(Object.assign({}, wbsForm, { effective_to: e.target.value })); } })),
                h(Field, { label: "Engagement" }, h("select", { className: inputCls, value: wbsForm.project_id,
                  onChange: function (e) { setWbsForm(Object.assign({}, wbsForm, { project_id: e.target.value })); } },
                  h("option", { value: "" }, "Optional"), projectOptions)),
                h("label", { className: "flex items-center gap-1 text-sm" },
                  h("input", { type: "checkbox", checked: wbsForm.active, onChange: function (e) {
                    setWbsForm(Object.assign({}, wbsForm, { active: e.target.checked }));
                  } }), "Active"),
                h("button", { className: primaryCls, type: "submit" }, wbsForm.id ? "Save WBS" : "Add WBS"))),
            h("div", { className: "rounded-lg border p-4 space-y-2" },
              h("div", { className: "text-sm font-medium" }, "Environments"),
              (profile.environments || []).map(function (row) {
                return h("div", { key: row.id, className: "flex items-center justify-between gap-2 text-sm" },
                  h("div", null,
                    row.url
                      ? h("a", { href: row.url, target: "_blank", rel: "noopener noreferrer" }, row.name)
                      : h("span", null, row.name),
                    h("span", { className: "text-xs text-muted-foreground" },
                      " · " + row.env_type + (row.identifier ? " · " + row.identifier : ""))),
                  h("div", { className: "flex gap-1" },
                    h("button", { className: btnCls, type: "button", onClick: function () {
                      setEnvForm({ id: row.id, name: row.name || "", env_type: row.env_type || "other", url: row.url || "",
                        identifier: row.identifier || "", project_id: row.project_id || "", notes: row.notes || "" });
                    } }, "Edit"),
                    h("button", { className: btnCls, type: "button", onClick: function () {
                      send("DELETE", "/engagements/" + selected + "/environments/" + row.id)
                        .then(function () { say("Environment deleted."); refresh(selected); })
                        .catch(function (x) { say(x.message, true); });
                    } }, "Delete")));
              }),
              h("form", { onSubmit: saveEnv, className: "metis-fields", style: { alignItems: "end" } },
                h(Field, { label: "Name" }, h("input", { className: inputCls, value: envForm.name,
                  onChange: function (e) { setEnvForm(Object.assign({}, envForm, { name: e.target.value })); } })),
                h(Field, { label: "Type" }, h("select", { className: inputCls, value: envForm.env_type,
                  onChange: function (e) { setEnvForm(Object.assign({}, envForm, { env_type: e.target.value })); } },
                  ENV_TYPES.map(function (kind) { return h("option", { key: kind, value: kind }, kind); }))),
                h(Field, { label: "URL" }, h("input", { className: inputCls, value: envForm.url, placeholder: "https://",
                  onChange: function (e) { setEnvForm(Object.assign({}, envForm, { url: e.target.value })); } })),
                h(Field, { label: "Identifier" }, h("input", { className: inputCls, value: envForm.identifier, placeholder: "instance or account label",
                  onChange: function (e) { setEnvForm(Object.assign({}, envForm, { identifier: e.target.value })); } })),
                h(Field, { label: "Notes" }, h("input", { className: inputCls, value: envForm.notes,
                  onChange: function (e) { setEnvForm(Object.assign({}, envForm, { notes: e.target.value })); } })),
                h("button", { className: primaryCls, type: "submit" }, envForm.id ? "Save link" : "Add link"))),
            h("div", { className: "rounded-lg border p-4 space-y-2" },
              h("div", { className: "text-sm font-medium" }, "Contacts"),
              (profile.people || []).map(function (row) {
                return h("div", { key: row.person_id, className: "flex items-center justify-between gap-2 text-sm" },
                  h("span", null, row.display_name,
                    h("span", { className: "text-xs text-muted-foreground" },
                      (row.role ? " · " + row.role : "") + (row.organization ? " · " + row.organization : ""))),
                  h("button", { className: btnCls, type: "button", onClick: function () {
                    send("DELETE", "/engagements/" + selected + "/people/" + row.person_id)
                      .then(function () { say("Contact removed."); refresh(selected); })
                      .catch(function (x) { say(x.message, true); });
                  } }, "Remove"));
              }),
              h("form", { onSubmit: linkPerson, className: "flex gap-2 flex-wrap" },
                h("select", { className: inputCls, value: personForm.person_id, onChange: function (e) {
                  setPersonForm(Object.assign({}, personForm, { person_id: e.target.value }));
                } }, h("option", { value: "" }, "Link a person"), people.map(function (row) {
                  return h("option", { key: row.id, value: row.id }, row.display_name);
                })),
                h("input", { className: inputCls, style: { maxWidth: "10rem" }, placeholder: "role", value: personForm.role,
                  onChange: function (e) { setPersonForm(Object.assign({}, personForm, { role: e.target.value })); } }),
                h("button", { className: primaryCls, type: "submit" }, "Link"))),
            h("div", { className: "rounded-lg border p-4 space-y-2" },
              h("div", { className: "text-sm font-medium" }, "Notes"),
              (profile.knowledge || []).map(function (row) {
                return h("div", { key: row.document_id, className: "flex items-center justify-between gap-2 text-sm" },
                  h("span", null, row.title || "Untitled note"),
                  h("button", { className: btnCls, type: "button", onClick: function () {
                    send("DELETE", "/engagements/" + selected + "/knowledge/" + row.document_id)
                      .then(function () { say("Note unlinked."); refresh(selected); })
                      .catch(function (x) { say(x.message, true); });
                  } }, "Unlink"));
              }),
              h("form", { onSubmit: linkNote, className: "flex gap-2" },
                h("select", { className: inputCls, value: noteId, onChange: function (e) { setNoteId(e.target.value); } },
                  h("option", { value: "" }, "Link a note"),
                  notes.map(function (row) { return h("option", { key: row.id, value: row.id }, row.title || "Untitled"); })),
                h("button", { className: primaryCls, type: "submit" }, "Link")))))),
      h(Notice, { text: msg, error: err }));
  }

  // ------------------------------------------------------------------ Health
  // Machine alerts: Beszel (VPS + desktop agents) and the stack watchdog, stored as
  // system-alert nudges. Graphs and thresholds live in Beszel itself.
  const BESZEL_URL = "https://personal-assistant-vps.tail8bf3d1.ts.net:9122";

  function Health() {
    const [alerts, setAlerts] = React.useState(null);
    const [err, setErr] = React.useState("");
    function load() {
      setErr("");
      api("/health/alerts").then(function (d) { setAlerts(d.alerts || []); }).catch(function (e) { setErr(e.message); });
    }
    React.useEffect(load, []);
    return h("div", { className: "space-y-3" },
      h("div", { className: "flex items-center gap-2 flex-wrap" },
        h("h2", { className: "text-lg font-semibold mr-2" }, "PlatformHealth"),
        h("a", { className: primaryCls, href: BESZEL_URL, target: "_blank", rel: "noopener" }, "Open Beszel"),
        h("button", { className: btnCls, type: "button", onClick: load }, "Refresh")),
      h("p", { className: "text-xs text-muted-foreground" },
        "Alerts from Beszel and the stack watchdog. Urgent ones (down, unhealthy) push at once; the rest go out at the next nudge slot."),
      err ? h(Notice, { text: err, error: true }) : null,
      !alerts && !err ? h("p", { className: "text-sm text-muted-foreground" }, "Loading…") : null,
      alerts && !alerts.length ? h("p", { className: "text-sm text-muted-foreground" }, "No alerts yet.") : null,
      alerts && alerts.length ? h("div", { className: "metis-task-table" },
        alerts.map(function (a) {
          return h("div", { key: a.id, className: "metis-task-row", style: { cursor: "default" } },
            h("div", { className: "text-sm text-muted-foreground", style: { minWidth: "9rem" } },
              new Date(a.created_at).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })),
            h("div", { className: "text-sm", style: { flex: 1 } },
              a.urgent ? h("span", { className: "metis-badge", style: { marginRight: ".4rem" } }, "urgent") : null,
              a.link ? h("a", { href: a.link, target: "_blank", rel: "noopener", className: "font-medium" }, a.title) : h("span", { className: "font-medium" }, a.title),
              a.body && a.body !== a.title ? h("div", { className: "text-xs text-muted-foreground", style: { whiteSpace: "pre-wrap" } }, a.body) : null),
            h("div", { className: "text-xs text-muted-foreground", style: { minWidth: "6rem", textAlign: "right" } },
              a.status === "SUPPRESSED" ? "not sent: " + (a.status_reason || "suppressed") : a.status.toLowerCase()));
        })) : null);
  }

  function Writing() {
    const [pane, setPane] = React.useState("inbox");
    const [seeds, setSeeds] = React.useState([]);
    const [works, setWorks] = React.useState([]);
    const [work, setWork] = React.useState(null);
    const [section, setSection] = React.useState(null);
    const [revisions, setRevisions] = React.useState([]);
    const [cuts, setCuts] = React.useState([]);
    const [body, setBody] = React.useState("");
    const [draft, setDraft] = React.useState("");
    const [title, setTitle] = React.useState("");
    const [kind, setKind] = React.useState("STORY");
    const [msg, setMsg] = React.useState("");
    const [err, setErr] = React.useState(false);
    const [archive, setArchive] = React.useState(false);
    const [busy, setBusy] = React.useState(false);
    const [query, setQuery] = React.useState("");
    const [hits, setHits] = React.useState([]);
    const [bibleWorlds, setBibleWorlds] = React.useState([]);
    const [bibleWorld, setBibleWorld] = React.useState(null);
    const [worldName, setWorldName] = React.useState("");
    const [worldKind, setWorldKind] = React.useState("NOVEL");
    const [entryName, setEntryName] = React.useState("");
    const [entryKind, setEntryKind] = React.useState("CHARACTER");
    const keyRef = React.useRef("");
    function say(text, isErr) { setMsg(text); setErr(!!isErr); }
    function loadSeeds(showArchive) {
      api("/writing/seeds" + (showArchive ? "?status=ARCHIVED" : ""))
        .then(function (d) { setSeeds(d.seeds || []); })
        .catch(function (x) { say(x.message, true); });
    }
    function loadWorks() {
      api("/writing/works").then(function (d) { setWorks(d.works || []); }).catch(function (x) { say(x.message, true); });
    }
    function loadBible() {
      api("/writing/worlds").then(function (d) { setBibleWorlds(d.worlds || []); }).catch(function (x) { say(x.message, true); });
    }
    function openBible(id) {
      api("/writing/worlds/" + id).then(function (d) { setBibleWorld(d); }).catch(function (x) { say(x.message, true); });
    }
    function openWork(id) {
      api("/writing/works/" + id).then(function (d) {
        setWork(d);
        setPane("desk");
        setSection(null);
        setDraft("");
        setRevisions([]);
      }).catch(function (x) { say(x.message, true); });
    }
    function openBoard(id) {
      api("/writing/works/" + id).then(function (d) {
        setWork(d);
        setPane("board");
      }).catch(function (x) { say(x.message, true); });
    }
    function moveCard(item, neighbor, later) {
      var body = { expected_rank: item.rank };
      if (later) body.after_id = neighbor.id;
      else body.before_id = neighbor.id;
      post("/writing/sections/" + item.id + "/move", body)
        .then(function () { say("Moved."); if (work) openBoard(work.id); })
        .catch(function (x) { say(x.message, true); if (work) openBoard(work.id); });
    }
    function cutCard(id) {
      post("/writing/sections/" + id + "/cut", {})
        .then(function () { say("Cut. The scene is in the archive."); if (work) openBoard(work.id); })
        .catch(function (x) { say(x.message, true); });
    }
    React.useEffect(function () { loadSeeds(archive); loadWorks(); loadBible(); }, [archive]);
    function capture(e) {
      e.preventDefault();
      var text = body.trim();
      if (!text) return;
      if (!keyRef.current) keyRef.current = newSeedKey();
      setBusy(true);
      post("/writing/seeds", { body: text, idempotency_key: keyRef.current, source: "UI" })
        .then(function (d) {
          setBusy(false);
          keyRef.current = "";
          setBody("");
          say(d.duplicate ? "Already saved." : "Seed saved.");
          loadSeeds(archive);
        })
        .catch(function (x) { setBusy(false); say(x.message, true); });
    }
    function hide(id) {
      post("/writing/seeds/" + id + "/archive", {})
        .then(function () { say("Archived. The seed is still stored."); loadSeeds(archive); })
        .catch(function (x) { say(x.message, true); });
    }
    function promote(id) {
      post("/writing/seeds/" + id + "/promote", { kind: "work" })
        .then(function (d) { say("Work started."); loadSeeds(archive); loadWorks(); if (d.work) openWork(d.work.id); })
        .catch(function (x) { say(x.message, true); });
    }
    function createWork(e) {
      e.preventDefault();
      if (!title.trim()) return;
      post("/writing/works", { title: title.trim(), kind: kind })
        .then(function (d) { setTitle(""); say("Work created."); loadWorks(); openWork(d.id); })
        .catch(function (x) { say(x.message, true); });
    }
    function openSection(id) {
      api("/writing/sections/" + id).then(function (d) {
        setSection(d);
        setDraft(d.body_markdown || "");
        api("/writing/sections/" + id + "/revisions").then(function (r) { setRevisions(r.revisions || []); }).catch(function () {});
      }).catch(function (x) { say(x.message, true); });
    }
    function saveSection() {
      if (!section) return;
      setBusy(true);
      api("/writing/sections/" + section.id, { method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ body_markdown: draft, title: section.title || "" }) })
        .then(function (d) { setBusy(false); setSection(d); say("Saved. The previous wording is kept."); openWork(d.work_id); openSection(d.id); })
        .catch(function (x) { setBusy(false); say(x.message, true); });
    }
    function snapshot() {
      if (!section) return;
      post("/writing/sections/" + section.id + "/snapshot", {})
        .then(function () { say("Snapshot stored."); openSection(section.id); })
        .catch(function (x) { say(x.message, true); });
    }
    function cutSection(id) {
      post("/writing/sections/" + id + "/cut", {})
        .then(function () { say("Cut. The scene is in the archive."); setSection(null); if (work) openWork(work.id); })
        .catch(function (x) { say(x.message, true); });
    }
    function restore(id) {
      post("/writing/revisions/" + id + "/restore", {})
        .then(function (d) { say("Restored."); openWork(d.work_id); openSection(d.id); })
        .catch(function (x) { say(x.message, true); });
    }
    function addSection(e) {
      e.preventDefault();
      if (!work) return;
      var name = (e.target.elements.namedItem("sectionTitle") || {}).value || "";
      post("/writing/works/" + work.id + "/sections", { title: name })
        .then(function (d) { e.target.reset(); openWork(work.id); openSection(d.id); })
        .catch(function (x) { say(x.message, true); });
    }
    function runSearch(e) {
      e.preventDefault();
      var needle = query.trim();
      if (!needle) return;
      api("/writing/search?q=" + encodeURIComponent(needle))
        .then(function (d) { setHits(d.results || []); })
        .catch(function (x) { say(x.message, true); });
    }
    function createWorld(e) {
      e.preventDefault();
      if (!worldName.trim()) return;
      post("/writing/worlds", { name: worldName.trim(), kind: worldKind })
        .then(function (d) { setWorldName(""); say("World created."); loadBible(); openBible(d.id); })
        .catch(function (x) { say(x.message, true); });
    }
    function createEntry(e) {
      e.preventDefault();
      if (!bibleWorld || !entryName.trim()) return;
      var person = (e.target.elements.namedItem("personId") || {}).value || "";
      var note = (e.target.elements.namedItem("documentId") || {}).value || "";
      post("/writing/worlds/" + bibleWorld.id + "/entries", {
        name: entryName.trim(), kind: entryKind, person_id: person || null
      }).then(function (d) {
        setEntryName("");
        var linked = note ? post("/writing/entries/" + d.id + "/documents", { document_id: note }) : Promise.resolve();
        return linked.then(function () { say("Entry saved."); openBible(bibleWorld.id); });
      }).catch(function (x) { say(x.message, true); });
    }
    var chips = [["inbox", "Inbox"], ["works", "Works"], ["desk", "Desk"], ["board", "Board"], ["search", "Search"], ["bible", "Bible"]];
    var worldKinds = [["NOVEL", "Novel"], ["GAME", "Game"], ["CAMPAIGN", "Campaign"], ["OTHER", "Other"]];
    var entryKinds = [["CHARACTER", "Character"], ["PLACE", "Place"], ["LORE", "Lore"]];
    var kinds = [["STORY", "Story"], ["ARTICLE", "Article"], ["CAMPAIGN", "Campaign"], ["THREAD", "Thread"]];
    return h("div", { className: "space-y-4" },
      h("div", null,
        h("h2", { className: "text-lg font-semibold" }, "Writing"),
        h("p", { className: "text-sm text-muted-foreground mt-1" },
          "This is the greenhouse. A seed waits here until you promote it.")),
      h("div", { className: "metis-views-bar" }, chips.map(function (chip) {
        return h("button", { key: chip[0], type: "button", className: "metis-view-chip" + (pane === chip[0] ? " active" : ""),
          onClick: function () { setPane(chip[0]); } }, chip[1]);
      })),
      h(Notice, { text: msg, error: err }),
      pane === "inbox" ? h("div", { className: "space-y-3" },
        h("form", { onSubmit: capture, className: "flex gap-2" },
          h("input", { className: inputCls, value: body, placeholder: "A sentence you don't want to lose",
            onChange: function (e) { setBody(e.target.value); keyRef.current = ""; } }),
          h("button", { className: primaryCls, type: "submit", disabled: busy }, "Capture")),
        h("label", { className: "flex items-center gap-2 text-sm" },
          h("input", { type: "checkbox", checked: archive, onChange: function (e) { setArchive(e.target.checked); } }),
          "Show archive"),
        seeds.length ? h("div", { className: "space-y-2" }, seeds.map(function (seed) {
          return h("div", { key: seed.id, className: "rounded-md border p-3 flex items-start justify-between gap-3" },
            h("div", null,
              h("div", { className: "text-sm", style: { whiteSpace: "pre-wrap" } }, seed.body),
              h("div", { className: "text-xs text-muted-foreground mt-1" }, seed.source + " · " + seed.status)),
            archive ? null : h("span", { className: "flex gap-2" },
              h("button", { className: btnCls, type: "button", onClick: function () { promote(seed.id); } }, "Make a work"),
              h("button", { className: btnCls, type: "button", onClick: function () { hide(seed.id); } }, "Archive")));
        })) : h("p", { className: "text-sm text-muted-foreground" }, archive ? "No archived seeds." : "No open seeds.")) : null,
      pane === "works" ? h("div", { className: "space-y-3" },
        h("form", { onSubmit: createWork, className: "flex gap-2 flex-wrap" },
          h("input", { className: inputCls, value: title, placeholder: "Title", onChange: function (e) { setTitle(e.target.value); } }),
          h("select", { className: inputCls, style: { maxWidth: "10rem" }, value: kind, onChange: function (e) { setKind(e.target.value); } },
            kinds.map(function (item) { return h("option", { key: item[0], value: item[0] }, item[1]); })),
          h("button", { className: primaryCls, type: "submit" }, "New work")),
        works.length ? h("div", { className: "space-y-2" }, works.map(function (item) {
          return h("button", { key: item.id, type: "button", className: "metis-item", onClick: function () { openWork(item.id); } },
            h("div", { className: "metis-item-title" }, item.title),
            h("div", { className: "metis-item-sub" }, item.kind + " · " + item.status));
        })) : h("p", { className: "text-sm text-muted-foreground" }, "No works yet.")) : null,
      pane === "search" ? h("div", { className: "space-y-3" },
        h("p", { className: "text-sm text-muted-foreground" }, "Search the greenhouse"),
        h("form", { onSubmit: runSearch, className: "flex gap-2" },
          h("input", { className: inputCls, value: query, placeholder: "A word from a seed, a synopsis, or a scene",
            onChange: function (e) { setQuery(e.target.value); } }),
          h("button", { className: primaryCls, type: "submit" }, "Search")),
        hits.length ? h("div", { className: "space-y-2" }, hits.map(function (hit, index) {
          return h("div", { key: String(hit.owner_id) + "-" + index, className: "rounded-md border p-3" },
            h("div", { className: "text-xs text-muted-foreground" }, hit.kind + (hit.status ? " · " + hit.status : "")),
            h("div", { className: "text-sm mt-1" }, hit.snippet));
        })) : h("p", { className: "text-sm text-muted-foreground" }, "No matches.")) : null,
      pane === "board" ? h("div", { className: "space-y-3" },
        works.length ? h("div", { className: "space-y-1" }, works.map(function (item) {
          return h("div", { key: item.id, className: "flex items-center justify-between gap-2" },
            h("button", { type: "button", className: "metis-item", onClick: function () { openBoard(item.id); } }, item.title),
            h("span", { className: "text-xs text-muted-foreground" }, item.kind + " · " + item.status));
        })) : h("p", { className: "text-sm text-muted-foreground" }, "No works yet."),
        work && work.sections ? h("div", { className: "space-y-2" }, (work.sections || []).slice().sort(function (a, b) {
          return String(a.rank).localeCompare(String(b.rank));
        }).map(function (item, index, list) {
          return h("div", { key: item.id, className: "metis-board-card rounded-md border p-3 space-y-1" },
            h("div", { className: "metis-item-title" }, item.title || "Untitled"),
            item.synopsis ? h("div", { className: "text-sm" }, item.synopsis) : null,
            h("div", { className: "text-xs text-muted-foreground" }, (item.pov || "No POV") + " · " + item.status),
            h("div", { className: "flex gap-2 flex-wrap" },
              index > 0 ? h("button", { className: btnCls, type: "button", onClick: function () { moveCard(item, list[index - 1], false); } }, "Earlier") : null,
              index < list.length - 1 ? h("button", { className: btnCls, type: "button", onClick: function () { moveCard(item, list[index + 1], true); } }, "Later") : null,
              h("button", { className: btnCls, type: "button", onClick: function () { cutCard(item.id); } }, "Cut")));
        })) : null) : null,
      pane === "bible" ? h("div", { className: "space-y-3" },
        h("form", { onSubmit: createWorld, className: "flex gap-2 flex-wrap" },
          h("input", { className: inputCls, value: worldName, placeholder: "New world",
            onChange: function (e) { setWorldName(e.target.value); } }),
          h("select", { className: inputCls, style: { maxWidth: "10rem" }, value: worldKind,
            onChange: function (e) { setWorldKind(e.target.value); } },
            worldKinds.map(function (item) { return h("option", { key: item[0], value: item[0] }, item[1]); })),
          h("button", { className: primaryCls, type: "submit" }, "New world")),
        bibleWorlds.length ? h("div", { className: "space-y-2" }, bibleWorlds.map(function (item) {
          return h("button", { key: item.id, type: "button", className: "metis-item", onClick: function () { openBible(item.id); } },
            h("div", { className: "metis-item-title" }, item.name),
            h("div", { className: "metis-item-sub" }, item.kind));
        })) : h("p", { className: "text-sm text-muted-foreground" }, "New world"),
        bibleWorld ? h("div", { className: "space-y-2" },
          h("div", { className: "text-sm font-medium" }, bibleWorld.name),
          (bibleWorld.entries || []).map(function (entry) {
            return h("div", { key: entry.id, className: "rounded-md border p-3" },
              h("div", { className: "text-xs text-muted-foreground" }, entry.kind),
              h("div", { className: "text-sm" }, entry.name),
              entry.summary ? h("div", { className: "text-sm text-muted-foreground" }, entry.summary) : null);
          }),
          h("form", { onSubmit: createEntry, className: "flex gap-2 flex-wrap" },
            h("input", { className: inputCls, value: entryName, placeholder: "Name",
              onChange: function (e) { setEntryName(e.target.value); } }),
            h("select", { className: inputCls, style: { maxWidth: "10rem" }, value: entryKind,
              onChange: function (e) { setEntryKind(e.target.value); } },
              entryKinds.map(function (item) { return h("option", { key: item[0], value: item[0] }, item[1]); })),
            h("input", { className: inputCls, name: "personId", placeholder: "Person id" }),
            h("input", { className: inputCls, name: "documentId", placeholder: "Note id" }),
            h("button", { className: btnCls, type: "submit" }, "Add entry"))) : null) : null,
      pane === "desk" ? h("div", { className: "space-y-3" },
        work ? h("div", { className: "space-y-3" },
          h("div", { className: "text-sm font-medium" }, work.title + " · " + work.kind),
          h("form", { onSubmit: addSection, className: "flex gap-2" },
            h("input", { className: inputCls, name: "sectionTitle", placeholder: work.kind === "THREAD" ? "Post" : "Section" }),
            h("button", { className: btnCls, type: "submit" }, "Add")),
          (work.sections || []).length ? h("div", { className: "space-y-1" }, work.sections.map(function (item) {
            return h("button", { key: item.id, type: "button", className: "metis-item", onClick: function () { openSection(item.id); } },
              h("div", { className: "metis-item-title" }, item.title || "Untitled"),
              h("div", { className: "metis-item-sub" }, item.status));
          })) : h("p", { className: "text-sm text-muted-foreground" }, "No live sections."),
          (work.cuts || []).length ? h("div", { className: "space-y-1" },
            h("div", { className: "text-xs text-muted-foreground" }, "Cut archive"),
            work.cuts.map(function (item) {
              return h("button", { key: item.id, type: "button", className: "metis-item", onClick: function () { openSection(item.id); } },
                h("div", { className: "metis-item-title" }, item.title || "Untitled"),
                h("div", { className: "metis-item-sub" }, "CUT"));
            })) : null,
          section ? h("div", { className: "space-y-2" },
            h("textarea", { className: inputCls, rows: 12, value: draft, onChange: function (e) { setDraft(e.target.value); } }),
            h("div", { className: "flex gap-2 flex-wrap" },
              h("button", { className: primaryCls, type: "button", disabled: busy, onClick: saveSection }, "Save"),
              h("button", { className: btnCls, type: "button", onClick: snapshot }, "Snapshot"),
              h("button", { className: btnCls, type: "button", onClick: function () { cutSection(section.id); } }, "Cut")),
            revisions.length ? h("div", { className: "space-y-1" },
              h("div", { className: "text-xs text-muted-foreground" }, "History"),
              revisions.map(function (rev) {
                return h("div", { key: rev.id, className: "flex items-center justify-between gap-2 text-sm" },
                  h("span", null, rev.reason),
                  h("button", { className: btnCls, type: "button", onClick: function () { restore(rev.id); } }, "Restore"));
              })) : null) : null) : h("p", { className: "text-sm text-muted-foreground" }, "Open a work from Works.")) : null);
  }

  function MetisPage() {
    const [view, setView] = React.useState("daily");
    const [nonce, setNonce] = React.useState(0);
    const [pending, setPending] = React.useState(0);
    const [mapCenter, setMapCenter] = React.useState(null);
    function loadCounts() {
      Promise.all([
        api("/review").catch(function () { return { counts: {} }; }),
        api("/engine-migrations").catch(function () { return { proposals: [] }; }),
        api("/sunday").catch(function () { return { proposals: [] }; }),
      ]).then(function (pair) {
        const c = pair[0].counts || {};
        setPending((c.proposals || 0) + (c.memories || 0) + ((pair[1].proposals || []).length) + ((pair[2].proposals || []).length));
      }).catch(function () {});
    }
    React.useEffect(loadCounts, []);
    const tabs = [["daily", "Daily"], ["today", "Today"], ["tasks", "Tasks"], ["review", "Review" + (pending ? " (" + pending + ")" : "")],
                  ["planning", "Planning"], ["engagements", "Engagements"],
                  ["memories", "Memories"], ["about", "About"], ["people", "People"], ["map", "Map"], ["travel", "Travel"], ["activity", "Activity"], ["knowledge", "Knowledge"], ["writing", "Writing"], ["health", "PlatformHealth"], ["admin", "Admin"]];
    return h("div", { className: "space-y-4 metis-root" },
      h("div", null,
        h("h1", { className: "text-xl font-semibold" }, "Metis"),
        h("p", { className: "text-sm text-muted-foreground mt-1" },
          "Your Personal Assistant Harness. Changes here go through the same services the agent uses, so every write is audited.")),
      h("div", { className: "flex gap-2 flex-wrap" }, tabs.map(function (t) {
        return h("button", { key: t[0], type: "button", onClick: function () { setView(t[0]); },
          className: btnCls + (view === t[0] ? " bg-muted font-medium" : "") }, t[1]);
      })),
      view === "today" ? h(Today, { key: "t" + nonce, onChanged: function () { setNonce(nonce + 1); } }) : null,
      view === "tasks" ? h(Tasks, { key: "k" + nonce }) : null,
      view === "review" ? h(Review, { onCounts: loadCounts }) : null,
      view === "planning" ? h(Planning, null) : null,
      view === "engagements" ? h(Engagements, null) : null,
      view === "memories" ? h(Memories, null) : null,
      view === "about" ? h(About, null) : null,
      view === "people" ? h(People, { key: "p" + nonce, onOpenMap: function (node) { setMapCenter(node); setView("map"); } }) : null,
      view === "map" ? h(MindMap, { key: "m" + (mapCenter || ""), initialCenter: mapCenter }) : null,
      view === "travel" ? h(Travel, null) : null,
      view === "activity" ? h(Activity, null) : null,
      view === "knowledge" ? h(Knowledge, null) : null,
      view === "writing" ? h(Writing, null) : null,
      view === "daily" ? h(Daily, null) : null,
      view === "health" ? h(Health, null) : null,
      view === "admin" ? h(Admin, null) : null);
  }

  window.__HERMES_PLUGINS__.register("personal-assistant", MetisPage);
})();
