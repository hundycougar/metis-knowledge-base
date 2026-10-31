/* Round-trip tests for the Metis editor's markdown contract (markdown ->
 * TipTap document -> markdown). Run: node test-editor.js (from the plugin
 * dist/ dir; resolves jsdom from ~/.hermes/hermes-agent/node_modules, where
 * the dashboard dev deps live).
 */
"use strict";

const path = require("path");
const fs = require("fs");
const { JSDOM } = require(path.join(process.env.HOME, ".hermes/hermes-agent/node_modules/jsdom"));

const dom = new JSDOM("<!doctype html><html><body></body></html>", { url: "http://localhost/" });
// The bundle evaluates in node's global scope; expose the DOM it needs.
for (const k of ["window", "document", "Node", "Element", "HTMLElement", "MutationObserver", "getComputedStyle", "DOMParser"]) {
  global[k] = k === "window" ? dom.window : dom.window[k];
}
dom.window.eval(fs.readFileSync(path.join(__dirname, "editor.js"), "utf8"));
const T = dom.window.__METIS_EDITOR__._test;

let failures = 0;
function eq(name, got, want) {
  if (String(got).trim() !== String(want).trim()) {
    failures++;
    console.log(`FAIL ${name}\n  got:  ${JSON.stringify(got)}\n  want: ${JSON.stringify(want)}`);
  } else console.log(`ok   ${name}`);
}
// Content survives and the output is a fixed point (re-opening a saved note
// changes nothing, so opening never marks it dirty).
function check(name, md, want) {
  const once = T.roundTrip(md);
  const twice = T.roundTrip(once);
  eq("stable: " + name, twice, once);
  if (want !== undefined) eq("exact: " + name, once, want);
  return once;
}

const samples = {
  paragraphs: "First para.\n\nSecond para with more text.",
  headings: "# One\n\n## Two\n\n### Three",
  inline: "Some **bold**, some *italic*, some `code`, a [link](https://x.dev) and ~~strike~~.",
  bullets: "- alpha\n- beta\n- gamma",
  nested_bullets: "- alpha\n  - child\n    - grandchild\n- beta",
  numbered: "1. one\n2. two\n3. three",
  nested_numbered: "1. one\n   1. sub\n2. two",
  todos: "- [x] done thing\n- [ ] open thing",
  code: "```python\ndef f(x):\n    return x + 1\n```",
  code_nolang: "```\nplain snippet\n```",
  code_blank_line: "```\na\n\nb\n```",
  pipe_in_code: "```sh\nls | grep x\n```",
  table: "| Name | Qty |\n| --- | --- |\n| Apple | 3 |\n| Pear | 7 |",
  image: "![my alt](/api/plugins/personal-assistant/image/abc.png)",
  hr: "before\n\n---\n\nafter",
};
for (const [name, md] of Object.entries(samples)) {
  check(name, md, md);
}

check("quote", "> quoted text here\n> continues");
check("mixed", "# Notes\n\nIntro text.\n\n- item one\n- item two\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\n> aside\n\n```js\nconsole.log(1)\n```\n\n![pic](/img/x.png)\n\n---\n\n- [ ] follow up");
check("legacy star bullets", "* a\n* b", "- a\n- b");

const t = check("table cells", samples.table);
eq("table keeps cells", ["Name", "Qty", "Apple", "3", "Pear", "7"].every((c) => t.includes(c)), true);
eq("table has separator", /\|\s*-{3,}\s*\|/.test(t), true);
const tp = check("escaped pipe in table cell", "| A | B |\n| --- | --- |\n| x \\| y | 2 |");
eq("escaped pipe cell value", tp.includes("x \\| y"), true);

const mixed = T.roundTrip("Para\n\n\n\n| A |\n| --- |\n| 1 |\n\n\n\nend");
eq("no runs of blank lines", /\n\n\n/.test(mixed), false);
eq("tidy drops empty-paragraph &nbsp;", T.tidy("a\n\n&nbsp;\n\nb\n"), "a\n\nb\n");
eq("tidy keeps &nbsp; inside code", T.tidy("```\n&nbsp;\n```\n"), "```\n&nbsp;\n```\n");
eq("tidy keeps blank lines inside code", T.tidy("```\na\n\n\n\nb\n```\n"), "```\na\n\n\n\nb\n```\n");

// literal punctuation stays readable for agents and stable across saves
check("ampersand", "Tom & Jerry", "Tom & Jerry");
check("comparison", "x < y > z and a<3", "x < y > z and a<3");
check("escaped tag-like text stays text", "Angle \\<b> here", "Angle \\<b> here");
check("raw html in source becomes markdown", "Angle <b>tags</b> here", "Angle **tags** here");
check("entity in source decodes", "write &amp; this", "write & this");
check("entity-like text is protected", "write &amp;amp; literally", "write &amp;amp; literally");
check("snake_case stays bare", "call foo_bar_baz now", "call foo_bar_baz now");
check("emphasis chars escaped", "2\\*3 and \\_x\\_ and \\[y\\]", "2\\*3 and \\_x\\_ and [y]");

check("bracketed link text", "- [[Quicksight SSO | Deloitte] – March 23, 2026](../notes/Q.md)", "- [[Quicksight SSO | Deloitte] – March 23, 2026](../notes/Q.md)");
check("brackets in prose", "Owner [TBD] for now", "Owner [TBD] for now");
check("bracket that could form a link stays escaped", "a \\[b\\](c) d", "a \\[b\\](c) d");
check("bare url and email stay bare", "see https://x.com/a_b?q=1 or mail me@x.com", "see https://x.com/a_b?q=1 or mail me@x.com");
check("labelled link", "[docs](https://d.dev)", "[docs](https://d.dev)");
check("empty list item is stable", "- a\n-\n- b");
check("heading trailing space trimmed", "### Husband ", "### Husband");
check("single tilde", "cost ~$1M", "cost ~$1M");
check("tildes that cannot strike", "from ~$500 to ~$7,000/month", "from ~$500 to ~$7,000/month");
check("brackets around an autolinked email", "# [Daily Status | me@x.com] – July 1", "# [Daily Status | me@x.com] – July 1");
check("bracketed speaker in bold", "- [ ] **[Speaker 3]:** follow up", "- [ ] **[Speaker 3]:** follow up");
check("brackets then space-paren", "- [Other Speakers] (incl. C)", "- [Other Speakers] (incl. C)");
check("bracket in code span untouched", "use `a\\[0]` here", "use `a\\[0]` here");
check("strike", "~~gone~~", "~~gone~~");
check("backslash hard break", "**Priority:** A9\\\n**Status:** open", "**Priority:** A9\\\n**Status:** open");
check("table with long cell is compact", "| A | B |\n| --- | :---: |\n| " + "x".repeat(80) + " | y |", "| A | B |\n| --- | :---: |\n| " + "x".repeat(80) + " | y |");

// notes the rich editor would alter open as markdown source instead
eq("unsafe: raw html table", T.richUnsafe("<table>\n<tr><td>a cell</td></tr>\n</table>"), true);
eq("unsafe: details block", T.richUnsafe("<details>\n<summary>More</summary>\nbody\n</details>"), true);
eq("unsafe: mention anchor", T.richUnsafe('Prev: <a data-mention-id="f1cf2b40-e476">note</a>'), true);
eq("unsafe: front matter", T.richUnsafe("---\ntype: concept\ntitle: X\n---\n\nBody"), true);
eq("unsafe: empty-text link", T.richUnsafe("- [](../notes/Thing.md)"), true);
eq("safe: entities only", T.richUnsafe("Mission &amp; Values"), false);
eq("safe: ordinary note", T.richUnsafe("# Notes\n\n- a\n  - b\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\nsee https://x.com"), false);

// raw html must not become live markup
const evil = T.roundTrip('<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>');
console.log("info evil-serializes-as:", JSON.stringify(evil).slice(0, 100));
eq("no script tag survives", /<script/i.test(evil), false);

for (const deg of ["", "\n\n", "   ", "- ", "# ", "| a |\n|-|\n"]) check("degenerate " + JSON.stringify(deg), deg);
eq("empty stays empty", T.roundTrip(""), "");

if (failures) {
  console.log(`\n${failures} FAILURE(S)`);
  process.exit(1);
}
console.log("\nall editor core tests passed");
