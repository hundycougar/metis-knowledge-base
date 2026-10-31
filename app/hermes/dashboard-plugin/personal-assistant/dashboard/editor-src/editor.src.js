/* Metis knowledge editor: TipTap (ProseMirror) over one continuous document.
 *
 * Source of dist/editor.js; build with `npm run build` in this directory.
 * Loads as a plain <script>; exposes window.__METIS_EDITOR__.createEditor(React).
 * Markdown is the storage contract: the editor hydrates from markdown on open
 * and serializes back to markdown on every change, so the DB stays
 * agent-readable (content_markdown) and the MCP knowledge tools keep working.
 *
 * One ProseMirror document gives real selection across blocks, undo/redo,
 * nested lists (Tab / Shift+Tab) and markdown input rules ("# ", "- ", "1. ",
 * "[ ] ", "> ", "```").
 */
import { Editor, Extension } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import { Markdown, MarkdownManager } from "@tiptap/markdown";
import { TableKit } from "@tiptap/extension-table";
import { TaskList, TaskItem } from "@tiptap/extension-list";
import Image from "@tiptap/extension-image";
import HardBreak from "@tiptap/extension-hard-break";
import { Placeholder } from "@tiptap/extensions";
import Suggestion from "@tiptap/suggestion";

var STYLE = [
  ".me-root{display:flex;flex-direction:column;gap:.5rem}",
  ".me-toolbar{display:flex;align-items:center;gap:.15rem;flex-wrap:wrap;opacity:.8;position:sticky;top:0;z-index:5}",
  ".me-toolbar:hover{opacity:1}",
  ".me-tb{border:0;background:none;color:inherit;font:inherit;cursor:pointer;border-radius:.4rem;",
  "padding:.2rem .45rem;font-size:.8rem;line-height:1.4}",
  ".me-tb:hover{background:rgba(127,127,127,.16)}",
  ".me-tb[data-active=true]{background:rgba(139,147,255,.25)}",
  ".me-tb:disabled{opacity:.35;cursor:default;background:none}",
  ".me-tb-sep{width:1px;height:1.1rem;background:currentColor;opacity:.18;margin:0 .3rem}",
  ".me-editor .ProseMirror{outline:none;font-size:.95rem;line-height:1.75;min-height:20rem;cursor:text;padding:.1rem 0}",
  ".me-editor .ProseMirror>*{margin:.15rem 0}",
  ".me-editor h1{font-size:1.5rem;font-weight:680;letter-spacing:-.02em;line-height:1.3;margin:.7rem 0 .1rem}",
  ".me-editor h2{font-size:1.22rem;font-weight:650;letter-spacing:-.015em;line-height:1.35;margin:.65rem 0 .1rem}",
  ".me-editor h3{font-size:1.05rem;font-weight:620;line-height:1.4;margin:.5rem 0 .05rem}",
  ".me-editor p{margin:.05rem 0}",
  ".me-editor blockquote{border-left:2.5px solid rgba(170,182,255,.6);margin:.25rem 0;padding:.05rem .8rem;opacity:.85;font-style:italic}",
  ".me-editor ul,.me-editor ol{margin:.15rem 0 .2rem;padding-inline-start:1.6rem}",
  ".me-editor ul{list-style-type:disc}.me-editor ul ul{list-style-type:circle}.me-editor ul ul ul{list-style-type:square}",
  ".me-editor ol{list-style-type:decimal}.me-editor ol ol{list-style-type:lower-alpha}.me-editor ol ol ol{list-style-type:lower-roman}",
  ".me-editor li{margin:.08rem 0}.me-editor li>p{margin:0}",
  ".me-editor ul[data-type=taskList]{list-style:none;padding-inline-start:.2rem}",
  ".me-editor ul[data-type=taskList] li{display:flex;align-items:flex-start;gap:.5rem}",
  ".me-editor ul[data-type=taskList] li>label{flex:0 0 auto;user-select:none}",
  ".me-editor ul[data-type=taskList] li>div{flex:1}",
  ".me-editor ul[data-type=taskList] input[type=checkbox]{margin-top:.42rem;accent-color:#8b93ff;cursor:pointer}",
  ".me-editor ul[data-type=taskList] li[data-checked=true]>div{opacity:.55;text-decoration:line-through}",
  ".me-editor code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.86em;background:rgba(127,127,127,.15);border-radius:.3rem;padding:.05rem .3rem}",
  ".me-editor pre{margin:.4rem 0;border-radius:.55rem;background:rgba(127,127,127,.12);padding:.55rem .8rem;overflow-x:auto}",
  ".me-editor pre code{background:none;padding:0;font-size:.84rem;line-height:1.6;tab-size:2}",
  ".me-editor hr{border:0;border-top:1px solid currentColor;opacity:.2;margin:.8rem 0}",
  ".me-editor hr.ProseMirror-selectednode{opacity:.6}",
  ".me-editor a{color:#8b93ff;text-decoration:underline;cursor:pointer}",
  ".me-editor .tableWrapper{overflow-x:auto;margin:.4rem 0}",
  ".me-editor table{border-collapse:collapse;width:100%;font-size:.9rem;table-layout:fixed}",
  ".me-editor th,.me-editor td{border:1px solid rgba(127,127,127,.35);padding:.35rem .6rem;text-align:left;vertical-align:top;min-width:5rem;position:relative}",
  ".me-editor th{font-weight:640;background:rgba(127,127,127,.09)}",
  ".me-editor th p,.me-editor td p{margin:0}",
  ".me-editor .selectedCell{background:rgba(170,182,255,.18)}",
  ".me-editor img{max-width:100%;border-radius:.55rem;display:block;margin:.45rem 0}",
  ".me-editor img.ProseMirror-selectednode{outline:2px solid rgba(139,147,255,.8)}",
  ".me-editor p.is-editor-empty:first-child::before{content:attr(data-placeholder);float:left;height:0;pointer-events:none;opacity:.4}",
  ".me-dragover{outline:2px dashed rgba(139,147,255,.7);outline-offset:4px;border-radius:.5rem}",
  ".me-slash{position:fixed;z-index:60;min-width:16rem;max-height:18rem;overflow-y:auto;border-radius:.7rem;",
  "border:1px solid rgba(127,127,127,.3);background:#232329;box-shadow:0 12px 32px rgba(0,0,0,.45);padding:.3rem}",
  ".me-slash-item{display:flex;align-items:center;gap:.6rem;padding:.4rem .55rem;border-radius:.45rem;cursor:pointer;color:#dcdce4}",
  ".me-slash-item[data-active=true]{background:rgba(139,147,255,.25)}",
  ".me-slash-key{width:2.1rem;text-align:center;opacity:.85;font-size:.95rem}",
  ".me-slash-name{font-size:.86rem;font-weight:560}",
  ".me-slash-hint{font-size:.72rem;opacity:.55;margin-left:auto}",
  ".me-slash-empty{padding:.5rem;font-size:.8rem;opacity:.5;margin:0}",
  "@media (prefers-color-scheme:light){.me-slash{background:#fff;border-color:#ddd;box-shadow:0 12px 32px rgba(0,0,0,.18)}.me-slash-item{color:#222}.me-slash-item[data-active=true]{background:rgba(90,100,240,.14)}}",
  ".me-status{font-size:.75rem;opacity:.6;min-height:1em;margin:0}",
].join("");

function injectStyle() {
  if (typeof document === "undefined") return;
  if (document.getElementById("metis-editor-style")) return;
  var s = document.createElement("style");
  s.id = "metis-editor-style";
  s.textContent = STYLE;
  document.head.appendChild(s);
}

// --------------------------------------------------------------- markdown

// The stock serializer escapes every markdown-significant character and
// HTML-encodes all text ("A & B" -> "A &amp; B", "[x]" -> "\[x\]"), which
// rewrites most notes on first edit and is noise for agents reading
// content_markdown. Escape only what would re-parse differently.
function escapeMarkdown(text) {
  // "~" only matters when it would pair up into strikethrough (GFM/marked).
  var strike = /(~~?)(?=[^\s~])(?:\\.|[^\\])*?(?:\\.|[^\s~\\])\1(?=[^~]|$)/.test(text);
  return text.replace(/[\\`*[\]~_]/g, function (c, i) {
    if (c === "~" && !strike) return c;
    // snake_case cannot start emphasis
    if (c === "_" && /[A-Za-z0-9]/.test(text[i - 1] || "") && /[A-Za-z0-9]/.test(text[i + 1] || "")) return c;
    return "\\" + c;
  });
}

// Brackets are escaped per text fragment above; a whole line can show they
// are inert (balanced, no link/reference/task syntax), so unescape them there.
var LINKISH = /\][(\[]/g;
function bracketsBalanced(text) {
  var depth = 0;
  for (var i = 0; i < text.length; i++) {
    if (text[i] === "[") depth++;
    else if (text[i] === "]" && --depth < 0) return false;
  }
  return depth === 0;
}
function unescapeBrackets(line) {
  var segs = line.split(/(`+[^`]*`+)/);
  var cand = segs.map(function (seg, i) { return i % 2 ? seg : seg.replace(/\\([\[\]])/g, "$1"); }).join("");
  if (cand === line || !bracketsBalanced(cand.replace(/`+[^`]*`+/g, ""))) return line;
  // unescaping must not create link, reference or task syntax
  var inert = line.replace(/\\[\[\]]/g, "");
  if ((cand.match(LINKISH) || []).length !== (inert.match(LINKISH) || []).length) return line;
  if (/^\s*\[[^\]]*\]:/.test(cand) && !/^\s*\[[^\]]*\]:/.test(inert)) return line;
  var TASK = /^\s*(?:[-*+]|\d+[.)])\s+\[[ xX]?\](\s|$)/;
  if (TASK.test(cand) && !TASK.test(inert)) return line;
  return cand;
}

MarkdownManager.prototype.encodeTextForMarkdown = function (text, node, parentNode) {
  var codeTypes = this.codeTypes;
  var inCode = (parentNode && codeTypes.has(parentNode.type)) ||
    (node.marks || []).some(function (m) { return codeTypes.has(typeof m === "string" ? m : m.type); });
  if (inCode) return text;
  return escapeMarkdown(text)
    .replace(/&(?=#?[A-Za-z0-9]+;)/g, "&amp;")
    .replace(/<(?=[A-Za-z\/!?])/g, "\\<");
};

// Backslash hard breaks survive editors that strip trailing spaces.
var MetisHardBreak = HardBreak.extend({ renderMarkdown: function () { return "\\\n"; } });

// The serializer pads table columns to equal width, leaves trailing spaces
// (hard breaks are written as "\\" instead), writes empty paragraphs as "&nbsp;", leaves extra blank lines and spells bare URLs/emails (GFM
// autolinks) as "[x](x)"; tidy those outside fenced code.
function tidyTableLine(line) {
  if (/^\|(\s*:?-+:?\s*\|)+\s*$/.test(line)) {
    return line.replace(/\|\s*(:?)-+(:?)\s*(?=\|)/g, function (_, l, r) { return "| " + l + "---" + r + " "; });
  }
  return line.replace(/ {2,}\|/g, " |").replace(/\| {2,}/g, "| ");
}

function tidy(md) {
  var parts = String(md).split(/(^(?:```|~~~)[^\n]*\n[\s\S]*?^(?:```|~~~)[ \t]*$)/m);
  for (var i = 0; i < parts.length; i += 2) {
    parts[i] = parts[i].replace(/[ \t]+$/gm, "").replace(/^&nbsp;$/gm, "").replace(/^.*\\[\[\]].*$/gm, unescapeBrackets).replace(/^\|.*\|[ \t]*$/gm, tidyTableLine).replace(/\n{3,}/g, "\n\n")
      .replace(/\[((?:https?:\/\/|www\.)[^\]\s]+)\]\(\1\)/g, "$1")
      .replace(/\[([^\]\s@]+@[^\]\s]+)\]\(mailto:\1\)/g, "$1");
  }
  var out = parts.join("").replace(/^\n+/, "").replace(/\s+$/, "");
  return out ? out + "\n" : "";
}

// Notes the rich editor cannot represent faithfully (raw HTML from the Mem
// import, YAML front matter, empty-text links...) open in source mode, so
// editing them never silently drops content.
function contentWords(md) {
  return String(md).replace(/&(amp|lt|gt|quot|apos|nbsp|#\d+);/g, " ").match(/[A-Za-z0-9]{3,}/g) || [];
}
function richUnsafe(md) {
  if (/^---[ \t]*\n[\s\S]*?\n---[ \t]*(\n|$)/.test(md || "")) return true;
  var kept = {};
  contentWords(roundTrip(md)).forEach(function (w) { kept[w] = true; });
  return contentWords(md).some(function (w) { return !kept[w]; });
}

function getMd(editor) { return tidy(editor.getMarkdown()); }

// --------------------------------------------------------------- slash menu

var SLASH_ITEMS = [
  { id: "paragraph", name: "Text", key: "T", hint: "Plain paragraph", match: "text paragraph plain body" },
  { id: "heading1", name: "Heading 1", key: "H1", hint: "Large section title", match: "heading h1 title big" },
  { id: "heading2", name: "Heading 2", key: "H2", hint: "Medium section title", match: "heading h2 subtitle" },
  { id: "heading3", name: "Heading 3", key: "H3", hint: "Small section title", match: "heading h3 small" },
  { id: "bullets", name: "Bulleted list", key: "•", hint: "Unordered list", match: "bullet unordered list ul" },
  { id: "numbered", name: "Numbered list", key: "1.", hint: "Ordered list", match: "number ordered list ol numbered" },
  { id: "todo", name: "To-do", key: "☑", hint: "Checkbox task", match: "todo task checkbox" },
  { id: "quote", name: "Quote", key: "❝", hint: "Blockquote", match: "quote blockquote citation" },
  { id: "code", name: "Code block", key: "</>", hint: "Monospace snippet", match: "code snippet pre block" },
  { id: "table", name: "Table", key: "▦", hint: "Grid of cells", match: "table grid cells" },
  { id: "image", name: "Image", key: "▣", hint: "Upload an image", match: "image picture photo upload" },
  { id: "hr", name: "Divider", key: "—", hint: "Horizontal rule", match: "divider hr rule line horizontal" },
];

// Block commands shared by the toolbar and the slash menu. `chain` already
// has focus() (and, from the slash menu, the "/query" deleted).
function applyBlock(chain, id, pickImage) {
  switch (id) {
    case "paragraph": return chain.setParagraph().run();
    case "heading1": return chain.toggleHeading({ level: 1 }).run();
    case "heading2": return chain.toggleHeading({ level: 2 }).run();
    case "heading3": return chain.toggleHeading({ level: 3 }).run();
    case "bullets": return chain.toggleBulletList().run();
    case "numbered": return chain.toggleOrderedList().run();
    case "todo": return chain.toggleTaskList().run();
    case "quote": return chain.toggleBlockquote().run();
    case "code": return chain.toggleCodeBlock().run();
    case "table": return chain.insertTable({ rows: 3, cols: 2, withHeaderRow: true }).run();
    case "hr": return chain.setHorizontalRule().run();
    case "image": chain.run(); return pickImage();
  }
}

function slashRenderer() {
  var el = null, state = null;
  function draw() {
    if (!el || !state) return;
    el.innerHTML = "";
    if (!state.items.length) {
      var empty = document.createElement("p");
      empty.className = "me-slash-empty";
      empty.textContent = "No matching block";
      el.appendChild(empty);
    }
    state.items.forEach(function (it, i) {
      var row = document.createElement("div");
      row.className = "me-slash-item";
      row.setAttribute("data-active", String(i === state.index));
      [["me-slash-key", it.key], ["me-slash-name", it.name], ["me-slash-hint", it.hint]].forEach(function (p) {
        var s = document.createElement("span");
        s.className = p[0];
        s.textContent = p[1];
        row.appendChild(s);
      });
      row.addEventListener("mousedown", function (e) { e.preventDefault(); state.command(it); });
      row.addEventListener("mouseenter", function () { state.index = i; draw(); });
      el.appendChild(row);
    });
    var rect = state.clientRect && state.clientRect();
    if (rect) {
      el.style.left = Math.max(8, Math.min(rect.left, (window.innerWidth || 1200) - 280)) + "px";
      // below the caret, or above it when there is no room below
      var below = rect.bottom + 6, height = el.offsetHeight || 0;
      el.style.top = (below + height > (window.innerHeight || 800) - 8 ? Math.max(8, rect.top - height - 6) : below) + "px";
    }
  }
  return {
    onStart: function (props) {
      state = { items: props.items, command: props.command, clientRect: props.clientRect, index: 0 };
      el = document.createElement("div");
      el.className = "me-slash";
      el.addEventListener("mousedown", function (e) { e.preventDefault(); });
      document.body.appendChild(el);
      draw();
    },
    onUpdate: function (props) {
      state.items = props.items;
      state.command = props.command;
      state.clientRect = props.clientRect;
      state.index = Math.min(state.index, Math.max(0, props.items.length - 1));
      draw();
    },
    onKeyDown: function (props) {
      var k = props.event.key;
      if (k === "ArrowDown") { state.index = Math.min(state.index + 1, Math.max(0, state.items.length - 1)); draw(); return true; }
      if (k === "ArrowUp") { state.index = Math.max(0, state.index - 1); draw(); return true; }
      if (k === "Enter") { if (state.items.length) state.command(state.items[state.index]); return true; }
      return k === "Escape";
    },
    onExit: function () {
      if (el && el.parentNode) el.parentNode.removeChild(el);
      el = null;
      state = null;
    },
  };
}

function SlashCommands(pickImageRef) {
  return Extension.create({
    name: "slashCommands",
    addProseMirrorPlugins: function () {
      return [Suggestion({
        editor: this.editor,
        char: "/",
        allowSpaces: false,
        items: function (p) {
          var f = p.query.toLowerCase();
          return SLASH_ITEMS.filter(function (it) {
            return !f || it.name.toLowerCase().indexOf(f) >= 0 || it.match.indexOf(f) >= 0;
          });
        },
        command: function (p) {
          applyBlock(p.editor.chain().focus().deleteRange(p.range), p.props.id, function () { pickImageRef.current(); });
        },
        render: slashRenderer,
      })];
    },
  });
}

// --------------------------------------------------------------- editor

function extensions(extra) {
  return [
    // Underline has no markdown form and would be dropped on save.
    StarterKit.configure({
      underline: false,
      link: { openOnClick: false, autolink: true, HTMLAttributes: { target: "_blank", rel: "noreferrer" } },
      hardBreak: false,
      codeBlock: { enableTabIndentation: true, tabSize: 2 },
    }),
    MetisHardBreak,
    Markdown,
    TableKit.configure({ table: { resizable: false } }),
    TaskList,
    TaskItem.configure({ nested: true }),
    Image,
    Placeholder.configure({ placeholder: "Type / for blocks, or just start writing" }),
  ].concat(extra || []);
}

function isMarkdownPaste(text) {
  return /\n/.test(text) || /^!\[[^\]]*\]\([^)\s]+[^)]*\)$/.test(text.trim());
}

function createEditor(React) {
  var h = React.createElement;
  injectStyle();

  /* opts: { getValue, onChange, uploadImage(file) -> Promise<{url}> } */
  return function KnowledgeEditor(opts) {
    var hostRef = React.useRef(null);
    var editorRef = React.useRef(null);
    var optsRef = React.useRef(opts);
    optsRef.current = opts;
    // write | source; notes the rich editor would alter open as source
    var unsafeRef = React.useRef(null);
    if (unsafeRef.current === null) unsafeRef.current = richUnsafe(opts.getValue() || "");
    var modeState = React.useState(unsafeRef.current ? "source" : "write");
    var mode = modeState[0], setMode = modeState[1];
    var sourceState = React.useState(opts.getValue);
    var source = sourceState[0], setSource = sourceState[1];
    var statusState = React.useState("");
    var status = statusState[0], setStatus = statusState[1];
    var tickState = React.useState(0); // re-render toolbar active states
    var setTick = tickState[1];
    var dragState = React.useState(false);
    var dragging = dragState[0], setDragging = dragState[1];
    // Last markdown reported: hydration, blur or no-op transactions must not
    // report a change (that would mark the note dirty).
    var emittedRef = React.useRef(null);
    var pickImageRef = React.useRef(null);

    function flash(m) { setStatus(m); setTimeout(function () { setStatus(""); }, 2500); }

    function insertImageFile(file, pos) {
      setStatus("Uploading image…");
      optsRef.current.uploadImage(file).then(function (r) {
        setStatus("");
        if (!editorRef.current || editorRef.current.isDestroyed) return;
        var alt = (file.name || "image").replace(/\.[^.]+$/, "").replace(/[\[\]]/g, "");
        var chain = editorRef.current.chain().focus();
        if (pos != null) chain = chain.setTextSelection(pos);
        chain.setImage({ src: r.url, alt: alt }).run();
      }).catch(function (x) { flash("Image upload failed: " + x.message); });
    }

    pickImageRef.current = function (pos) {
      var input = document.createElement("input");
      input.type = "file";
      input.accept = "image/*";
      input.onchange = function () { if (input.files && input.files[0]) insertImageFile(input.files[0], pos); };
      input.click();
    };

    function imageFrom(list) {
      for (var i = 0; list && i < list.length; i++) {
        var it = list[i];
        var f = it.getAsFile ? (it.kind === "file" ? it.getAsFile() : null) : it;
        if (f && f.type && f.type.indexOf("image/") === 0) return f;
      }
      return null;
    }

    // Hydrate on entering write mode (mount or back from source).
    React.useEffect(function () {
      if (mode !== "write" || !hostRef.current) return;
      var editor = new Editor({
        element: hostRef.current,
        extensions: extensions([SlashCommands(pickImageRef)]),
        content: source || "",
        contentType: "markdown",
        editorProps: {
          handlePaste: function (view, event) {
            var cd = event.clipboardData;
            var file = cd && imageFrom(cd.items);
            if (file) { insertImageFile(file); return true; }
            var text = cd ? cd.getData("text/plain") : "";
            if (!text || cd.getData("text/html") || editor.isActive("codeBlock")) return false;
            if (!isMarkdownPaste(text)) return false;
            editor.commands.insertContent(text, { contentType: "markdown" });
            return true;
          },
          handleDrop: function (view, event, slice, moved) {
            setDragging(false);
            if (moved) return false;
            var file = event.dataTransfer && imageFrom(event.dataTransfer.files);
            if (!file) return false;
            var at = view.posAtCoords({ left: event.clientX, top: event.clientY });
            insertImageFile(file, at ? at.pos : null);
            return true;
          },
        },
        onUpdate: function () {
          var md = getMd(editor);
          if (md === emittedRef.current) return;
          emittedRef.current = md;
          optsRef.current.onChange(md);
        },
        onTransaction: function () { setTick(function (t) { return t + 1; }); },
      });
      editorRef.current = editor;
      emittedRef.current = getMd(editor);
      setTick(function (t) { return t + 1; });
      return function () { editor.destroy(); editorRef.current = null; };
    }, [mode]);

    var ed = editorRef.current;
    function run(fn) { if (ed) fn(ed.chain().focus()); }
    function active(name, attrs) { return !!(ed && ed.isActive(name, attrs)); }

    function makeLink() {
      if (!ed) return;
      var prev = ed.getAttributes("link").href || "";
      var url = window.prompt("Link URL (https://… or /path); empty removes the link", prev || "https://");
      if (url === null) return;
      if (!url || url === "https://") { ed.chain().focus().extendMarkRange("link").unsetLink().run(); return; }
      if (ed.state.selection.empty && !ed.isActive("link")) {
        var label = window.prompt("Link text", url);
        if (!label) return;
        ed.chain().focus().insertContent({ type: "text", text: label, marks: [{ type: "link", attrs: { href: url } }] }).run();
        return;
      }
      ed.chain().focus().extendMarkRange("link").setLink({ href: url }).run();
    }

    var btn = function (label, onPress, title, isActive, disabled) {
      return h("button", { key: title || label, type: "button", className: "me-tb", title: title || label,
        "data-active": isActive ? "true" : "false", disabled: !!disabled,
        onMouseDown: function (e) { e.preventDefault(); onPress(); } }, label);
    };
    var sep = function (k) { return h("span", { className: "me-tb-sep", key: k }); };
    var block = function (label, id, title, isActive) {
      return btn(label, function () { run(function (c) { applyBlock(c, id, function () { pickImageRef.current(); }); }); }, title, isActive);
    };
    var inTable = active("table");
    var writing = mode === "write";

    var tools = writing ? [
      btn("↶", function () { run(function (c) { c.undo().run(); }); }, "Undo (Ctrl+Z)", false, !(ed && ed.can().undo())),
      btn("↷", function () { run(function (c) { c.redo().run(); }); }, "Redo (Ctrl+Shift+Z)", false, !(ed && ed.can().redo())),
      sep("sep0"),
      btn("B", function () { run(function (c) { c.toggleBold().run(); }); }, "Bold (Ctrl+B)", active("bold")),
      btn("I", function () { run(function (c) { c.toggleItalic().run(); }); }, "Italic (Ctrl+I)", active("italic")),
      btn("S", function () { run(function (c) { c.toggleStrike().run(); }); }, "Strikethrough (Ctrl+Shift+S)", active("strike")),
      btn("`", function () { run(function (c) { c.toggleCode().run(); }); }, "Inline code (Ctrl+E)", active("code")),
      btn("Link", makeLink, "Link", active("link")),
      sep("sep1"),
      block("H1", "heading1", "Heading 1", active("heading", { level: 1 })),
      block("H2", "heading2", "Heading 2", active("heading", { level: 2 })),
      block("H3", "heading3", "Heading 3", active("heading", { level: 3 })),
      block("• List", "bullets", "Bulleted list (Tab / Shift+Tab to indent)", active("bulletList")),
      block("1. List", "numbered", "Numbered list (Tab / Shift+Tab to indent)", active("orderedList")),
      block("☑ To-do", "todo", "To-do list", active("taskList")),
      block("❝ Quote", "quote", "Quote", active("blockquote")),
      block("</> Code", "code", "Code block", active("codeBlock")),
      block("▦ Table", "table", "Table", false),
      block("— Line", "hr", "Divider", false),
      block("▣ Image", "image", "Insert image", false),
    ] : [];
    if (writing && inTable) {
      tools.push(sep("sep-t"),
        btn("+ Row", function () { run(function (c) { c.addRowAfter().run(); }); }, "Add row below"),
        btn("+ Col", function () { run(function (c) { c.addColumnAfter().run(); }); }, "Add column right"),
        btn("− Row", function () { run(function (c) { c.deleteRow().run(); }); }, "Delete row"),
        btn("− Col", function () { run(function (c) { c.deleteColumn().run(); }); }, "Delete column"),
        btn("✕ Table", function () { if (window.confirm("Delete this table?")) run(function (c) { c.deleteTable().run(); }); }, "Delete table"));
    }
    tools.push(sep("sep2"),
      btn(writing ? "Markdown source" : unsafeRef.current ? "Rich editor (converts formatting)" : "Back to editor", function () {
        if (!writing) unsafeRef.current = false;
        if (writing) setSource(ed ? getMd(ed) : opts.getValue());
        setMode(writing ? "source" : "write");
      }, "Toggle raw markdown editing"),
      h("span", { key: "hint", style: { marginLeft: "auto", fontSize: ".72rem", opacity: ".55" } },
        "type / for blocks · markdown shortcuts as you type"));

    return h("div", { className: "me-root" },
      h("div", { className: "me-toolbar" }, tools),
      writing
        ? h("div", {
            ref: hostRef,
            className: "me-editor" + (dragging ? " me-dragover" : ""),
            "aria-label": "Note content",
            onDragOver: function (e) {
              if (e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types || [], "Files") >= 0) setDragging(true);
            },
            onDragLeave: function () { setDragging(false); },
          })
        : h("textarea", {
            style: { width: "100%", minHeight: "26rem", fontFamily: "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace",
                     fontSize: ".86rem", lineHeight: "1.6", borderRadius: ".5rem", padding: ".6rem" },
            value: source,
            spellCheck: false,
            onChange: function (e) { setSource(e.target.value); opts.onChange(e.target.value); },
            onKeyDown: function (e) {
              if (e.key === "Tab") {
                e.preventDefault();
                var t = e.target, s = t.selectionStart;
                var nv = t.value.slice(0, s) + "  " + t.value.slice(t.selectionEnd);
                setSource(nv); opts.onChange(nv);
                requestAnimationFrame(function () { t.selectionStart = t.selectionEnd = s + 2; });
              }
            },
          }),
      !writing && unsafeRef.current
        ? h("p", { className: "me-status" }, "This note has formatting the rich editor would change (raw HTML, front matter or similar), so it opens as markdown source.")
        : null,
      status ? h("p", { className: "me-status" }, status) : null);
  };
}

// Headless round-trip for tests: markdown -> document -> markdown.
function roundTrip(md) {
  var ed = new Editor({ extensions: extensions(), content: md || "", contentType: "markdown" });
  var out = getMd(ed);
  ed.destroy();
  return out;
}

window.__METIS_EDITOR__ = {
  createEditor: createEditor,
  _test: { roundTrip: roundTrip, tidy: tidy, richUnsafe: richUnsafe },
};
