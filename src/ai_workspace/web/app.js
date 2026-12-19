/* AI Workspace · web console logic */
(() => {
  "use strict";

  const API = "/api/v1";
  const $ = (sel) => document.querySelector(sel);
  const I18N = window.AIW_I18N || {};
  let LANG = localStorage.getItem("aiw-lang") || "en";
  const t = (key, fallback) => (I18N[LANG] && I18N[LANG][key]) || (I18N.en && I18N.en[key]) || fallback || key;
  const el = {
    messages: $("#messages"),
    emptyState: $("#emptyState"),
    composer: $("#composer"),
    input: $("#input"),
    sendBtn: $("#sendBtn"),
    sessionList: $("#sessionList"),
    newChatBtn: $("#newChatBtn"),
    chatTitle: $("#chatTitle"),
    modelChip: $("#modelChip"),
    providerSelect: $("#providerSelect"),
    modelSelect: $("#modelSelect"),
    toolToggle: $("#toolToggle"),
    themeToggle: $("#themeToggle"),
    langToggle: $("#langToggle"),
    clearBtn: $("#clearBtn"),
    statusDot: $("#statusDot"),
    statusText: $("#statusText"),
    sidebar: $("#sidebar"),
    menuBtn: $("#menuBtn"),
    sidebarClose: $("#sidebarClose"),
    backdrop: $("#backdrop"),
    suggestions: $("#suggestions"),
  };

  const state = {
    sessionId: null,
    sessions: [],
    providers: [],
    provider: "mock",
    model: "mock-1",
    busy: false,
    abort: null,
    health: null,
    setupHint: null,
  };

  /* ── tiny helpers ─────────────────────────────────────────── */
  async function api(path, options = {}) {
    const res = await fetch(`${API}${path}`, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    if (res.status === 204) return null;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = (data && data.error && data.error.message) || `Request failed (${res.status})`;
      throw new Error(msg);
    }
    return data;
  }

  function escapeHtml(text) {
    return String(text)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  /** Minimal, safe markdown renderer: code blocks, inline code, bold, links. */
  function renderMarkdown(raw) {
    let text = escapeHtml(raw || "");
    const blocks = [];
    text = text.replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) => {
      blocks.push(`<pre><code data-lang="${escapeHtml(lang)}">${code.trimEnd()}</code></pre>`);
      return `\u0000BLOCK${blocks.length - 1}\u0000`;
    });
    text = text.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    text = text.replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
    text = text.replace(/\u0000BLOCK(\d+)\u0000/g, (_, i) => blocks[Number(i)]);
    return text;
  }

  function scrollToBottom() {
    requestAnimationFrame(() => {
      el.messages.scrollTop = el.messages.scrollHeight;
    });
  }

  function showEmpty(show) {
    el.emptyState.classList.toggle("hidden", !show);
    el.messages.style.display = show ? "none" : "flex";
  }

  /* ── messages rendering ───────────────────────────────────── */
  function addMessage(role, content, meta = {}) {
    showEmpty(false);
    const row = document.createElement("div");
    row.className = `msg-row ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = role === "user" ? "U" : role === "tool" ? "⚙" : role === "error" ? "!" : "✦";

    const wrap = document.createElement("div");
    wrap.style.minWidth = "0";
    wrap.style.display = "flex";
    wrap.style.flexDirection = "column";
    if (role === "user") wrap.style.alignItems = "flex-end";

    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.innerHTML = renderMarkdown(content);

    const metaRow = document.createElement("div");
    metaRow.className = "msg-meta";
    if (meta.model) {
      const chip = document.createElement("span");
      chip.textContent = `${meta.provider || ""} · ${meta.model}`.trim();
      metaRow.appendChild(chip);
    }
    if (role === "assistant" && content) {
      const copy = document.createElement("button");
      copy.className = "copy-btn";
      copy.textContent = t("copy", "Copy");
      copy.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(bubble.dataset.raw || content);
          copy.textContent = t("copied", "Copied!");
          setTimeout(() => (copy.textContent = t("copy", "Copy")), 1200);
        } catch {
          copy.textContent = t("copyFailed", "Failed");
        }
      });
      metaRow.appendChild(copy);
    }
    bubble.dataset.raw = content;

    wrap.appendChild(bubble);
    if (metaRow.childNodes.length) wrap.appendChild(metaRow);
    row.appendChild(avatar);
    row.appendChild(wrap);
    el.messages.appendChild(row);
    scrollToBottom();
    return { row, bubble, wrap };
  }

  /** Show a helpful setup hint when the offline mock provider is selected. */
  function updateSetupHint() {
    const existing = document.getElementById("setupHint");
    const isMock = state.provider === "mock";
    if (!state.setupHint || !state.setupHint.isConnected) {
      if (!isMock) {
        if (existing) existing.remove();
        state.setupHint = null;
        return;
      }
      const box = document.createElement("div");
      box.id = "setupHint";
      box.className = "setup-hint";
      box.innerHTML =
        `<span data-i18n="setupHint">${t("setupHint")}</span> ` +
        `<a href="https://ollama.com/download" target="_blank" rel="noopener">ollama.com/download</a>`;
      el.emptyState.appendChild(box);
      state.setupHint = box;
    } else {
      state.setupHint.classList.toggle("hidden", !isMock);
    }
  }

  function addTyping() {
    const { row, bubble } = addMessage("assistant", "");
    bubble.innerHTML = '<span class="typing"><span></span><span></span><span></span></span>';
    return { row, bubble };
  }

  /* ── session sidebar ──────────────────────────────────────── */
  function renderSessions() {
    el.sessionList.innerHTML = "";
    if (!state.sessions.length) {
      const empty = document.createElement("div");
      empty.className = "session-empty";
      empty.textContent = t("noSessions", "No sessions yet.");
      el.sessionList.appendChild(empty);
      return;
    }
    for (const session of state.sessions) {
      const item = document.createElement("div");
      item.className = "session-item" + (session.id === state.sessionId ? " active" : "");
      const title = document.createElement("span");
      title.className = "session-title";
      title.textContent = session.title || t("newChat", "New chat");
      title.title = session.title || t("newChat", "New chat");
      const del = document.createElement("button");
      del.className = "del";
      del.textContent = "✕";
      del.title = t("deleteSession", "Delete session");
      del.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        try {
          await api(`/sessions/${session.id}`, { method: "DELETE" });
          if (state.sessionId === session.id) startNewChat();
          await loadSessions();
        } catch (err) {
          toastError(err.message);
        }
      });
      item.append(title, del);
      item.addEventListener("click", () => openSession(session.id));
      el.sessionList.appendChild(item);
    }
  }

  async function loadSessions() {
    try {
      state.sessions = await api("/sessions?limit=50");
      renderSessions();
    } catch (err) {
      toastError(err.message);
    }
  }

  function startNewChat() {
    state.sessionId = null;
    el.messages.innerHTML = "";
    el.chatTitle.textContent = t("newChat", "New chat");
    showEmpty(true);
    renderSessions();
    el.input.focus();
  }

  async function openSession(id) {
    try {
      const detail = await api(`/sessions/${id}`);
      state.sessionId = detail.id;
      el.messages.innerHTML = "";
      showEmpty(!detail.messages.length);
      el.chatTitle.textContent = detail.title || t("newChat", "New chat");
      if (detail.provider) {
        state.provider = detail.provider;
        state.model = detail.model;
        syncSelectors();
      }
      for (const msg of detail.messages) {
        const role = msg.role === "system" ? "assistant" : msg.role;
        if (msg.role === "assistant" && !msg.content && msg.tool_calls?.length) {
          addMessage("tool", `⚙ ${msg.tool_calls.map((c) => c.name).join(", ")}`);
        } else {
          const meta = msg.role === "assistant" ? { provider: detail.provider, model: detail.model } : {};
          addMessage(role, msg.content || "", meta);
        }
      }
      renderSessions();
      closeSidebarMobile();
    } catch (err) {
      toastError(err.message);
    }
  }

  /* ── provider / model selectors ───────────────────────────── */
  function syncSelectors() {
    el.providerSelect.value = state.provider;
    updateModelOptions(state.model);
    const p = state.providers.find((x) => x.name === state.provider);
    el.modelChip.textContent = `${state.provider} · ${state.model || (p && p.default_model) || ""}`;
    updateSetupHint();
  }

  function updateModelOptions(selected) {
    const p = state.providers.find((x) => x.name === state.provider);
    const models = (p && p.models) || [];
    el.modelSelect.innerHTML = "";
    for (const m of models) {
      const opt = document.createElement("option");
      opt.value = m;
      opt.textContent = m;
      if (m === selected) opt.selected = true;
      el.modelSelect.appendChild(opt);
    }
    if (!models.length) {
      const opt = document.createElement("option");
      opt.value = state.model || "";
      opt.textContent = state.model || "default";
      el.modelSelect.appendChild(opt);
    }
  }

  async function loadProviders() {
    try {
      state.providers = await api("/providers/catalog");
      el.providerSelect.innerHTML = "";
      for (const p of state.providers) {
        const opt = document.createElement("option");
        opt.value = p.name;
        opt.textContent = p.configured ? p.name : `${p.name} (${t("notConfigured", "not configured")})`;
        opt.disabled = !p.configured;
        el.providerSelect.appendChild(opt);
      }
      const configured = state.providers.filter((p) => p.configured);
      const preferred = configured.find((p) => p.name === state.provider) || configured[0] || state.providers[0];
      if (preferred) {
        state.provider = preferred.name;
        state.model = preferred.default_model;
      }
      syncSelectors();
    } catch (err) {
      toastError(err.message);
    }
  }

  /* ── sending messages ─────────────────────────────────────── */
  function setBusy(busy) {
    state.busy = busy;
    el.sendBtn.disabled = busy;
    el.input.disabled = busy;
  }

  function toastError(message) {
    addMessage("error", message);
  }

  async function ensureSession() {
    if (state.sessionId) return state.sessionId;
    const session = await api("/sessions", {
      method: "POST",
      body: JSON.stringify({ provider: state.provider, model: state.model }),
    });
    state.sessionId = session.id;
    el.chatTitle.textContent = session.title || t("newChat", "New chat");
    await loadSessions();
    renderSessions();
    return session.id;
  }

  async function sendMessage(text) {
    const content = (text ?? el.input.value).trim();
    if (!content || state.busy) return;
    el.input.value = "";
    autoGrow();

    try {
      setBusy(true);
      const sessionId = await ensureSession();
      addMessage("user", content);
      const typing = addTyping();

      const payload = {
        message: content,
        session_id: sessionId,
        provider: state.provider,
        model: state.model,
        use_tools: el.toolToggle.checked,
        stream: true,
      };

      let streamed = false;
      if (window.ReadableStream) {
        streamed = await streamReply(payload, typing.bubble);
      }
      if (!streamed) {
        typing.bubble.innerHTML = '<span class="typing"><span></span><span></span><span></span></span>';
        const reply = await api("/chat", { method: "POST", body: JSON.stringify({ ...payload, stream: false }) });
        typing.bubble.dataset.raw = reply.content;
        typing.bubble.innerHTML = renderMarkdown(reply.content);
        appendMeta(typing.wrap, reply);
      } else {
        const raw = typing.bubble.dataset.raw || "";
        typing.bubble.innerHTML = renderMarkdown(raw);
      }
      await loadSessions();
    } catch (err) {
      toastError(err.message || String(err));
    } finally {
      setBusy(false);
      el.input.focus();
    }
  }

  function appendMeta(wrap, reply) {
    const metaRow = document.createElement("div");
    metaRow.className = "msg-meta";
    const chip = document.createElement("span");
    chip.textContent = `${reply.provider} · ${reply.model}` + (reply.steps > 1 ? ` · ${reply.steps} steps` : "");
    metaRow.appendChild(chip);
    if (reply.usage && (reply.usage.prompt_tokens || reply.usage.completion_tokens)) {
      const tokens = document.createElement("span");
      tokens.textContent = `· ${reply.usage.prompt_tokens + reply.usage.completion_tokens} tokens`;
      metaRow.appendChild(tokens);
    }
    if (reply.tool_calls && reply.tool_calls.length) {
      const tools = document.createElement("span");
      tools.textContent = `· tools: ${reply.tool_calls.map((c) => c.name).join(", ")}`;
      metaRow.appendChild(tools);
    }
    wrap.appendChild(metaRow);
  }

  /** Stream /chat/stream via fetch + SSE parsing. Returns true on success. */
  async function streamReply(payload, bubble) {
    const controller = new AbortController();
    state.abort = controller;
    let res;
    try {
      res = await fetch(`${API}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
    } catch {
      return false;
    }
    if (!res.ok || !res.body) return false;

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let accumulated = "";
    let gotToken = false;

    const handleEvent = (block) => {
      const lines = block.split("\n");
      let event = "message";
      let data = "";
      for (const line of lines) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (!data) return;
      if (event === "token") {
        try {
          const parsed = JSON.parse(data);
          if (parsed.delta) {
            gotToken = true;
            accumulated += parsed.delta;
            bubble.dataset.raw = accumulated;
            bubble.innerHTML = renderMarkdown(accumulated);
            scrollToBottom();
          }
        } catch {
          /* ignore malformed chunk */
        }
      } else if (event === "error") {
        try {
          const parsed = JSON.parse(data);
          throw new Error(parsed.error || "Stream failed");
        } catch (e) {
          if (e instanceof SyntaxError) return;
          throw e;
        }
      }
    };

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buffer.indexOf("\n\n")) !== -1) {
          const block = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 2);
          handleEvent(block);
        }
      }
    } catch (err) {
      if (accumulated) {
        bubble.dataset.raw = accumulated;
        bubble.innerHTML = renderMarkdown(accumulated);
      }
      if (err && err.name !== "AbortError") throw err;
      return true;
    } finally {
      state.abort = null;
    }
    if (!gotToken) return false;
    bubble.dataset.raw = accumulated;
    bubble.innerHTML = renderMarkdown(accumulated);
    return true;
  }

  /* ── composer behaviour ───────────────────────────────────── */
  function autoGrow() {
    el.input.style.height = "auto";
    el.input.style.height = Math.min(el.input.scrollHeight, 180) + "px";
  }

  el.input.addEventListener("input", autoGrow);
  el.input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey) {
      ev.preventDefault();
      sendMessage();
    }
  });
  el.composer.addEventListener("submit", (ev) => {
    ev.preventDefault();
    sendMessage();
  });
  el.newChatBtn.addEventListener("click", () => {
    startNewChat();
    closeSidebarMobile();
  });
  el.clearBtn.addEventListener("click", async () => {
    if (!state.sessionId) return;
    try {
      await api(`/sessions/${state.sessionId}/clear`, { method: "POST" });
      el.messages.innerHTML = "";
      showEmpty(true);
    } catch (err) {
      toastError(err.message);
    }
  });
  el.suggestions.addEventListener("click", (ev) => {
    const btn = ev.target.closest(".chip-btn");
    if (btn) sendMessage(btn.dataset.prompt);
  });
  el.providerSelect.addEventListener("change", () => {
    state.provider = el.providerSelect.value;
    const p = state.providers.find((x) => x.name === state.provider);
    state.model = p ? p.default_model : "";
    updateModelOptions(state.model);
    syncSelectors();
  });
  el.modelSelect.addEventListener("change", () => {
    state.model = el.modelSelect.value;
    syncSelectors();
  });
  el.themeToggle.addEventListener("change", () => {
    const theme = el.themeToggle.checked ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("aiw-theme", theme);
  });

  /** Apply translations + document direction for the current language. */
  function applyLanguage() {
    const html = document.documentElement;
    html.lang = LANG;
    html.dir = LANG === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-i18n]").forEach((node) => {
      node.textContent = t(node.dataset.i18n, node.textContent);
    });
    document.querySelectorAll("[data-i18n-title]").forEach((node) => {
      node.title = t(node.dataset.i18nTitle, node.title);
    });
    el.input.placeholder = t("placeholder", el.input.placeholder);
    el.langToggle.checked = LANG === "ar";
    el.statusText.textContent = t("connecting", "Connecting…");
    refreshStatus();
    renderSessions();
    const hint = document.getElementById("setupHint");
    if (hint) {
      const span = hint.querySelector("span");
      if (span) span.textContent = t("setupHint");
    }
  }

  el.langToggle.addEventListener("change", () => {
    LANG = el.langToggle.checked ? "ar" : "en";
    localStorage.setItem("aiw-lang", LANG);
    applyLanguage();
    loadProviders().catch(() => {});
  });

  /* ── mobile sidebar ───────────────────────────────────────── */
  function openSidebarMobile() {
    el.sidebar.classList.add("open");
    el.backdrop.classList.add("show");
  }
  function closeSidebarMobile() {
    el.sidebar.classList.remove("open");
    el.backdrop.classList.remove("show");
  }
  el.menuBtn.addEventListener("click", openSidebarMobile);
  el.sidebarClose.addEventListener("click", closeSidebarMobile);
  el.backdrop.addEventListener("click", closeSidebarMobile);

  function refreshStatus() {
    if (state.health) {
      el.statusText.textContent = `${t("online", "Online")} · v${state.health.version}`;
    }
  }

  /* ── boot ─────────────────────────────────────────────────── */
  async function boot() {
    const savedTheme = localStorage.getItem("aiw-theme");
    if (savedTheme) {
      document.documentElement.dataset.theme = savedTheme;
      el.themeToggle.checked = savedTheme === "light";
    }
    try {
      const health = await api("/health");
      el.statusDot.classList.add("ok");
      state.health = health;
      el.statusText.textContent = `${t("online", "Online")} · v${health.version}`;
      $("#brandVersion").textContent = `v${health.version} · ${health.default_provider}`;
    } catch {
      el.statusDot.classList.add("err");
      el.statusText.textContent = t("offline", "API offline");
    }
    applyLanguage();
    await loadProviders();
    await loadSessions();
    showEmpty(true);
    el.input.focus();
  }

  boot();
})();
