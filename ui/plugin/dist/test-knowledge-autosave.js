/* Knowledge autosave: unsaved note edits survive leaving the tab (unmount) and come back on
 * return; saving clears the kept draft. Mounts the whole plugin with real React in jsdom and a
 * fake fetch. The rich editor cannot load here (no script URL), so the plain textarea
 * fallback stands in for it, which goes through the same onBodyChange path. */
"use strict";
const path = require("path"), fs = require("fs");
const NM = path.join(process.env.HOME, ".hermes/hermes-agent/node_modules");
const { JSDOM } = require(path.join(NM, "jsdom"));

const dom = new JSDOM("<!doctype html><html><body><div id='root'></div></body></html>", {
  url: "http://localhost/", pretendToBeVisual: true,
});
global.window = dom.window;
global.document = dom.window.document;
global.localStorage = dom.window.localStorage;
global.IS_REACT_ACT_ENVIRONMENT = true;

const React = require(path.join(NM, "react"));
const { createRoot } = require(path.join(NM, "react-dom/client"));
const { act } = React;

const NOTE_ID = "11111111-2222-3333-4444-555555555555";
const calls = [];
dom.window.fetch = function (url, opts) {
  const method = (opts && opts.method) || "GET";
  calls.push([method, url, opts && opts.body ? JSON.parse(opts.body) : null]);
  let body = {};
  if (url.endsWith("/notes") && method === "GET") body = { notes: [] };
  if (url.endsWith("/notes") && method === "POST") body = { id: NOTE_ID };
  if (url.endsWith("/review")) body = { counts: {} };
  if (url.endsWith("/note/" + NOTE_ID)) body = { note: { title: "Server title", content_markdown: "server body", tags: [] } };
  return Promise.resolve({ ok: true, json: function () { return Promise.resolve(body); } });
};
global.fetch = dom.window.fetch;

let registered = null;
dom.window.__HERMES_PLUGIN_SDK__ = { React: React };
dom.window.__HERMES_PLUGINS__ = { register: function (_name, C) { registered = C; } };
dom.window.eval(fs.readFileSync(path.join(__dirname, "index.js"), "utf8"));

let failures = 0;
function ok(cond, name) {
  console.log((cond ? "ok   " : "FAIL ") + name);
  if (!cond) failures++;
}
const tick = () => act(() => new Promise((r) => setTimeout(r, 20)));
function button(text) {
  return Array.from(document.querySelectorAll("button")).find((b) => b.textContent.indexOf(text) === 0);
}
function type(el, value) {
  const proto = el.tagName === "TEXTAREA" ? dom.window.HTMLTextAreaElement : dom.window.HTMLInputElement;
  Object.getOwnPropertyDescriptor(proto.prototype, "value").set.call(el, value);
  el.dispatchEvent(new dom.window.Event("input", { bubbles: true }));
}
const title = () => document.querySelector(".metis-doc-title");
const bodyBox = () => document.querySelector("textarea.metis-doc-body");

(async function main() {
  const root = createRoot(document.getElementById("root"));
  await act(async () => { root.render(React.createElement(registered)); });
  await tick();

  // new note, type, leave the tab
  await act(async () => { button("Knowledge").click(); });
  await tick();
  await act(async () => { button("New note").click(); });
  await tick();
  ok(!!bodyBox(), "textarea fallback is mounted");
  await act(async () => { type(title(), "Half-written idea"); });
  await act(async () => { type(bodyBox(), "some thoughts"); });
  const kept = JSON.parse(localStorage.getItem("metis-note-draft:new"));
  ok(kept && kept.title === "Half-written idea" && kept.body === "some thoughts", "draft kept on every keystroke");

  await act(async () => { button("Daily").click(); });
  await tick();
  ok(!title(), "editor gone after switching tab");

  // come back: the draft reopens by itself
  await act(async () => { button("Knowledge").click(); });
  await tick();
  ok(title() && title().value === "Half-written idea", "title restored on return");
  ok(bodyBox() && bodyBox().value === "some thoughts", "body restored on return");
  ok(/Restored unsaved changes/.test(document.body.textContent), "restore notice shown");

  // save: the note is created and the draft is gone
  await act(async () => { button("Create note").click(); });
  await tick();
  const create = calls.find((c) => c[0] === "POST" && c[1].endsWith("/notes"));
  ok(create && create[2].content_markdown === "some thoughts" && create[2].title === "Half-written idea", "create sent the restored content");
  ok(localStorage.getItem("metis-note-draft:new") === null, "draft cleared after save");
  ok(localStorage.getItem("metis-note-draft-last") === null, "last-draft pointer cleared after save");

  // existing note: an edit is kept under its id and wins over the server copy on reopen
  await act(async () => { type(bodyBox(), "edited body"); });
  ok(JSON.parse(localStorage.getItem("metis-note-draft:" + NOTE_ID)).body === "edited body", "edit to saved note kept under its id");
  await act(async () => { button("Daily").click(); });
  await tick();
  await act(async () => { button("Knowledge").click(); });
  await tick();
  ok(bodyBox() && bodyBox().value === "edited body", "existing note reopens with the unsaved edit, not the server copy");

  // discard brings the server copy back
  await act(async () => { button("Discard them").click(); });
  await tick();
  ok(bodyBox() && bodyBox().value === "server body", "discard reloads the saved note");
  ok(localStorage.getItem("metis-note-draft:" + NOTE_ID) === null, "discard drops the draft");

  await act(async () => { root.unmount(); });
  if (failures) { console.log(failures + " failure(s)"); process.exit(1); }
  console.log("all passed");
})().catch((e) => { console.error(e); process.exit(1); });
