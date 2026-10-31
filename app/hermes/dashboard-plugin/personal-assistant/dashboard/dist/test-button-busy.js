/* Click feedback: a button whose click starts a request is marked data-busy until the request
 * settles, and a second click while busy sends nothing. Mounts the plugin with real React in
 * jsdom; the create-note POST is held open so the busy window can be observed. */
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

const posts = [];
let releasePost = null;
function reply(body) { return { ok: true, json: function () { return Promise.resolve(body); } }; }
dom.window.fetch = function (url, opts) {
  const method = (opts && opts.method) || "GET";
  if (url.endsWith("/notes") && method === "POST") {
    posts.push(url);
    return new Promise(function (resolve) { releasePost = function () { resolve(reply({ id: "11111111-2222-3333-4444-555555555555" })); }; });
  }
  if (url.endsWith("/notes")) return Promise.resolve(reply({ notes: [] }));
  if (url.endsWith("/review")) return Promise.resolve(reply({ counts: {} }));
  return Promise.resolve(reply({}));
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

(async function main() {
  const root = createRoot(document.getElementById("root"));
  await act(async () => { root.render(React.createElement(registered)); });
  await tick();
  await act(async () => { button("Knowledge").click(); });
  await tick();
  await act(async () => { button("New note").click(); });
  await tick();
  await act(async () => { type(document.querySelector("textarea.metis-doc-body"), "body"); });

  const create = button("Create note");
  await act(async () => { create.click(); });
  ok(create.hasAttribute("data-busy"), "button is marked busy while its request runs");
  await act(async () => { create.click(); create.click(); });
  await tick();
  ok(posts.length === 1, "clicks on a busy button send nothing (posts=" + posts.length + ")");

  await act(async () => { releasePost(); });
  await tick();
  ok(!create.hasAttribute("data-busy"), "busy mark cleared when the request settles");
  ok(!button("Knowledge").hasAttribute("data-busy"), "tab buttons without requests never go busy");

  await act(async () => { root.unmount(); });
  if (failures) { console.log(failures + " failure(s)"); process.exit(1); }
  console.log("all passed");
})().catch((e) => { console.error(e); process.exit(1); });
