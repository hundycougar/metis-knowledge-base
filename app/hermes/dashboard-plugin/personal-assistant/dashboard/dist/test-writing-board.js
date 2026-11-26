/* Outline board: three scene cards in rank order. Move later posts the current rank.
 * Mounts the plugin with real React in jsdom. No new dependency. */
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

const WORK = "11111111-1111-4111-8111-111111111111";
const GATE = "22222222-2222-4222-8222-222222222222";
const HARBOR = "33333333-3333-4333-8333-333333333333";
const WELL = "44444444-4444-4444-8444-444444444444";
const sections = [
  { id: GATE, title: "Gate", synopsis: "the gate", pov: "Mara", status: "DRAFTED", rank: "n", body_markdown: "secret prose of the locked gate" },
  { id: HARBOR, title: "Harbor", synopsis: "moonlit harbor", pov: "Mara", status: "SKETCHED", rank: "o", body_markdown: "secret prose of the harbor" },
  { id: WELL, title: "Well", synopsis: "the well", pov: "Jon", status: "IDEA", rank: "p", body_markdown: "secret prose of the well" },
];
const calls = [];
function reply(body) { return { ok: true, json: function () { return Promise.resolve(body); } }; }
dom.window.fetch = function (url, opts) {
  const method = (opts && opts.method) || "GET";
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  calls.push([method, url, body]);
  if (url.indexOf("/writing/works/" + WORK) !== -1 && method === "GET") {
    return Promise.resolve(reply({
      id: WORK, title: "Greyford", kind: "STORY", status: "DRAFTING", sections: sections, cuts: [],
    }));
  }
  if (url.indexOf("/writing/works") !== -1 && method === "GET") {
    return Promise.resolve(reply({ works: [{ id: WORK, title: "Greyford", kind: "STORY", status: "DRAFTING" }] }));
  }
  if (url.indexOf("/writing/seeds") !== -1) return Promise.resolve(reply({ seeds: [] }));
  if (url.indexOf("/writing/worlds") !== -1) return Promise.resolve(reply({ worlds: [] }));
  if (url.indexOf("/review") !== -1) return Promise.resolve(reply({ counts: {} }));
  if (method === "POST") return Promise.resolve(reply({}));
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
const tick = () => act(() => new Promise((r) => setTimeout(r, 30)));
function button(text, root) {
  const scope = root || document;
  return Array.from(scope.querySelectorAll("button")).find((b) => b.textContent.trim() === text);
}

(async function main() {
  const root = createRoot(document.getElementById("root"));
  await act(async () => { root.render(React.createElement(registered)); });
  await tick();
  await act(async () => { button("Writing").click(); });
  await tick();
  await act(async () => { button("Board").click(); });
  await tick();
  await act(async () => { button("Greyford").click(); });
  await tick();

  const cards = Array.from(document.querySelectorAll(".metis-board-card"));
  const titles = cards.map((card) => card.querySelector(".metis-item-title").textContent);
  ok(titles.join(",") === "Gate,Harbor,Well", "three cards in rank order");
  ok(cards.every((card) => card.textContent.indexOf("secret prose") === -1), "cards omit section prose");
  ok(/moonlit harbor/.test(cards[1].textContent) && /Mara/.test(cards[1].textContent) && /SKETCHED/.test(cards[1].textContent),
    "card shows synopsis, POV, and status");

  await act(async () => { button("Later", cards[1]).click(); });
  await tick();
  const moved = calls.find((c) => c[0] === "POST" && c[1].indexOf("/writing/sections/" + HARBOR + "/move") !== -1);
  const route = fs.readFileSync(path.join(__dirname, "..", "plugin_api.py"), "utf8");
  const wired = route.indexOf('"/writing/sections/{section_id}/move"') !== -1
    && route.indexOf('"writing_section_move"') !== -1;
  ok(wired && moved && moved[2].expected_rank === "o" && moved[2].after_id === WELL,
    "move-later posts writing_section_move with the expected rank");

  await act(async () => { root.unmount(); });
  if (failures) { console.log(failures + " failure(s)"); process.exit(1); }
  console.log("all passed");
})().catch((e) => { console.error(e); process.exit(1); });
