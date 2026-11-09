/* About tab: answer, attribute Noodle, manage a question, and export every active question.
 * Mounts the plugin with real React in jsdom. The rich editor cannot load here, so the
 * textarea fallback stands in for TipTap and uses the same save path. */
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

const Q1 = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const Q2 = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
const Q3 = "cccccccc-cccc-cccc-cccc-cccccccccccc";
const state = {
  answered: 1,
  total: 2,
  sections: [
    {
      name: "Origins and formative experiences",
      answered: 1,
      total: 1,
      questions: [{
        id: Q1,
        prompt: "What part of where you grew up still shows up?",
        hint: "A place, a habit.",
        section: "Origins and formative experiences",
        sort_order: 0,
        scope: "PERSONAL",
        origin: "SEED",
        archived: false,
        answer: {
          question_id: Q1,
          markdown: "The river town.",
          edited_by: "noodle",
          edited_at: "2026-11-09T18:04:00Z",
        },
      }],
    },
    {
      name: "Food and drink",
      answered: 0,
      total: 1,
      questions: [{
        id: Q2,
        prompt: "Describe a perfect meal.",
        hint: "Home cooking.",
        section: "Food and drink",
        sort_order: 1,
        scope: "PERSONAL",
        origin: "SEED",
        archived: false,
        answer: null,
      }],
    },
  ],
  archived: [{
    id: Q3,
    prompt: "An old question",
    hint: "Retired.",
    section: "Food and drink",
    sort_order: 2,
    scope: "PERSONAL",
    origin: "OWNER",
    archived: true,
    answer: { question_id: Q3, markdown: "Kept answer.", edited_by: "dashboard", edited_at: "2026-11-01T12:00:00Z" },
  }],
};
const calls = [];
const blobs = [];
// The plugin script resolves URL on the Node global (jsdom eval), same as the other plugin tests.
function captureObjectUrl(blob) { blobs.push(blob); return "blob:about"; }
global.URL.createObjectURL = captureObjectUrl;
dom.window.URL.createObjectURL = captureObjectUrl;
global.URL.revokeObjectURL = function () {};
dom.window.URL.revokeObjectURL = function () {};
dom.window.HTMLAnchorElement.prototype.click = function () {};
dom.window.fetch = function (url, opts) {
  const method = (opts && opts.method) || "GET";
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  calls.push([method, url, body]);
  if (url.indexOf("/about/answers/") !== -1 && method === "PUT") {
    state.sections[1].questions[0].answer = {
      question_id: Q2, markdown: body.content_markdown, edited_by: "dashboard", edited_at: "2026-11-09T18:10:00Z",
    };
    state.sections[1].answered = 1;
    state.answered = 2;
  }
  if (url.indexOf("/about/questions/" + Q1) !== -1 && method === "PATCH" && body && body.archived === true) {
    const [question] = state.sections[0].questions.splice(0, 1);
    question.archived = true;
    state.archived.push(question);
    state.sections[0].total = 0;
    state.sections[0].answered = 0;
    state.total = 1;
    state.answered = state.answered > 0 ? state.answered - 1 : 0;
  }
  if (url.indexOf("/about/questions/reorder") !== -1 && method === "POST") {
    const order = {};
    body.ids.forEach(function (id, i) { order[id] = i; });
    const flat = [];
    state.sections.forEach(function (section) { section.questions.forEach(function (q) { flat.push(q); }); });
    flat.sort(function (a, b) { return order[a.id] - order[b.id]; });
    flat.forEach(function (q, i) { q.sort_order = i; });
  }
  let payload = {};
  if (url.indexOf("/about") !== -1 && method === "GET") payload = JSON.parse(JSON.stringify(state));
  if (url.endsWith("/review")) payload = { counts: {} };
  return Promise.resolve({ ok: true, json: function () { return Promise.resolve(payload); } });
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
function button(text) {
  return Array.from(document.querySelectorAll("button")).find((b) => b.textContent.trim() === text);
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
  await act(async () => { button("About").click(); });
  await tick();

  ok(/1 of 2 answered/.test(document.body.textContent), "count of answered questions");
  ok(/Last edited by Noodle/.test(document.body.textContent), "Noodle is shown as the editor");
  ok(/The river town\./.test(document.body.textContent), "saved answer is rendered");

  await act(async () => { button("Unanswered").click(); });
  await tick();
  ok(!/river town/.test(document.body.textContent), "unanswered filter hides answered questions");
  ok(/perfect meal/.test(document.body.textContent), "unanswered filter keeps the open question");
  await act(async () => { button("All").click(); });
  await tick();

  await act(async () => { button("Answer").click(); });
  await tick();
  const box = document.querySelector("textarea.metis-about-answer");
  ok(!!box, "textarea stands in for the editor");
  await act(async () => { type(box, "Pasta at the kitchen table."); });
  await act(async () => { button("Done").click(); });
  await tick();
  const saved = calls.find((c) => c[0] === "PUT" && c[1].indexOf("/about/answers/" + Q2) !== -1);
  ok(saved && saved[2].content_markdown === "Pasta at the kitchen table." && saved[2].mode === "replace",
    "answer saved as replace from the tab");
  ok(/2 of 2 answered/.test(document.body.textContent), "count updates after the save");

  await act(async () => { button("Manage questions").click(); });
  await tick();
  const prompt = document.querySelector("[data-about-prompt]");
  await act(async () => { type(prompt, "Where does home still show up?"); });
  await act(async () => { button("Save question").click(); });
  await tick();
  const edited = calls.find((c) => c[0] === "PATCH" && c[1].indexOf("/about/questions/" + Q1) !== -1 && c[2].prompt);
  ok(edited && edited[2].prompt === "Where does home still show up?", "prompt edit is sent with no deploy");
  await act(async () => { button("Down").click(); });
  await tick();
  const moved = calls.find((c) => c[0] === "POST" && c[1].indexOf("/about/questions/reorder") !== -1);
  ok(moved && moved[2].ids[0] === Q2 && moved[2].ids[1] === Q1, "move down reorders the questions");
  await act(async () => { button("Archive").click(); });
  await tick();
  const archived = calls.find((c) => c[0] === "PATCH" && c[2] && c[2].archived === true);
  ok(archived && archived[1].indexOf(Q1) !== -1, "archive is a data change");

  blobs.length = 0;
  await act(async () => { button("Export Markdown").click(); });
  await act(async () => { button("Export JSON").click(); });
  const markdown = await blobs[0].text();
  const json = JSON.parse(await blobs[1].text());
  ok(markdown.indexOf("## Food and drink") !== -1 && markdown.indexOf("### Describe a perfect meal.") !== -1,
    "markdown export has the section and question");
  ok(markdown.indexOf("Pasta at the kitchen table.") !== -1, "markdown export has the answer");
  ok(markdown.indexOf("*Home cooking.*") !== -1, "markdown export has the hint in italics");
  ok(markdown.indexOf("An old question") === -1, "archived questions stay out of the default export");
  ok(json.questions.length === 1 && json.answers.length === 1, "json export lists the remaining active question and answer");
  ok(json.answers[0].markdown === "Pasta at the kitchen table." && json.answers[0].edited_by === "dashboard",
    "json answer keeps attribution");

  const include = Array.from(document.querySelectorAll("label")).find((l) => /Include archived/.test(l.textContent));
  await act(async () => { include.querySelector("input").click(); });
  blobs.length = 0;
  await act(async () => { button("Export JSON").click(); });
  const withArchived = JSON.parse(await blobs[0].text());
  ok(withArchived.questions.some((q) => q.archived && q.prompt === "An old question"), "include archived adds that question");
  ok(withArchived.answers.some((a) => a.markdown === "Kept answer."), "archived answer is still in the export");

  await act(async () => { root.unmount(); });
  if (failures) { console.log(failures + " failure(s)"); process.exit(1); }
  console.log("all passed");
})().catch((e) => { console.error(e); process.exit(1); });
