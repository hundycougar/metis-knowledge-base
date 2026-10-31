/* Component tests: mount the editor with real React in jsdom and drive the
 * TipTap instance the way keystrokes do (input rules via handleTextInput,
 * keyboard shortcuts via keyboardShortcut). Covers hydration, change
 * reporting, undo, nested lists, cross-block delete, tables, todos, slash
 * menu and source mode. */
"use strict";
const path = require("path"), fs = require("fs");
const { JSDOM } = require(path.join(process.env.HOME, ".hermes/hermes-agent/node_modules/jsdom"));

const dom = new JSDOM("<!doctype html><html><body><div id='root'></div></body></html>", {
  url: "http://localhost/", pretendToBeVisual: true,
});
// The bundle evaluates in node's global scope; expose the DOM it needs.
global.window = dom.window;
for (const k of ["document", "Node", "Element", "HTMLElement", "MutationObserver", "getComputedStyle", "DOMParser",
                 "requestAnimationFrame", "cancelAnimationFrame", "Event", "KeyboardEvent", "MouseEvent"]) {
  global[k] = typeof dom.window[k] === "function" && /^[a-z]/.test(k) ? dom.window[k].bind(dom.window) : dom.window[k];
}
try { global.navigator = dom.window.navigator; } catch (x) { /* node >=21 has its own */ }
global.IS_REACT_ACT_ENVIRONMENT = true;
dom.window.confirm = () => true;
// jsdom has no layout; ProseMirror asks for rects when scrolling and positioning.
const rect = () => ({ left: 0, right: 0, top: 0, bottom: 0, width: 0, height: 0, x: 0, y: 0 });
dom.window.Range.prototype.getClientRects = () => [];
dom.window.Range.prototype.getBoundingClientRect = rect;
dom.window.Element.prototype.getClientRects = () => [];
dom.window.Element.prototype.scrollIntoView = () => {};
dom.window.document.elementFromPoint = () => null;

const React = require(path.join(process.env.HOME, ".hermes/hermes-agent/node_modules/react"));
const { createRoot } = require(path.join(process.env.HOME, ".hermes/hermes-agent/node_modules/react-dom/client"));
const { act } = React;

dom.window.eval(fs.readFileSync(path.join(__dirname, "editor.js"), "utf8"));
const E = dom.window.__METIS_EDITOR__;

let failures = 0;
function ok(cond, name) {
  if (cond) console.log("ok   " + name);
  else { failures++; console.log("FAIL " + name); }
}

let saved = "";
let changes = 0;
let current = "# Meeting notes\n\nIntro paragraph.\n\n- alpha\n- beta\n\n| K | V |\n| --- | --- |\n| a | 1 |\n";
const Editor = E.createEditor(React);
const container = document.getElementById("root");
const root = createRoot(container);

let mountKey = 0;
function mount(md) {
  if (md !== undefined) current = md;
  saved = "";
  changes = 0;
  act(() => {
    root.render(React.createElement(Editor, {
      key: ++mountKey,
      getValue: () => current,
      onChange: (m) => { saved = m; changes++; },
      uploadImage: () => Promise.resolve({ url: "/api/plugins/personal-assistant/image/t.png" }),
    }));
  });
  const pm = container.querySelector(".ProseMirror");
  return pm && pm.editor;
}
function type(ed, text) {
  for (const ch of text) {
    act(() => {
      const view = ed.view;
      const { from, to } = view.state.selection;
      const handled = view.someProp("handleTextInput", (f) => f(view, from, to, ch, () => view.state.tr.insertText(ch, from, to)));
      if (!handled) view.dispatch(view.state.tr.insertText(ch, from, to));
    });
  }
}
function key(ed, k) { act(() => { ed.commands.keyboardShortcut(k); }); }
function cmd(ed, fn) { act(() => { fn(ed.chain().focus()).run(); }); }
function button(label) {
  const b = Array.from(container.querySelectorAll(".me-tb")).find((x) => x.textContent === label);
  act(() => { b.dispatchEvent(new dom.window.MouseEvent("mousedown", { bubbles: true, cancelable: true })); });
}

// ---- hydration
let ed = mount();
ok(!!ed, "editor mounts a TipTap instance");
ok(!!container.querySelector(".me-editor h1"), "heading renders");
ok(container.querySelectorAll(".me-editor ul li").length === 2, "bullet list has 2 items");
ok(!!container.querySelector(".me-editor table"), "table renders as grid");

// ---- focus + blur with no edit must not report a change (it would mark the note dirty)
act(() => { ed.commands.focus(); ed.commands.blur(); });
ok(changes === 0, "focus/blur without edits does not fire onChange");

// ---- typing: input rule "# " makes a heading and reports markdown
ed = mount("Intro\n");
cmd(ed, (c) => c.setTextSelection(ed.state.doc.content.size - 1).splitBlock());
type(ed, "## Plan");
ok(saved === "Intro\n\n## Plan\n", "input rule '## ' -> heading2: " + JSON.stringify(saved));

// ---- undo / redo
key(ed, "Mod-z");
ok(saved.indexOf("## Plan") < 0, "Ctrl+Z undoes typing: " + JSON.stringify(saved));
key(ed, "Mod-Shift-z");
ok(saved.indexOf("## Plan") >= 0, "Ctrl+Shift+Z redoes: " + JSON.stringify(saved));

// ---- lists: "- " rule, Enter splits, Tab nests, Shift+Tab un-nests, Enter on empty exits
ed = mount("");
type(ed, "- one");
key(ed, "Enter");
type(ed, "two");
ok(saved === "- one\n- two\n", "'- ' rule + Enter makes two items: " + JSON.stringify(saved));
key(ed, "Tab");
ok(saved === "- one\n  - two\n", "Tab nests item: " + JSON.stringify(saved));
key(ed, "Shift-Tab");
ok(saved === "- one\n- two\n", "Shift+Tab un-nests: " + JSON.stringify(saved));
key(ed, "Enter");
key(ed, "Enter");
type(ed, "after");
ok(saved === "- one\n- two\n\nafter\n", "Enter on empty item leaves the list: " + JSON.stringify(saved));

ed = mount("");
type(ed, "1. first");
key(ed, "Enter");
type(ed, "second");
ok(saved === "1. first\n2. second\n", "numbered list numbers run: " + JSON.stringify(saved));

// Backspace at the start of a list item turns it back into a paragraph
ed = mount("- only\n");
cmd(ed, (c) => c.setTextSelection(3));
key(ed, "Backspace");
ok(saved === "only\n", "Backspace at item start lifts out of list: " + JSON.stringify(saved));

// ---- one document: a selection across paragraphs deletes and joins
ed = mount("First sentence here.\n\nSecond paragraph text.\n");
act(() => {
  const doc = ed.state.doc;
  ed.commands.setTextSelection({ from: 7, to: doc.content.size - 6 });
  ed.commands.deleteSelection();
});
ok(saved === "First text.\n", "cross-paragraph selection deletes and joins: " + JSON.stringify(saved));

// ---- to-do: checkbox toggles serialization
ed = mount("- [ ] task one\n");
const cb = container.querySelector('.me-editor input[type="checkbox"]');
ok(!!cb, "todo renders checkbox");
act(() => { cb.click(); });
ok(saved === "- [x] task one\n", "checkbox click -> [x]: " + JSON.stringify(saved));

// ---- tables: toolbar tools appear inside a table and add a row
ed = mount("intro\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n");
act(() => { ed.commands.focus(); ed.commands.setTextSelection(2); });
ok(!container.querySelector('.me-tb[title="Add row below"]'), "table tools hidden outside table");
act(() => { ed.commands.setTextSelection(12); });
ok(!!container.querySelector('.me-tb[title="Add row below"]'), "table tools shown inside table");
act(() => { container.querySelector('.me-tb[title="Add row below"]').dispatchEvent(new dom.window.MouseEvent("mousedown", { bubbles: true, cancelable: true })); });
ok((saved.match(/^\|/gm) || []).length === 4, "add row -> 4 table lines: " + JSON.stringify(saved));

// ---- toolbar buttons and active state
ed = mount("word\n");
act(() => { ed.commands.focus(); ed.commands.setTextSelection({ from: 1, to: 5 }); });
button("B");
ok(saved === "**word**\n", "B button bolds selection: " + JSON.stringify(saved));
ok(container.querySelector('.me-tb[title="Bold (Ctrl+B)"]').getAttribute("data-active") === "true", "B shows active");
button("• List");
ok(saved === "- **word**\n", "list button converts block: " + JSON.stringify(saved));
ok(container.querySelector('.me-tb[title^="Undo"]').disabled === false, "undo button enabled after edits");

// ---- multi-line plain-text paste is parsed as markdown
ed = mount("");
act(() => {
  const ev = new dom.window.Event("paste", { bubbles: true, cancelable: true });
  ev.clipboardData = { items: [], getData: (t) => (t === "text/plain" ? "## Pasted\n\n- a\n- b" : "") };
  ed.view.dom.dispatchEvent(ev);
});
ok(saved === "## Pasted\n\n- a\n- b\n", "markdown paste becomes blocks: " + JSON.stringify(saved));

// ---- a note the rich editor would alter opens as source, and opening reports no change
mount("<details>\n<summary>More</summary>\nhidden body\n</details>\n");
const raw = container.querySelector("textarea");
ok(!!raw && /<details>/.test(raw.value), "raw-HTML note opens in source mode");
ok(changes === 0, "opening it reports no change");
ok(/formatting the rich editor would change/.test(container.textContent), "source-mode notice shown");
button("Rich editor (converts formatting)");
ok(!!container.querySelector(".ProseMirror"), "owner can still switch to the rich editor");

// ---- markdown source mode toggle
mount("## Edit me\n");
button("Markdown source");
const ta = container.querySelector("textarea");
ok(!!ta && ta.value === "## Edit me\n", "source mode shows raw markdown textarea");
const setter = Object.getOwnPropertyDescriptor(dom.window.HTMLTextAreaElement.prototype, "value").set;
act(() => {
  setter.call(ta, "## Edited\n\n- new item\n");
  ta.dispatchEvent(new dom.window.Event("input", { bubbles: true }));
});
ok(saved === "## Edited\n\n- new item\n", "source edits report onChange");
button("Back to editor");
ok(!!container.querySelector(".me-editor ul li"), "write mode re-hydrates after source edit");

(async () => {
// ---- slash menu opens on "/", filters, applies
ed = mount("");
type(ed, "/tab");
await act(async () => {}); // suggestion items resolve asynchronously
const menu = document.querySelector(".me-slash");
ok(!!menu, "slash menu opens");
if (menu) {
  const items = menu.querySelectorAll(".me-slash-item");
  ok(items.length === 1 && items[0].textContent.indexOf("Table") >= 0, "filter 'tab' matches Table only");
  // a real keydown (the browser path); keyboardShortcut() would nest the menu's command in its own
  act(() => { ed.view.dom.dispatchEvent(new dom.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true })); });
  await act(async () => {});
  ok(!!container.querySelector(".me-editor table"), "Enter applies Table");
  ok(saved.indexOf("/tab") < 0 && /^\|/.test(saved), "slash text removed, table saved: " + JSON.stringify(saved.slice(0, 40)));
  ok(!document.querySelector(".me-slash"), "slash menu closes");
}

act(() => { root.unmount(); });
if (failures) { console.log("\n" + failures + " FAILURE(S)"); process.exit(1); }
console.log("\nall component tests passed");
})();
