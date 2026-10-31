// Hermes & Metis Mobile Portal Client
(function () {
  "use strict";

  // App State
  const state = {
    currentTab: "chat",
    chatMode: "touch", // "touch" | "tui"
    activeSessionId: null,
    activeSessionTitle: "New Chat",
    isStreaming: false,
    chatMessages: [],

    // Tasks & Inbox
    counts: {},

    // Sessions
    sessions: [],
    selectedSessionDetail: null,

    // Files
    currentPath: "/home/ubuntu",
    files: [],
    selectedFile: null,
    fileIsEditing: false,

    // Knowledge
    kbArticlePath: null,
    kbQuery: "",

    // More subpanes
    moreTab: "hosts",
    hosts: [],
    selectedHost: "localhost",

    // Terminals
    hermesTerm: null,
    hermesFit: null,
    hermesWs: null,
    shellTerm: null,
    shellFit: null,
    shellWs: null,

    // PWA Install prompt
    deferredPrompt: null,
  };

  // DOM Elements
  const el = {
    // Navigation
    navItems: document.querySelectorAll(".nav-item"),
    views: document.querySelectorAll(".view"),
    btnRefresh: document.getElementById("btn-refresh"),
    btnPwaInstall: document.getElementById("btn-pwa-install"),
    toast: document.getElementById("toast"),

    // Chat
    modeTouchBtn: document.getElementById("mode-touch-chat"),
    modeTuiBtn: document.getElementById("mode-tui-chat"),
    touchChatPane: document.getElementById("touch-chat-pane"),
    tuiChatPane: document.getElementById("tui-chat-pane"),
    currentSessionTitle: document.getElementById("current-session-title"),
    btnNewChat: document.getElementById("btn-new-chat"),
    btnGotoSessions: document.getElementById("btn-goto-sessions"),
    chatMessages: document.getElementById("chat-messages"),
    chatProgress: document.getElementById("chat-progress"),
    chatProgressText: document.getElementById("chat-progress-text"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    btnChatSend: document.getElementById("btn-chat-send"),
    hermesTuiScreen: document.getElementById("hermes-tui-screen"),
    btnReconnectHermesTerm: document.getElementById("btn-reconnect-hermes-term"),

    // Sessions
    sessionsSearch: document.getElementById("sessions-search"),
    sessionsList: document.getElementById("sessions-list"),
    btnNewSessionTop: document.getElementById("btn-new-session-top"),
    sessionModal: document.getElementById("session-modal"),
    sessionModalTitle: document.getElementById("session-modal-title"),
    sessionModalMessages: document.getElementById("session-modal-messages"),
    btnSessionResume: document.getElementById("btn-session-resume"),
    btnSessionClose: document.getElementById("btn-session-close"),

    // Files
    filesBreadcrumb: document.getElementById("files-breadcrumb"),
    btnFilesUp: document.getElementById("btn-files-up"),
    filesList: document.getElementById("files-list"),
    bookmarkChips: document.querySelectorAll(".bookmark-chip"),
    fileModal: document.getElementById("file-modal"),
    fileModalTitle: document.getElementById("file-modal-title"),
    fileCodeContent: document.getElementById("file-code-content"),
    fileMarkdownContent: document.getElementById("file-markdown-content"),
    fileEditContent: document.getElementById("file-edit-content"),
    btnFileToggleEdit: document.getElementById("btn-file-toggle-edit"),
    btnFileSave: document.getElementById("btn-file-save"),
    btnFileClose: document.getElementById("btn-file-close"),

    // More
    moreTabBtns: document.querySelectorAll(".more-tab-btn"),
    morePanes: document.querySelectorAll(".more-subpane"),
    hostGrid: document.getElementById("host-grid"),
    hostSelect: document.getElementById("host-select"),
    shellScreen: document.getElementById("terminal-screen"),
    btnReconnectTerm: document.getElementById("btn-reconnect-term"),
  };

  // Utilities
  function haptic(ms = 10) {
    if (window.navigator && window.navigator.vibrate) {
      try { window.navigator.vibrate(ms); } catch (e) {}
    }
  }

  function showToast(msg, duration = 2200) {
    if (!el.toast) return;
    el.toast.textContent = msg;
    el.toast.classList.add("show");
    setTimeout(() => el.toast.classList.remove("show"), duration);
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text || "";
    return div.innerHTML;
  }

  function renderMarkdown(text) {
    if (window.marked && typeof window.marked.parse === "function") {
      try {
        return window.marked.parse(text || "");
      } catch (e) {
        return escapeHtml(text);
      }
    }
    return escapeHtml(text);
  }

  function formatRelativeDate(isoStr) {
    if (!isoStr) return "";
    try {
      const d = new Date(isoStr);
      const now = new Date();
      const diffSec = Math.floor((now - d) / 1000);
      if (diffSec < 60) return "just now";
      if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
      if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
      if (diffSec < 604800) return `${Math.floor(diffSec / 86400)}d ago`;
      return d.toLocaleDateString();
    } catch (e) {
      return isoStr;
    }
  }

  // ─── PWA & Service Worker ────────────────────────────────────────────────

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch((err) => {
        console.warn("ServiceWorker registration failed: ", err);
      });
    });
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.deferredPrompt = e;
    if (el.btnPwaInstall) {
      el.btnPwaInstall.classList.remove("hidden");
    }
  });

  if (el.btnPwaInstall) {
    el.btnPwaInstall.addEventListener("click", async () => {
      haptic(15);
      if (!state.deferredPrompt) return;
      state.deferredPrompt.prompt();
      const { outcome } = await state.deferredPrompt.userChoice;
      if (outcome === "accepted") {
        el.btnPwaInstall.classList.add("hidden");
        showToast("App installed successfully! ⚡");
      }
      state.deferredPrompt = null;
    });
  }

  window.addEventListener("appinstalled", () => {
    if (el.btnPwaInstall) el.btnPwaInstall.classList.add("hidden");
    state.deferredPrompt = null;
  });

  // ─── Navigation ──────────────────────────────────────────────────────────

  function switchTab(tabId) {
    haptic(10);
    state.currentTab = tabId;
    el.navItems.forEach((item) => {
      item.classList.toggle("active", item.dataset.tab === tabId);
    });
    el.views.forEach((v) => {
      v.classList.toggle("active", v.id === `view-${tabId}`);
    });

    if (tabId === "chat") {
      if (state.chatMode === "tui") initHermesTui();
      scrollChatToBottom();
    } else if (tabId === "metis") {
      // Metis (Daily, Tasks, Knowledge, Review, People, Travel) is the same UI as the desktop
      // dashboard, served by this portal; load it on first visit.
      const frame = document.getElementById("metis-frame");
      if (frame && !frame.getAttribute("src")) frame.setAttribute("src", "/metis");
    } else if (tabId === "sessions") {
      fetchSessions();
    } else if (tabId === "files") {
      fetchFiles(state.currentPath);
    } else if (tabId === "more") {
      switchMoreTab(state.moreTab);
    }
  }

  el.navItems.forEach((item) => {
    item.addEventListener("click", () => switchTab(item.dataset.tab));
  });

  function switchMoreTab(subTabId) {
    haptic(10);
    state.moreTab = subTabId;
    el.moreTabBtns.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.moreTab === subTabId);
    });
    el.morePanes.forEach((p) => {
      p.classList.toggle("active", p.id === `more-pane-${subTabId}`);
    });

    if (subTabId === "hosts") fetchHosts();
    if (subTabId === "shell") initShellTerm();
  }

  el.moreTabBtns.forEach((btn) => {
    btn.addEventListener("click", () => switchMoreTab(btn.dataset.moreTab));
  });

  if (el.btnRefresh) {
    el.btnRefresh.addEventListener("click", () => {
      haptic(15);
      showToast("Refreshing...");
      if (state.currentTab === "metis") {
        const frame = document.getElementById("metis-frame");
        if (frame && frame.contentWindow) frame.contentWindow.location.reload();
      } else if (state.currentTab === "sessions") fetchSessions();
      else if (state.currentTab === "files") fetchFiles(state.currentPath);
      else if (state.currentTab === "more") switchMoreTab(state.moreTab);
      else showToast("Hermes is ready ⚡");
    });
  }

  // ─── CHAT IMPLEMENTATION ─────────────────────────────────────────────────

  // Chat Mode Toggle (Touch Chat vs Hermes TUI)
  if (el.modeTouchBtn && el.modeTuiBtn) {
    el.modeTouchBtn.addEventListener("click", () => {
      haptic(10);
      state.chatMode = "touch";
      el.modeTouchBtn.classList.add("active");
      el.modeTuiBtn.classList.remove("active");
      el.touchChatPane.classList.add("active");
      el.tuiChatPane.classList.remove("active");
      scrollChatToBottom();
    });

    el.modeTuiBtn.addEventListener("click", () => {
      haptic(10);
      state.chatMode = "tui";
      el.modeTuiBtn.classList.add("active");
      el.modeTouchBtn.classList.remove("active");
      el.tuiChatPane.classList.add("active");
      el.touchChatPane.classList.remove("active");
      initHermesTui();
    });
  }

  function scrollChatToBottom() {
    if (el.chatMessages) {
      el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
    }
  }

  // Auto-resize chat textarea as user types
  if (el.chatInput) {
    el.chatInput.addEventListener("input", () => {
      el.chatInput.style.height = "auto";
      el.chatInput.style.height = Math.min(el.chatInput.scrollHeight, 120) + "px";
    });
    el.chatInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        submitChat();
      }
    });
  }

  if (el.chatForm) {
    el.chatForm.addEventListener("submit", (e) => {
      e.preventDefault();
      submitChat();
    });
  }

  // Quick Chips in welcome
  document.querySelectorAll(".quick-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      haptic(10);
      const prompt = chip.dataset.prompt;
      if (el.chatInput && prompt) {
        el.chatInput.value = prompt;
        submitChat();
      }
    });
  });

  if (el.btnNewChat) {
    el.btnNewChat.addEventListener("click", () => {
      haptic(10);
      startNewChat();
    });
  }

  if (el.btnGotoSessions) {
    el.btnGotoSessions.addEventListener("click", () => {
      haptic(10);
      switchTab("sessions");
    });
  }

  function startNewChat() {
    state.activeSessionId = null;
    state.activeSessionTitle = "New Chat";
    state.chatMessages = [];
    if (el.currentSessionTitle) el.currentSessionTitle.textContent = "New Chat";
    if (el.chatMessages) {
      el.chatMessages.innerHTML = `
        <div class="chat-welcome">
          <div class="welcome-icon">⚡</div>
          <h3>Hermes Assistant</h3>
          <p>Ask anything, plan tasks, search notes, or run tools across your systems.</p>
          <div class="welcome-prompts">
            <button class="quick-chip" data-prompt="What tasks are on my agenda for today?">📅 Today's Agenda</button>
            <button class="quick-chip" data-prompt="Give me a quick review of open projects">📁 Project Status</button>
            <button class="quick-chip" data-prompt="Search knowledge for recent notes">🧠 Search Knowledge</button>
          </div>
        </div>
      `;
      // re-bind quick chips
      el.chatMessages.querySelectorAll(".quick-chip").forEach((chip) => {
        chip.addEventListener("click", () => {
          if (el.chatInput && chip.dataset.prompt) {
            el.chatInput.value = chip.dataset.prompt;
            submitChat();
          }
        });
      });
    }
    showToast("Started fresh chat session");
  }

  function appendChatMessage(role, content) {
    // Remove welcome view if present
    const welcome = el.chatMessages.querySelector(".chat-welcome");
    if (welcome) welcome.remove();

    const msgEl = document.createElement("div");
    msgEl.className = `chat-msg ${role}`;

    if (role === "user") {
      msgEl.innerHTML = `<div class="msg-bubble">${escapeHtml(content)}</div>`;
    } else {
      msgEl.innerHTML = `
        <div class="msg-header">
          <span class="msg-avatar">⚡</span>
          <span>Hermes</span>
        </div>
        <div class="msg-bubble">${renderMarkdown(content)}</div>
      `;
    }

    el.chatMessages.appendChild(msgEl);
    scrollChatToBottom();
    return msgEl;
  }

  async function submitChat() {
    const text = (el.chatInput.value || "").trim();
    if (!text || state.isStreaming) return;

    haptic(15);
    el.chatInput.value = "";
    el.chatInput.style.height = "auto";
    appendChatMessage("user", text);

    state.isStreaming = true;
    if (el.btnChatSend) el.btnChatSend.disabled = true;
    if (el.chatProgress) {
      el.chatProgress.classList.remove("hidden");
      el.chatProgressText.textContent = "Hermes is thinking...";
    }

    // Create assistant message bubble
    const assistantMsgEl = appendChatMessage("assistant", "");
    const bubbleEl = assistantMsgEl.querySelector(".msg-bubble");
    let fullResponse = "";

    try {
      const response = await fetch("/api/hermes/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          session_id: state.activeSessionId,
        }),
      });

      if (!response.ok) {
        throw new Error(`Server returned ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n");
        buffer = lines.pop(); // keep partial line in buffer

        let currentEvent = "";
        for (const line of lines) {
          const trimmed = line.trim();
          if (trimmed.startsWith("event:")) {
            currentEvent = trimmed.slice(6).trim();
          } else if (trimmed.startsWith("data:")) {
            const dataStr = trimmed.slice(5).trim();
            handleChatEvent(currentEvent, dataStr, bubbleEl, (token) => {
              fullResponse += token;
              bubbleEl.innerHTML = renderMarkdown(fullResponse);
              scrollChatToBottom();
            });
          }
        }
      }
    } catch (err) {
      console.error("Chat error:", err);
      bubbleEl.innerHTML = `<span style="color: var(--accent-red);">Error: ${escapeHtml(err.message)}</span>`;
    } finally {
      state.isStreaming = false;
      if (el.btnChatSend) el.btnChatSend.disabled = false;
      if (el.chatProgress) el.chatProgress.classList.add("hidden");
      scrollChatToBottom();
    }
  }

  function handleChatEvent(eventName, dataStr, bubbleEl, onToken) {
    if (!dataStr) return;
    try {
      const data = JSON.parse(dataStr);

      if (eventName === "session_info" && data.session_id) {
        state.activeSessionId = data.session_id;
        if (el.currentSessionTitle) {
          el.currentSessionTitle.textContent = state.activeSessionTitle || data.session_id;
        }
      } else if (eventName === "assistant.delta") {
        if (data.delta) onToken(data.delta);
      } else if (eventName === "tool.progress") {
        if (el.chatProgress && el.chatProgressText) {
          el.chatProgress.classList.remove("hidden");
          el.chatProgressText.textContent = `⚡ Tool: ${data.tool_name || "working..."}`;
        }
      } else if (data.choices && data.choices[0] && data.choices[0].delta && data.choices[0].delta.content) {
        onToken(data.choices[0].delta.content);
      }
    } catch (e) {
      // plain text fallback
      if (eventName === "assistant.delta") {
        onToken(dataStr);
      }
    }
  }

  // ─── HERMES TUI TERMINAL ─────────────────────────────────────────────────

  function initHermesTui() {
    if (state.hermesTerm && state.hermesWs) {
      if (state.hermesFit) state.hermesFit.fit();
      return;
    }

    if (!window.Terminal || !el.hermesTuiScreen) return;
    el.hermesTuiScreen.innerHTML = "";

    state.hermesTerm = new window.Terminal({
      cursorBlink: true,
      fontSize: 12,
      fontFamily: 'Menlo, Monaco, "Courier New", monospace',
      theme: {
        background: "#090a0f",
        foreground: "#f8fafc",
        cursor: "#f59e0b",
      },
    });

    state.hermesFit = new window.FitAddon.FitAddon();
    state.hermesTerm.loadAddon(state.hermesFit);
    state.hermesTerm.open(el.hermesTuiScreen);
    state.hermesFit.fit();

    connectHermesTerminalWs();

    // Reconnection
    if (el.btnReconnectHermesTerm) {
      el.btnReconnectHermesTerm.onclick = () => {
        haptic(10);
        connectHermesTerminalWs();
      };
    }

    // Accessory Keyboard Bar
    document.querySelectorAll("#tui-chat-pane .term-key").forEach((btn) => {
      btn.onclick = () => {
        haptic(8);
        sendTermKey(state.hermesWs, btn.dataset.key);
      };
    });
  }

  function connectHermesTerminalWs() {
    if (state.hermesWs) {
      try { state.hermesWs.close(); } catch (e) {}
    }

    const dims = state.hermesFit ? state.hermesFit.proposeDimensions() : { rows: 24, cols: 80 };
    const r = (dims && dims.rows) || 24;
    const c = (dims && dims.cols) || 80;

    const loc = window.location;
    const wsProto = loc.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${wsProto}//${loc.host}/ws/terminal?cmd=hermes&rows=${r}&cols=${c}`;

    state.hermesTerm.write("\r\n\x1b[33mConnecting to Hermes TUI...\x1b[0m\r\n");
    const ws = new WebSocket(wsUrl);
    state.hermesWs = ws;

    ws.onopen = () => {
      state.hermesTerm.write("\x1b[32mConnected.\x1b[0m\r\n");
    };

    ws.onmessage = (evt) => {
      state.hermesTerm.write(evt.data);
    };

    ws.onclose = () => {
      state.hermesTerm.write("\r\n\x1b[31mHermes TUI disconnected.\x1b[0m\r\n");
    };

    state.hermesTerm.onData((data) => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "input", text: data }));
      }
    });
  }

  function sendTermKey(ws, key) {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const keyMap = {
      ESC: "\x1b",
      CTRL_C: "\x03",
      TAB: "\t",
      UP: "\x1b[A",
      DOWN: "\x1b[B",
      LEFT: "\x1b[D",
      RIGHT: "\x1b[C",
      SLASH: "/",
      CLEAR: "clear\r",
      ENTER: "\r",
    };
    const val = keyMap[key] || "";
    if (val) ws.send(val);
  }

  // ─── SESSIONS VIEW ───────────────────────────────────────────────────────

  if (el.sessionsSearch) {
    el.sessionsSearch.addEventListener("input", (e) => {
      fetchSessions(e.target.value);
    });
  }

  if (el.btnNewSessionTop) {
    el.btnNewSessionTop.addEventListener("click", () => {
      haptic(10);
      startNewChat();
      switchTab("chat");
    });
  }

  async function fetchSessions(query = "") {
    if (!el.sessionsList) return;
    try {
      const res = await fetch(`/api/hermes/sessions?q=${encodeURIComponent(query)}`);
      if (!res.ok) return;
      const data = await res.json();
      state.sessions = data.sessions || [];
      renderSessions();
    } catch (e) {
      console.error("Failed to fetch sessions", e);
    }
  }

  function renderSessions() {
    if (!el.sessionsList) return;
    if (!state.sessions.length) {
      el.sessionsList.innerHTML = `<div class="loading-state">No sessions found.</div>`;
      return;
    }

    el.sessionsList.innerHTML = "";
    state.sessions.forEach((s) => {
      const card = document.createElement("div");
      card.className = "session-card";
      card.innerHTML = `
        <div class="session-card-header">
          <span class="session-card-title truncate">${escapeHtml(s.title || "Untitled Session")}</span>
          <span class="session-badge">${escapeHtml(s.source || "chat")}</span>
        </div>
        <div class="session-card-meta">
          <span>💬 ${s.message_count || 0} messages</span>
          <span>🕒 ${formatRelativeDate(s.last_activity_at || s.started_at)}</span>
        </div>
      `;

      card.addEventListener("click", () => {
        haptic(10);
        openSessionDetail(s.id);
      });

      el.sessionsList.appendChild(card);
    });
  }

  async function openSessionDetail(sessionId) {
    try {
      const res = await fetch(`/api/hermes/sessions/${sessionId}`);
      if (!res.ok) throw new Error("Failed to load session");
      const data = await res.json();
      state.selectedSessionDetail = data;

      if (el.sessionModalTitle) {
        el.sessionModalTitle.textContent = data.session.title || "Session Messages";
      }

      if (el.sessionModalMessages) {
        el.sessionModalMessages.innerHTML = "";
        const msgs = data.messages || [];
        if (!msgs.length) {
          el.sessionModalMessages.innerHTML = `<div class="loading-state">No messages in this session.</div>`;
        } else {
          msgs.forEach((m) => {
            const row = document.createElement("div");
            row.className = `chat-msg ${m.role === "user" ? "user" : "assistant"}`;
            row.style.marginBottom = "0.75rem";
            row.innerHTML = `
              <div class="msg-bubble">
                <div style="font-size: 0.7rem; color: var(--accent-gold); margin-bottom: 0.2rem;">${m.role.toUpperCase()} • ${formatRelativeDate(m.timestamp)}</div>
                ${renderMarkdown(m.content || "")}
              </div>
            `;
            el.sessionModalMessages.appendChild(row);
          });
        }
      }

      if (el.sessionModal) el.sessionModal.classList.remove("hidden");
    } catch (e) {
      showToast("Error: " + e.message);
    }
  }

  if (el.btnSessionClose) {
    el.btnSessionClose.addEventListener("click", () => {
      haptic(10);
      if (el.sessionModal) el.sessionModal.classList.add("hidden");
    });
  }

  if (el.btnSessionResume) {
    el.btnSessionResume.addEventListener("click", () => {
      haptic(15);
      if (!state.selectedSessionDetail) return;
      const s = state.selectedSessionDetail.session;
      state.activeSessionId = s.id;
      state.activeSessionTitle = s.title || "Resumed Chat";
      if (el.currentSessionTitle) el.currentSessionTitle.textContent = state.activeSessionTitle;

      // Populate chat transcript
      if (el.chatMessages) {
        el.chatMessages.innerHTML = "";
        (state.selectedSessionDetail.messages || []).forEach((m) => {
          appendChatMessage(m.role === "user" ? "user" : "assistant", m.content || "");
        });
      }

      if (el.sessionModal) el.sessionModal.classList.add("hidden");
      switchTab("chat");
      showToast("Resumed session in Chat ⚡");
    });
  }

  // ─── FILES VIEW ──────────────────────────────────────────────────────────

  el.bookmarkChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      haptic(10);
      el.bookmarkChips.forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      fetchFiles(chip.dataset.path);
    });
  });

  if (el.btnFilesUp) {
    el.btnFilesUp.addEventListener("click", () => {
      haptic(10);
      if (state.parentPath) {
        fetchFiles(state.parentPath);
      }
    });
  }

  async function fetchFiles(targetPath) {
    if (!el.filesList) return;
    try {
      const res = await fetch(`/api/hermes/files/list?path=${encodeURIComponent(targetPath)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.currentPath = data.current_path;
      state.parentPath = data.parent;
      state.files = data.items || [];

      if (el.filesBreadcrumb) {
        el.filesBreadcrumb.textContent = state.currentPath;
      }
      if (el.btnFilesUp) {
        el.btnFilesUp.style.display = state.parentPath ? "block" : "none";
      }

      renderFiles();
    } catch (e) {
      showToast("Failed to load files: " + e.message);
    }
  }

  function renderFiles() {
    if (!el.filesList) return;
    if (!state.files.length) {
      el.filesList.innerHTML = `<div class="loading-state">Empty folder.</div>`;
      return;
    }

    el.filesList.innerHTML = "";
    state.files.forEach((f) => {
      const item = document.createElement("div");
      item.className = "file-item";

      const icon = f.is_dir ? "📁" : getFileIcon(f.ext);
      const sizeStr = f.is_dir ? "" : formatFileSize(f.size);

      item.innerHTML = `
        <div class="file-item-main">
          <span class="file-icon">${icon}</span>
          <span class="file-name truncate">${escapeHtml(f.name)}</span>
        </div>
        <span class="file-size">${sizeStr}</span>
      `;

      item.addEventListener("click", () => {
        haptic(10);
        if (f.is_dir) {
          fetchFiles(f.path);
        } else {
          openFileViewer(f.path);
        }
      });

      el.filesList.appendChild(item);
    });
  }

  function getFileIcon(ext) {
    switch (ext) {
      case ".md": return "📝";
      case ".py": return "🐍";
      case ".js":
      case ".ts":
      case ".tsx": return "📜";
      case ".json":
      case ".yaml":
      case ".yml":
      case ".toml": return "⚙️";
      case ".png":
      case ".jpg":
      case ".jpeg":
      case ".svg": return "🖼️";
      case ".sh": return "💻";
      default: return "📄";
    }
  }

  function formatFileSize(bytes) {
    if (!bytes) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + " " + sizes[i];
  }

  async function openFileViewer(filePath) {
    try {
      const res = await fetch(`/api/hermes/files/read?path=${encodeURIComponent(filePath)}`);
      if (!res.ok) throw new Error("Failed to read file");
      const data = await res.json();
      state.selectedFile = data;
      state.fileIsEditing = false;

      if (el.fileModalTitle) el.fileModalTitle.textContent = data.name;

      const isMarkdown = data.ext === ".md";
      if (isMarkdown && el.fileMarkdownContent) {
        el.fileMarkdownContent.innerHTML = renderMarkdown(data.content);
        el.fileMarkdownContent.classList.remove("hidden");
        el.fileCodeContent.classList.add("hidden");
      } else if (el.fileCodeContent) {
        el.fileCodeContent.textContent = data.content;
        el.fileCodeContent.classList.remove("hidden");
        if (el.fileMarkdownContent) el.fileMarkdownContent.classList.add("hidden");
      }

      if (el.fileEditContent) {
        el.fileEditContent.value = data.content;
        el.fileEditContent.classList.add("hidden");
      }
      if (el.btnFileSave) el.btnFileSave.classList.add("hidden");
      if (el.btnFileToggleEdit) el.btnFileToggleEdit.textContent = "Edit";

      if (el.fileModal) el.fileModal.classList.remove("hidden");
    } catch (e) {
      showToast("Error reading file: " + e.message);
    }
  }

  if (el.btnFileClose) {
    el.btnFileClose.addEventListener("click", () => {
      haptic(10);
      if (el.fileModal) el.fileModal.classList.add("hidden");
    });
  }

  if (el.btnFileToggleEdit) {
    el.btnFileToggleEdit.addEventListener("click", () => {
      haptic(10);
      state.fileIsEditing = !state.fileIsEditing;
      if (state.fileIsEditing) {
        el.btnFileToggleEdit.textContent = "View";
        if (el.btnFileSave) el.btnFileSave.classList.remove("hidden");
        if (el.fileCodeContent) el.fileCodeContent.classList.add("hidden");
        if (el.fileMarkdownContent) el.fileMarkdownContent.classList.add("hidden");
        if (el.fileEditContent) el.fileEditContent.classList.remove("hidden");
      } else {
        el.btnFileToggleEdit.textContent = "Edit";
        if (el.btnFileSave) el.btnFileSave.classList.add("hidden");
        if (el.fileEditContent) el.fileEditContent.classList.add("hidden");
        if (state.selectedFile && state.selectedFile.ext === ".md") {
          if (el.fileMarkdownContent) el.fileMarkdownContent.classList.remove("hidden");
        } else {
          if (el.fileCodeContent) el.fileCodeContent.classList.remove("hidden");
        }
      }
    });
  }

  if (el.btnFileSave) {
    el.btnFileSave.addEventListener("click", async () => {
      if (!state.selectedFile || !el.fileEditContent) return;
      haptic(15);
      const updatedContent = el.fileEditContent.value;
      try {
        const res = await fetch("/api/hermes/files/write", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            path: state.selectedFile.path,
            content: updatedContent,
          }),
        });
        if (res.ok) {
          state.selectedFile.content = updatedContent;
          if (el.fileCodeContent) el.fileCodeContent.textContent = updatedContent;
          if (el.fileMarkdownContent) el.fileMarkdownContent.innerHTML = renderMarkdown(updatedContent);
          showToast("File saved ⚡");
        } else {
          throw new Error("Save failed");
        }
      } catch (e) {
        showToast("Error saving: " + e.message);
      }
    });
  }

  // ─── MORE SUBPANES (Hosts, Shell) ───────────────────────

  async function fetchHosts() {
    if (!el.hostGrid) return;
    try {
      const res = await fetch("/api/hosts");
      if (!res.ok) return;
      const data = await res.json();
      state.hosts = data.peers || [];
      el.hostGrid.innerHTML = "";
      state.hosts.forEach((h) => {
        const card = document.createElement("div");
        card.className = "host-card";
        card.innerHTML = `
          <div>
            <div class="host-name">🖥️ ${escapeHtml(h.hostname || h.name || "Node")}</div>
            <div class="host-ip">${h.ip || "online"}</div>
          </div>
          <span class="tag-badge" style="color: var(--accent-green);">Connected</span>
        `;
        el.hostGrid.appendChild(card);
      });
    } catch (e) {
      console.error("Hosts error:", e);
    }
  }

  function initShellTerm() {
    if (state.shellTerm && state.shellWs) {
      if (state.shellFit) state.shellFit.fit();
      return;
    }
    if (!window.Terminal || !el.shellScreen) return;
    el.shellScreen.innerHTML = "";

    state.shellTerm = new window.Terminal({
      cursorBlink: true,
      fontSize: 12,
      fontFamily: 'Menlo, Monaco, monospace',
      theme: { background: "#000", foreground: "#fff", cursor: "#f59e0b" },
    });
    state.shellFit = new window.FitAddon.FitAddon();
    state.shellTerm.loadAddon(state.shellFit);
    state.shellTerm.open(el.shellScreen);
    state.shellFit.fit();

    connectShellTerminalWs();

    if (el.btnReconnectTerm) {
      el.btnReconnectTerm.onclick = () => {
        haptic(10);
        connectShellTerminalWs();
      };
    }

    document.querySelectorAll("#more-pane-shell .term-key").forEach((btn) => {
      btn.onclick = () => {
        haptic(8);
        sendTermKey(state.shellWs, btn.dataset.key);
      };
    });
  }

  function connectShellTerminalWs() {
    if (state.shellWs) {
      try { state.shellWs.close(); } catch (e) {}
    }
    const dims = state.shellFit ? state.shellFit.proposeDimensions() : { rows: 24, cols: 80 };
    const r = (dims && dims.rows) || 24;
    const c = (dims && dims.cols) || 80;

    const loc = window.location;
    const wsProto = loc.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${wsProto}//${loc.host}/ws/terminal?cmd=shell&rows=${r}&cols=${c}`;

    const ws = new WebSocket(wsUrl);
    state.shellWs = ws;
    ws.onmessage = (evt) => state.shellTerm.write(evt.data);
    state.shellTerm.onData((data) => {
      if (ws.readyState === WebSocket.OPEN) ws.send(data);
    });
  }

  // ─── INITIALIZATION ──────────────────────────────────────────────────────

  // Handle URL hash on load (e.g. /#metis, /#chat); old Daily/Tasks/Knowledge links open Metis.
  const initialHash = window.location.hash.replace("#", "");
  if (["daily", "tasks", "knowledge"].includes(initialHash)) {
    switchTab("metis");
  } else if (["chat", "metis", "sessions", "files", "more"].includes(initialHash)) {
    switchTab(initialHash);
  } else {
    switchTab("chat");
  }

})();
