(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
<<<<<<< HEAD
  const app = $("app");
=======
>>>>>>> 57197267a76e9e11318623e38f029e40c49f27f4

  function createSessionId() {
    if (typeof crypto.randomUUID === "function") return crypto.randomUUID();

    // randomUUID is restricted to secure contexts, but the LAN dashboard
    // commonly uses plain HTTP. Keep UUID-compatible IDs there too.
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0"));
    return `${hex.slice(0, 4).join("")}-${hex.slice(4, 6).join("")}-${hex.slice(6, 8).join("")}-${hex.slice(8, 10).join("")}-${hex.slice(10).join("")}`;
  }

  const state = {
    sessionId: createSessionId(),
    busy: false,
    activeSessionId: null,
    backgroundRunTimer: null,
    model: "gpt-4o-mini",
    permission: "auto",
    mediumRiskPolicy: "manual",
    messages: [],
    pendingAttachments: [],
    selectedSkills: [],
    skillsCatalog: [],
    skillCommand: null,
    skillPickerOptions: [],
    activeSkillOption: 0,
    skillPickerDismissed: false,
    currentWorkflow: null,
    workflowStartedAt: null,
    retryJob: null,
    configured: false,
    hasProvider: false,
    authenticated: false,
    profileMode: null,
    baseUrl: "",
    contextData: null,
    contextWindows: {},
    themePreference: localStorage.getItem("mindchan-theme") || "light",
    settingsTab: "general",
    settingsReturnFocus: null,
    profile: null,
    profileLoadVersion: 0,
  };

  const CONTEXT_CATEGORIES = [
    {key: "agent_instructions", label: "Instructions", color: "instructions"},
    {key: "skills", label: "Skills", color: "skills"},
    {key: "prompt", label: "Prompt", color: "prompt"},
    {key: "history", label: "Prior turns", color: "history"},
  ];
  const DEFAULT_SUGGESTIONS = [
    "Research a topic and summarize the sources",
    "Turn a rough idea into a practical plan",
    "Help me compare a few options",
    "Work through a difficult decision",
    "Explain something complex in plain language",
    "Help me write a clear first draft",
    "Break a project into manageable steps",
    "Find a fresh perspective on a problem",
    "Organize my priorities for today",
  ];
  const MIME_BY_EXTENSION = {
    txt: "text/plain", md: "text/markdown", csv: "text/csv", json: "application/json",
    py: "text/x-python", js: "text/javascript", ts: "text/plain", html: "text/plain",
    css: "text/plain", xml: "text/plain", yaml: "text/plain", yml: "text/plain",
    log: "text/plain", toml: "text/plain", ini: "text/plain", png: "image/png",
    jpg: "image/jpeg", jpeg: "image/jpeg", gif: "image/gif", webp: "image/webp",
  };
  const MAX_FILE_SIZE = 4 * 1024 * 1024;
  const MAX_TOTAL_FILE_SIZE = 12 * 1024 * 1024;
  const MAX_FILES = 8;
  const WORKSPACE_PATH = /^(?:[a-zA-Z]:[\\/])?(?:[\w .-]+[\\/])+[\w .-]+\.[a-zA-Z0-9]{1,10}$/;
  const MEDIA_KIND_BY_EXTENSION = {
    png: "image", jpg: "image", jpeg: "image", gif: "image", webp: "image",
    mp4: "video", webm: "video", ogv: "video", mov: "video",
    mp3: "audio", m4a: "audio", aac: "audio", ogg: "audio", oga: "audio",
    wav: "audio", weba: "audio",
    pdf: "document",
  };
  const pendingUploadUrls = new Map();

  function workspaceFileUrl(path, download = false) {
    const parameters = new URLSearchParams({path});
    if (download) parameters.set("download", "1");
    return `/api/files/content?${parameters}`;
  }

  function attachmentContentUrl(attachment, download = false) {
    if (!attachment.id) return attachment.preview_url || "";
    return `/api/attachments/${encodeURIComponent(attachment.id)}/content${download ? "?download=1" : ""}`;
  }

  function uploadKey(attachment) {
    return `${attachment.file_name}:${attachment.mime_type}:${attachment.data?.length || 0}`;
  }

  function downloadLink(url, fileName) {
    const link = node("a", "media-download");
    link.href = url;
    link.setAttribute("download", fileName);
    link.append(icon("download"), node("span", "", "Download"));
    return link;
  }

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined && text !== null) element.textContent = text;
    return element;
  }

  function icon(name, className = "") {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", `icon${className ? ` ${className}` : ""}`);
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", `#i-${name}`);
    svg.appendChild(use);
    return svg;
  }

  function toast(text) {
    const item = node("div", "toast", text);
    $("toastRegion").appendChild(item);
    setTimeout(() => item.remove(), 4200);
  }

  function showError(text) {
    $("errorBox").textContent = text;
    $("errorBox").classList.remove("hidden");
  }

  function clearError() {
    $("errorBox").classList.add("hidden");
  }

  function setFormError(id, text) {
    const target = $(id);
    target.textContent = text || "";
    target.classList.toggle("hidden", !text);
  }

  async function request(url, options = {}) {
    const response = await fetch(url, options);
    const payload = await response.json().catch(() => ({
      detail: response.ok
        ? `Request failed (${response.status})`
        : response.status === 401
          ? "Unlock your Mindchan profile to continue."
          : `Request failed (${response.status})`,
    }));
    if (
      response.status === 401
      && payload.detail === "Unlock your Mindchan profile to continue."
    ) {
      closeSettings();
      await showLogin(true);
      setFormError("loginError", "Your local session expired. Enter your password to unlock Mindchan.");
    }
    if (!response.ok) throw new Error(payload.detail || `Request failed (${response.status})`);
    return payload;
  }

  function resolvedTheme(preference = state.themePreference) {
    if (preference !== "system") return preference === "dark" ? "dark" : "light";
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function applyTheme(preference = state.themePreference) {
    state.themePreference = ["light", "dark", "system"].includes(preference)
      ? preference
      : "light";
    const theme = resolvedTheme(state.themePreference);
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="color-scheme"]').content = theme;
    document.querySelectorAll("[data-theme-value]").forEach((button) => {
      const active = button.dataset.themeValue === state.themePreference;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
  }

  function chooseRandom(items, count = items.length) {
    const choices = [...items];
    for (let index = choices.length - 1; index > 0; index--) {
      const swapIndex = Math.floor(Math.random() * (index + 1));
      [choices[index], choices[swapIndex]] = [choices[swapIndex], choices[index]];
    }
    return choices.slice(0, count);
  }

  function renderWelcomeSuggestions(suggestions = chooseRandom(DEFAULT_SUGGESTIONS, 3)) {
    const container = $("suggestions");
    container.replaceChildren();
    for (const suggestion of suggestions) {
      const button = node("button", "suggestion", suggestion);
      button.type = "button";
      button.addEventListener("click", () => {
        $("messageInput").value = suggestion;
        resizeComposer();
        $("messageInput").focus();
      });
      container.appendChild(button);
    }
  }

  function suggestionsForMessages(messages) {
    const lastUserMessage = [...messages].reverse().find(
      (message) => message.role === "user" && message.content?.trim(),
    );
    if (!lastUserMessage) return chooseRandom(DEFAULT_SUGGESTIONS, 3);
    const firstLine = lastUserMessage.content.trim().split(/\r?\n/, 1)[0];
    const topic = firstLine.length > 64 ? `${firstLine.slice(0, 61).trimEnd()}…` : firstLine;
    if (topic.length < 8) return chooseRandom(DEFAULT_SUGGESTIONS, 3);
    return [
      `Continue exploring: ${topic}`,
      `What's a useful next step for ${topic}?`,
      `Summarize what we've covered about ${topic}`,
    ];
  }

  function scrollMessages() {
    $("messages").scrollTop = $("messages").scrollHeight;
  }

  // -----------------------------------------------------------------------
  // Skills: forgiving picker filtering and direct /skill submission.
  // -----------------------------------------------------------------------

  function normalizeSkillName(value) {
    return value.trim().toLowerCase().replace(/[\s_]+/g, "-");
  }

  function skillAliases(skill) {
    return [skill.name, ...(skill.aliases || [])].map(normalizeSkillName);
  }

  function findSkill(value) {
    const normalized = normalizeSkillName(value);
    if (!normalized) return null;
    return state.skillsCatalog.find((skill) => skillAliases(skill).includes(normalized)) || null;
  }

  async function loadSkills() {
    const {skills} = await request("/api/skills");
    state.skillsCatalog = skills;
    if (state.skillCommand) updateSkillPicker();
  }

  function addSelectedSkill(name) {
    const skill = findSkill(name);
    if (!skill || state.selectedSkills.includes(skill.name)) return false;
    state.selectedSkills.push(skill.name);
    renderSelectedSkills();
    renderSidebarSkills(state.selectedSkills);
    return true;
  }

  function renderSelectedSkills() {
    const target = $("selectedSkills");
    target.replaceChildren();
    target.classList.toggle("hidden", !state.selectedSkills.length);
    state.selectedSkills.forEach((name) => {
      const chip = node("span", "selected-skill-chip");
      chip.setAttribute("role", "listitem");
      chip.appendChild(node("code", "", name));
      const remove = node("button", "selected-skill-remove");
      remove.type = "button";
      remove.setAttribute("aria-label", `Remove ${name} skill`);
      remove.appendChild(icon("close"));
      remove.addEventListener("click", () => {
        state.selectedSkills = state.selectedSkills.filter((skill) => skill !== name);
        renderSelectedSkills();
        if (state.skillCommand) updateSkillPicker();
      });
      chip.appendChild(remove);
      target.appendChild(chip);
    });
  }

  function closeSkillPicker() {
    $("skillPicker").classList.add("hidden");
    $("messageInput").setAttribute("aria-expanded", "false");
    $("messageInput").removeAttribute("aria-activedescendant");
    state.skillPickerOptions = [];
  }

  function activateSkillOption(index) {
    state.activeSkillOption = index;
    const options = $("skillPicker").querySelectorAll('[role="option"]');
    options.forEach((option, optionIndex) => {
      const active = optionIndex === index;
      option.classList.toggle("active", active);
      option.setAttribute("aria-selected", String(active));
    });
    const activeOption = options[index];
    if (activeOption) {
      $("messageInput").setAttribute("aria-activedescendant", activeOption.id);
      activeOption.scrollIntoView({block: "nearest"});
    }
  }

  function skillMatches(skill, query) {
    const normalizedQuery = normalizeSkillName(query);
    if (!normalizedQuery) return !state.selectedSkills.includes(skill.name);
    const names = skillAliases(skill);
    return !state.selectedSkills.includes(skill.name) && (
      names.some((name) => name.includes(normalizedQuery))
      || normalizeSkillName(skill.description).includes(normalizedQuery)
    );
  }

  function renderSkillPicker(query) {
    const target = $("skillPicker");
    target.replaceChildren();
    const normalizedQuery = normalizeSkillName(query);
    state.skillPickerOptions = state.skillsCatalog
      .filter((skill) => skillMatches(skill, query))
      .sort((left, right) => {
        const rank = (skill) => {
          const names = skillAliases(skill);
          if (names.includes(normalizedQuery)) return 0;
          if (names.some((name) => name.startsWith(normalizedQuery))) return 1;
          return 2;
        };
        return rank(left) - rank(right) || left.name.localeCompare(right.name);
      });
    if (!state.skillPickerOptions.length) {
      target.appendChild(node(
        "div",
        "skill-picker-empty",
        state.skillsCatalog.length
          ? `No skill matches “${query}”. Press Enter for more detail.`
          : "Loading available skills…",
      ));
    } else {
      state.skillPickerOptions.forEach((skill, index) => {
        const option = node("div", "skill-option");
        option.id = `skill-option-${skill.name.replace(/[^a-z0-9_-]/gi, "-")}`;
        option.setAttribute("role", "option");
        option.setAttribute("aria-selected", "false");
        option.addEventListener("mousedown", (event) => event.preventDefault());
        option.addEventListener("click", () => selectSkill(skill.name));
        option.appendChild(node("code", "", skill.name));
        option.appendChild(node("span", "", skill.description));
        target.appendChild(option);
      });
      activateSkillOption(Math.min(state.activeSkillOption, state.skillPickerOptions.length - 1));
    }
    target.classList.remove("hidden");
    $("messageInput").setAttribute("aria-expanded", "true");
  }

  function updateSkillPicker() {
    const input = $("messageInput");
    const prefix = input.value.slice(0, input.selectionStart);
    const match = /(?:^|\s)\/skill(?:\s+([^\s]*))?\s*$/i.exec(prefix);
    if (!match) {
      state.skillCommand = null;
      state.skillPickerDismissed = false;
      closeSkillPicker();
      return;
    }
    state.skillCommand = {
      start: match.index + (match[0].startsWith("/") ? 0 : 1),
      end: input.selectionStart,
      query: match[1] || "",
    };
    if (state.skillPickerDismissed) {
      closeSkillPicker();
      return;
    }
    state.activeSkillOption = 0;
    renderSkillPicker(state.skillCommand.query);
  }

  function selectSkill(name) {
    const command = state.skillCommand;
    const skill = findSkill(name);
    if (!command || !skill) return;
    const input = $("messageInput");
    const remainder = input.value.slice(0, command.start) + input.value.slice(command.end);
    addSelectedSkill(skill.name);
    input.value = remainder;
    input.setSelectionRange(command.start, command.start);
    state.skillCommand = null;
    state.skillPickerDismissed = false;
    closeSkillPicker();
    resizeComposer();
    input.focus();
  }

  function parseSkillCommands(text) {
    const selected = [];
    const unknown = [];
    const message = text.replace(/\/skill(?:\s+([^\s]+))?/gi, (_, name) => {
      if (!name) return "";
      const skill = findSkill(name);
      if (skill) selected.push(skill.name);
      else unknown.push(name);
      return "";
    }).replace(/[ \t]{2,}/g, " ").trim();
    return {message, selected, unknown};
  }

  function renderSidebarSkills(names) {
    const target = $("skills");
    target.replaceChildren();
    if (!names.length) {
      target.appendChild(node(
        "div",
        "activity-empty",
        "Add a skill with /skill, or let Mindchan choose one.",
      ));
      return;
    }
    names.forEach((name) => target.appendChild(node("span", "skill-chip", name)));
  }

  // -----------------------------------------------------------------------
  // Messages and Markdown.
  // -----------------------------------------------------------------------

  function attachmentName(attachment) {
    return attachment.file_name || attachment.name || "Attached file";
  }

  function displayPath(path) {
    return path.replace(/^[a-zA-Z]:[\\/]/, "");
  }

  function sameFilePath(left, right) {
    return displayPath(left).replaceAll("\\", "/").toLowerCase()
      === displayPath(right).replaceAll("\\", "/").toLowerCase();
  }

  function mediaKind(attachment) {
    const mime = (attachment.mime_type || "").toLowerCase();
    if (mime.startsWith("image/") || mime.startsWith("video/") || mime.startsWith("audio/")) {
      return mime.split("/", 1)[0];
    }
    const extension = attachmentName(attachment).split(".").pop().toLowerCase();
    return MEDIA_KIND_BY_EXTENSION[extension] || "file";
  }

  function mediaUnavailable(card, message) {
    card.classList.add("unavailable");
    const preview = card.querySelector(".media-preview");
    preview?.replaceChildren(node("span", "media-unavailable", message));
  }

  function mediaCard(attachment) {
    const workspace = attachment.source === "workspace";
    const fileName = attachmentName(attachment);
    const url = workspace
      ? workspaceFileUrl(attachment.workspace_path)
      : attachmentContentUrl(attachment);
    const downloadUrl = workspace
      ? workspaceFileUrl(attachment.workspace_path, true)
      : attachmentContentUrl(attachment, true);
    const kind = mediaKind(attachment);
    const card = node("figure", `media-card media-${kind}`);
    const preview = node("div", "media-preview");
    const caption = node("figcaption", "media-caption");
    const name = node("span", "media-name", fileName);
    name.title = workspace ? attachment.workspace_path : fileName;
    caption.appendChild(name);
    if (url) {
      const actions = node("span", "media-actions");
      if (kind === "document" || kind === "file") {
        const open = node("a", "media-open", "Open");
        open.href = url;
        open.target = "_blank";
        open.rel = "noopener";
        actions.appendChild(open);
      }
      if (downloadUrl) actions.appendChild(downloadLink(downloadUrl, fileName));
      caption.appendChild(actions);
      if (kind === "image") {
        const image = node("img", "media-image");
        image.src = url;
        image.alt = fileName;
        image.loading = "lazy";
        image.addEventListener("error", () => {
          mediaUnavailable(card, "This image is unavailable or no longer exists.");
        });
        preview.appendChild(image);
      } else if (kind === "video" || kind === "audio") {
        const player = node(kind, "media-player");
        player.src = url;
        player.controls = true;
        player.preload = "metadata";
        if (kind === "video") player.setAttribute("playsinline", "");
        player.addEventListener("error", () => {
          mediaUnavailable(
            card,
            "This media cannot be played here. Try Download if the browser does not support its format.",
          );
        });
        preview.appendChild(player);
      }
    } else {
      preview.appendChild(node("span", "media-unavailable", "Preview unavailable until this conversation is reloaded."));
    }
    card.append(preview, caption);
    return card;
  }

  function attachmentMarkup(attachments) {
    if (!attachments || !attachments.length) return null;
    const gallery = node("div", "attachment-gallery");
    for (const attachment of attachments) {
      if (attachment.source === "workspace" || mediaKind(attachment) === "image") {
        gallery.appendChild(mediaCard(attachment));
      } else {
        const chip = node("div", "attachment-chip");
        chip.appendChild(icon("file"));
        chip.appendChild(node("span", "", attachmentName(attachment)));
        gallery.appendChild(chip);
      }
    }
    return gallery;
  }

  function setMarkdown(content, html, attachments = []) {
    content.innerHTML = html;
    content.classList.add("markdown");
    const attachedPaths = attachments
      .filter((attachment) => attachment.source === "workspace")
      .map((attachment) => attachment.workspace_path);
    for (const code of content.querySelectorAll("code")) {
      if (code.closest("pre") || !WORKSPACE_PATH.test(code.textContent.trim())) continue;
      const path = code.textContent.trim();
      const reference = node("span", "file-reference");
      const toggle = node("button", "file-path", path);
      toggle.type = "button";
      toggle.title = "Show file actions";
      const menu = node("span", "file-menu hidden");
      if (attachedPaths.some((attachedPath) => sameFilePath(attachedPath, path))) {
        const open = node("a", "", "Open in browser");
        open.href = workspaceFileUrl(path);
        open.target = "_blank";
        open.rel = "noopener";
        const download = node("a", "", "Download to this device");
        download.href = workspaceFileUrl(path, true);
        download.setAttribute("download", path.split(/[\\/]/).pop());
        menu.append(open, download);
      }
      for (const [action, label] of [
        ["open", "Open on laptop"],
        ["reveal", "Show in laptop folder"],
        ["open_with", "Open with on laptop…"],
      ]) {
        const button = node("button", "", label);
        button.type = "button";
        button.addEventListener("click", async () => {
          try {
            await request("/api/files/action", {
              method: "POST",
              headers: {"Content-Type": "application/json"},
              body: JSON.stringify({path, action}),
            });
            menu.classList.add("hidden");
          } catch (error) {
            toast(error.message);
          }
        });
        menu.appendChild(button);
      }
      toggle.addEventListener("click", () => menu.classList.toggle("hidden"));
      reference.append(toggle, menu);
      code.replaceWith(reference);
    }
  }

  function tokenActionLabel(usage) {
    if (!usage) return "Tokens · —";
    const total = usage.input_tokens + usage.output_tokens;
    return `Tokens · ${total.toLocaleString()}`;
  }

  async function copyText(text) {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }

    // Clipboard access is unavailable in some plain-HTTP LAN browsers.
    const field = document.createElement("textarea");
    field.value = text;
    field.setAttribute("readonly", "");
    field.style.position = "fixed";
    field.style.top = "0";
    field.style.left = "-9999px";
    document.body.appendChild(field);
    try {
      field.focus();
      field.select();
      field.setSelectionRange(0, text.length);
      const copied = document.execCommand("copy");
      if (!copied) throw new Error("Clipboard access is unavailable. Select the response text and copy it manually.");
    } finally {
      field.remove();
    }
  }

  function addMessage(role, text, index, attachments = [], html = null) {
    $("welcome").classList.add("hidden");
    const wrapper = node("article", `message ${role}`);
    if (index !== undefined) wrapper.dataset.messageIndex = String(index);
    const label = node("div", "message-label", role === "user" ? "You" : "Mindchan");
    const actions = node("div", "message-actions");
    if (role === "user" && index !== undefined) {
      const edit = node("button", "message-action", "Edit");
      edit.type = "button";
      edit.addEventListener("click", () => beginEdit(index, wrapper));
      actions.appendChild(edit);
    } else if (role === "assistant" && index !== undefined) {
      const copy = node("button", "message-action");
      copy.type = "button";
      copy.append(icon("copy"), node("span", "", "Copy"));
      copy.addEventListener("click", async () => {
        try {
          await copyText(state.messages[index]?.content || "");
          toast("Response copied");
        } catch (error) {
          toast(`Could not copy response: ${error.message}`);
        }
      });
      const usage = state.messages[index]?.usage;
      const tokens = node("button", "message-action token-action", tokenActionLabel(usage));
      tokens.type = "button";
      tokens.title = usage
        ? `Input: ${usage.input_tokens.toLocaleString()}, output: ${usage.output_tokens.toLocaleString()}`
        : "Token usage unavailable";
      tokens.addEventListener("click", () => {
        const currentUsage = state.messages[index]?.usage;
        if (!currentUsage) {
          toast("Token usage is unavailable for this response.");
          return;
        }
        const total = currentUsage.input_tokens + currentUsage.output_tokens;
        toast(
          `Tokens used: ${total.toLocaleString()} `
          + `(input ${currentUsage.input_tokens.toLocaleString()}, output ${currentUsage.output_tokens.toLocaleString()})`,
        );
      });
      actions.append(copy, tokens);
    }
    const content = node("div", "message-content");
    if (html !== null) setMarkdown(content, html, attachments);
    else content.textContent = text;
    if (attachments.some((attachment) => attachment.source === "workspace")) {
      content.appendChild(attachmentMarkup(
        attachments.filter((attachment) => attachment.source === "workspace"),
      ));
    }
    else content.textContent = text;
    wrapper.append(label, content);
    const chips = attachmentMarkup(attachments.filter(
      (attachment) => attachment.source !== "workspace",
    ));
    if (chips) wrapper.appendChild(chips);
    if (actions.childElementCount) wrapper.appendChild(actions);
    $("messages").appendChild(wrapper);
    scrollMessages();
    return content;
  }

  function renderMessages() {
    state.currentWorkflow = null;
    $("messages").querySelectorAll(".message").forEach((message) => message.remove());
    if (!state.messages.length) {
      $("welcome").classList.remove("hidden");
      return;
    }
    $("welcome").classList.add("hidden");
    state.messages.forEach((message, index) => {
      addMessage(message.role, message.content, index, message.attachments, message.html);
    });
  }

  function beginEdit(index, wrapper) {
    if (state.busy) return;
    const message = state.messages[index];
    if (!message || message.role !== "user") return;
    wrapper.querySelector(".message-actions")?.remove();
    const content = wrapper.querySelector(".message-content");
    content.replaceChildren();
    const textarea = node("textarea", "edit-area");
    textarea.value = message.content;
    const actions = node("div", "message-actions");
    actions.style.opacity = "1";
    const cancel = node("button", "message-action", "Cancel");
    cancel.type = "button";
    cancel.addEventListener("click", () => renderMessages());
    const resend = node("button", "message-action", "Save & resend");
    resend.type = "button";
    resend.addEventListener("click", () => sendMessage(textarea.value, {editIndex: index}));
    actions.append(cancel, resend);
    content.append(textarea, actions);
    textarea.focus();
    scrollMessages();
  }

  // -----------------------------------------------------------------------
  // Inline reasoning and tool timeline.
  // -----------------------------------------------------------------------

  function formatActivityDetail(detail) {
    if (typeof detail !== "string") {
      try {
        return JSON.stringify(detail, null, 2);
      } catch {
        return String(detail);
      }
    }
    try {
      return JSON.stringify(JSON.parse(detail), null, 2);
    } catch {
      return detail;
    }
  }

  function timelineStep(timeline, kind, key) {
    const selector = `[data-step-kind="${kind}"]${key ? `[data-step-key="${CSS.escape(key)}"]` : ""}`;
    return Array.from(timeline._steps.children).find((step) => step.matches(selector)) || null;
  }

  function createStep(timeline, kind, key, title, status = "active") {
    const existing = timelineStep(timeline, kind, key);
    if (existing) return existing;
    const step = node("div", `run-step ${status}`);
    step.dataset.stepKind = kind;
    if (key) step.dataset.stepKey = key;
    const stepIcon = node("span", "run-step-icon");
    stepIcon.appendChild(icon(kind === "tool" ? "tool" : kind === "status" ? "info" : "think"));
    const main = node("div", "run-step-main");
    const summary = node("button", "run-step-summary");
    summary.type = "button";
    summary.setAttribute("aria-expanded", "false");
    const titleNode = node("span", "run-step-title", title);
    summary.appendChild(titleNode);
    if (kind === "tool" && key) summary.appendChild(node("span", "run-step-tool", key));
    const statusNode = node("span", "run-step-status");
    summary.appendChild(statusNode);
    const body = node("div", "run-step-body");
    summary.addEventListener("click", () => {
      const expanded = step.classList.toggle("expanded");
      summary.setAttribute("aria-expanded", String(expanded));
    });
    main.append(summary, body);
    step.append(stepIcon, main);
    timeline._steps.appendChild(step);
    timeline._toolKeys ||= new Map();
    updateStepStatus(step, status);
    updateTimelineSummary(timeline);
    return step;
  }

  function updateStepStatus(step, status) {
    step.classList.remove("active", "complete", "error");
    step.classList.add(status);
    const statusNode = step.querySelector(".run-step-status");
    statusNode.replaceChildren();
    if (status === "active") {
      statusNode.appendChild(icon("refresh"));
    } else if (status === "error") {
      statusNode.appendChild(icon("close"));
    } else {
      statusNode.appendChild(icon("check"));
    }
    step.querySelector(".run-step-summary").setAttribute(
      "aria-label",
      `${step.querySelector(".run-step-title").textContent} — ${status}`,
    );
  }

  function addStepDetail(step, label, content) {
    if (!content) return;
    const body = step.querySelector(".run-step-body");
    body.appendChild(node("div", "run-detail-label", label));
    body.appendChild(node("pre", "run-detail", formatActivityDetail(content)));
  }

  function finishActiveSteps(timeline, except = null) {
    timeline._steps.querySelectorAll(".run-step.active").forEach((step) => {
      if (step !== except) updateStepStatus(step, "complete");
    });
  }

  function updateTimelineSummary(timeline) {
    if (!timeline?.isConnected && !timeline?._steps) return;
    const tools = timeline._steps.querySelectorAll('[data-step-kind="tool"]').length;
    timeline._count.textContent = tools ? `${tools} tool${tools === 1 ? "" : "s"}` : "";
  }

  function beginWorkflow(assistantMessage, startedAt = Date.now() / 1000) {
    const timeline = node("section", "run-timeline active expanded");
    timeline.setAttribute("aria-label", "Agent activity");
    const header = node("button", "run-header");
    header.type = "button";
    header.setAttribute("aria-expanded", "true");
    header.appendChild(node("span", "run-live-dot"));
    const summary = node("span", "run-summary", "Working…");
    const count = node("span", "run-count");
    const chevron = node("span", "run-chevron");
    chevron.appendChild(icon("chevron"));
    header.append(summary, count, chevron);
    const steps = node("div", "run-steps");
    timeline.append(header, steps);
    timeline._steps = steps;
    timeline._summary = summary;
    timeline._count = count;
    timeline._header = header;
    timeline._startedAt = startedAt > 1e12 ? startedAt / 1000 : startedAt;
    timeline._toolCount = 0;
    timeline._reasoningText = "";
    timeline._finished = false;
    header.addEventListener("click", () => {
      const expanded = timeline.classList.toggle("expanded");
      header.setAttribute("aria-expanded", String(expanded));
    });
    assistantMessage.parentElement.insertBefore(timeline, assistantMessage);
    state.currentWorkflow = timeline;
    state.workflowStartedAt = timeline._startedAt;
    timeline._timer = setInterval(() => updateWorkflowTimer(timeline), 1000);
    updateWorkflowTimer(timeline);
    return timeline;
  }

  function elapsedSeconds(timeline) {
    return Math.max(0, Math.floor(Date.now() / 1000 - timeline._startedAt));
  }

  function updateWorkflowTimer(timeline) {
    if (!timeline || timeline._finished) return;
    const tools = timeline._steps.querySelectorAll('[data-step-kind="tool"]').length;
    timeline._summary.textContent = `Working · ${elapsedSeconds(timeline)}s`;
    timeline._count.textContent = tools ? `${tools} tool${tools === 1 ? "" : "s"}` : "";
  }

  function finishWorkflow(timeline, status = "complete") {
    if (!timeline || timeline._finished) return;
    timeline._finished = true;
    clearInterval(timeline._timer);
    timeline.classList.remove("active");
    timeline.classList.add(status);
    timeline.classList.remove("expanded");
    timeline._header.setAttribute("aria-expanded", "false");
    finishActiveSteps(timeline);
    const seconds = elapsedSeconds(timeline);
    const tools = timeline._steps.querySelectorAll('[data-step-kind="tool"]').length;
    const reasoning = timeline._reasoningText.trim() ? "Thought" : "Worked";
    timeline._summary.textContent = status === "error"
      ? `Stopped with an error · ${seconds}s`
      : `${reasoning} for ${seconds}s`;
    timeline._count.textContent = tools ? `${tools} tool call${tools === 1 ? "" : "s"}` : "";
    state.workflowStartedAt = null;
  }

  function finishWorkflowTimer() {
    finishWorkflow(state.currentWorkflow);
  }

  function recordReasoning(target, text) {
    if (!target || !text) return;
    target._reasoningText += text;
    const step = createStep(target, "reasoning", "stream", "Reasoning", "active");
    let reasoning = step.querySelector(".run-reasoning");
    if (!reasoning) {
      reasoning = node("div", "run-reasoning");
      step.querySelector(".run-step-body").appendChild(reasoning);
    }
    reasoning.textContent = target._reasoningText.trim();
    step.querySelector(".run-step-summary").setAttribute("aria-expanded", "true");
    step.classList.add("expanded");
    updateTimelineSummary(target);
  }

  function recordActivity(target, event) {
    if (!target) return;
    if (event.tool) {
      const key = event.tool;
      let step = timelineStep(target, "tool", key);
      const status = event.state === "error" ? "error" : event.state === "complete" ? "complete" : "active";
      if (!step) {
        finishActiveSteps(target);
        step = createStep(target, "tool", key, event.title || `Running ${key.replace(/_/g, " ")}`, status);
        target._toolCount += 1;
      }
      const title = status === "active"
        ? event.title || `Running ${key.replace(/_/g, " ")}`
        : key.replace(/_/g, " ");
      step.querySelector(".run-step-title").textContent = title;
      if (status === "active") {
        if (event.detail) {
          step.querySelector(".run-detail-input")?.remove();
          addStepDetail(step, "Input", event.detail);
          step.querySelector(".run-detail-label").classList.add("run-detail-input");
        }
        step.classList.add("expanded");
        step.querySelector(".run-step-summary").setAttribute("aria-expanded", "true");
      } else {
        updateStepStatus(step, status);
        if (event.detail) {
          const body = step.querySelector(".run-step-body");
          body.replaceChildren();
          addStepDetail(step, "Output", event.detail);
        }
        step.classList.remove("expanded");
        step.querySelector(".run-step-summary").setAttribute("aria-expanded", "false");
      }
    } else {
      const terminal = event.state === "complete" || event.state === "error";
      if (event.title === "Thinking through the request") {
        createStep(target, "reasoning", "stream", "Reasoning", terminal ? "complete" : "active");
      } else if (["Plan ready", "Writing response", "Response complete", "Response stopped"].includes(event.title)) {
        const activeReasoning = timelineStep(target, "reasoning", "stream");
        if (activeReasoning) updateStepStatus(activeReasoning, "complete");
        if (event.title === "Response complete" || event.title === "Response stopped") {
          finishWorkflow(target);
          return;
        }
      } else {
        finishActiveSteps(target);
        const key = `${event.title}-${target._steps.children.length}`;
        const step = createStep(target, "status", key, event.title || "Working", terminal ? event.state : "active");
        if (event.detail) addStepDetail(step, "Details", event.detail);
        if (terminal) updateStepStatus(step, event.state === "error" ? "error" : "complete");
      }
    }
    if (event.skill) {
      const names = Array.from($("skills").querySelectorAll(".skill-chip"))
        .map((chip) => chip.textContent);
      if (!names.includes(event.skill)) names.push(event.skill);
      renderSidebarSkills(names);
    }
    if (event.state === "error") finishWorkflow(target, "error");
    updateTimelineSummary(target);
  }

  function recordWorkflow(event) {
    recordActivity(state.currentWorkflow, event);
  }

  function resolveApprovalCard(card, message) {
    card.classList.add("approval-resolved");
    card.querySelector(".approval-state").textContent = message;
    card.querySelector(".approval-actions")?.remove();
  }

  function addApprovalCard(approval) {
    const existing = document.querySelector(`[data-approval-id="${approval.id}"]`);
    if (existing) return existing;
    const target = state.currentWorkflow;
    if (!target) return null;
    const card = node("section", "run-approval");
    card.dataset.approvalId = approval.id;
    const heading = node("div", "approval-heading");
    heading.appendChild(node("strong", "", `Mindchan wants to ${approval.tool.replace(/_/g, " ")}`));
    heading.appendChild(node("span", `approval-risk risk-${approval.risk || "low"}`, `${(approval.risk || "low").toUpperCase()} RISK`));
    card.appendChild(heading);
    card.appendChild(node("p", "", [
      approval.impact || approval.description,
      "Approval applies once and does not change Mindchan’s workspace or network restrictions.",
    ].filter(Boolean).join(" ")));
    if (approval.target) card.appendChild(node("code", "approval-target", approval.target));
    card.appendChild(node("pre", "run-detail", JSON.stringify(approval.arguments, null, 2)));
    const expiry = approval.expires_at ? ` Expires ${new Date(approval.expires_at).toLocaleTimeString()}.` : "";
    const status = node("div", "approval-state", `Waiting for your decision.${expiry}`);
    status.setAttribute("role", "status");
    card.appendChild(status);
    const actions = node("div", "approval-actions");
    const approve = node("button", "", "Approve once");
    const deny = node("button", "", "Deny");
    approve.type = "button";
    deny.type = "button";
    actions.append(approve, deny);
    card.appendChild(actions);
    const decide = async (approved) => {
      approve.disabled = true;
      deny.disabled = true;
      try {
        await request(
          `/api/chats/${encodeURIComponent(state.sessionId)}/approvals/${encodeURIComponent(approval.id)}`,
          {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({approved}),
          },
        );
        resolveApprovalCard(card, approved ? "Approved for this action only." : "Denied.");
      } catch (error) {
        showError(error.message);
        approve.disabled = false;
        deny.disabled = false;
      }
    };
    approve.addEventListener("click", () => decide(true));
    deny.addEventListener("click", () => decide(false));
    target._steps.appendChild(card);
    return card;
  }

  function syncPendingApprovals(approvals) {
    const pendingIds = new Set(approvals.map((approval) => approval.id));
    for (const card of document.querySelectorAll(".run-approval:not(.approval-resolved)")) {
      if (!pendingIds.has(card.dataset.approvalId)) {
        resolveApprovalCard(card, "Resolved in another view.");
      }
    }
    approvals.forEach(addApprovalCard);
  }

  // -----------------------------------------------------------------------
  // Context, chats, memories, and attachments.
  // -----------------------------------------------------------------------

  function renderContext(context) {
    state.contextData = context;
    const categories = context?.categories || {};
    const values = CONTEXT_CATEGORIES.map((category) => ({
      ...category,
      tokens: Number.isFinite(categories[category.key]) ? categories[category.key] : 0,
    }));
    const total = values.reduce((sum, category) => sum + category.tokens, 0);
    const limit = Number.isSafeInteger(context?.context_window) && context.context_window > 0
      ? context.context_window
      : Number.isSafeInteger(state.contextWindows[state.model]) && state.contextWindows[state.model] > 0
        ? state.contextWindows[state.model]
        : null;
    $("contextUsage").textContent = total
      ? limit
        ? `~${total.toLocaleString()} of ${limit.toLocaleString()} tokens`
        : `~${total.toLocaleString()} tokens · model limit unavailable`
      : "No conversation yet";
    const bar = $("contextBar");
    bar.replaceChildren();
    bar.classList.toggle("over-limit", Boolean(limit && total > limit));
    bar.setAttribute("aria-label", limit
      ? `Estimated context use: ${total.toLocaleString()} of ${limit.toLocaleString()} tokens`
      : `Estimated context distribution: ${total.toLocaleString()} tokens`);
    if (limit) {
      bar.setAttribute("role", "meter");
      bar.setAttribute("aria-valuemin", "0");
      bar.setAttribute("aria-valuemax", String(limit));
      bar.setAttribute("aria-valuenow", String(Math.min(total, limit)));
    } else {
      bar.setAttribute("role", "img");
      bar.removeAttribute("aria-valuemin");
      bar.removeAttribute("aria-valuemax");
      bar.removeAttribute("aria-valuenow");
    }
    let remainingWidth = 100;
    const denominator = limit && total <= limit ? limit : total;
    for (const category of values) {
      if (!denominator || category.tokens <= 0 || remainingWidth <= 0) continue;
      const width = Math.min((category.tokens / denominator) * 100, remainingWidth);
      const segment = node("span", `context-segment ${category.color}`);
      segment.style.width = `${width}%`;
      segment.title = `${category.label}: approximately ${category.tokens.toLocaleString()} tokens`;
      bar.appendChild(segment);
      remainingWidth -= width;
    }
    const legend = $("contextLegend");
    legend.replaceChildren();
    for (const category of values) {
      const key = node("span", "context-key");
      key.title = `${category.label}: approximately ${category.tokens.toLocaleString()} tokens`;
      key.appendChild(node("span", `context-swatch ${category.color}`));
      key.appendChild(node("span", "", category.label));
      key.appendChild(node("span", "context-value", `~${category.tokens.toLocaleString()}`));
      legend.appendChild(key);
    }
  }

  async function loadContext(sessionId = state.sessionId) {
    const context = await request(`/api/chats/${encodeURIComponent(sessionId)}/context`);
    if (state.sessionId === sessionId) renderContext(context);
  }

  async function loadModels(selected, notify = false) {
    state.contextWindows = {};
    try {
      const {models, context_windows: contextWindows = {}} = await request("/api/models");
      state.contextWindows = contextWindows;
      const select = $("modelSelect");
      select.replaceChildren();
      for (const id of models) {
        const option = node("option", "", id);
        option.value = id;
        select.appendChild(option);
      }
      if (!models.includes(selected)) {
        const option = node("option", "", selected);
        option.value = selected;
        select.prepend(option);
      }
      select.value = selected;
      if (notify) toast(`Found ${models.length} available model${models.length === 1 ? "" : "s"}`);
    } catch (error) {
      const select = $("modelSelect");
      select.replaceChildren();
      const option = node("option", "", selected);
      option.value = selected;
      select.appendChild(option);
      if (notify) toast(error.message);
    }
    $("modelName").value = selected;
    if (state.contextData) renderContext(state.contextData);
  }

  function updateProviderStatus() {
    const status = $("modelStatus");
    status.classList.toggle("connected", state.configured);
    $("modelStatusText").textContent = state.configured ? state.model : "Not connected";
    status.title = state.configured ? `${state.model} · ${state.baseUrl}` : "Configure a model in Settings";
    const card = document.querySelector(".connection-card");
    card.classList.toggle("connected", state.configured);
    $("connectionTitle").textContent = state.configured ? "Connected" : "Not connected";
    $("connectionDescription").textContent = state.configured
      ? `${state.model} · ${state.baseUrl}`
      : "Add a provider to start a conversation.";
  }

  async function loadChats() {
    const {chats} = await request("/api/chats");
    const list = $("chatList");
    list.replaceChildren();
    for (const chat of chats) {
      const row = node("div", `chat-row${chat.session_id === state.sessionId ? " active" : ""}`);
      const button = node("button", "chat-link", chat.active ? `${chat.title} · Working` : chat.title);
      button.type = "button";
      button.title = chat.title;
      button.addEventListener("click", () => openChat(chat));
      const remove = node("button", "row-action");
      remove.type = "button";
      remove.title = "Delete conversation";
      remove.setAttribute("aria-label", `Delete ${chat.title}`);
      remove.appendChild(icon("close"));
      remove.addEventListener("click", async (event) => {
        event.stopPropagation();
        if (!confirm(`Delete “${chat.title}” and its conversation history?`)) return;
        try {
          await request(`/api/chats/${encodeURIComponent(chat.session_id)}`, {method: "DELETE"});
          if (state.sessionId === chat.session_id) startNewChat();
          await loadChats();
          toast("Conversation deleted");
        } catch (error) {
          showError(error.message);
        }
      });
      row.append(button, remove);
      list.appendChild(row);
    }
    if (!state.messages.length) await loadWelcomeSuggestions(chats);
  }

  async function loadWelcomeSuggestions(chats) {
    const previousChat = chats.find((chat) => chat.session_id !== state.sessionId);
    if (!previousChat) {
      renderWelcomeSuggestions();
      return;
    }
    try {
      const {messages} = await request(
        `/api/chats/${encodeURIComponent(previousChat.session_id)}/messages`,
      );
      if (!state.messages.length) renderWelcomeSuggestions(suggestionsForMessages(messages));
    } catch {
      renderWelcomeSuggestions();
    }
  }

  async function openChat(chat) {
    if (state.busy) return;
    closeSettings();
    app.classList.remove("sidebar-open");
    try {
      if (state.retryJob) pauseRetry(state.retryJob);
      state.sessionId = chat.session_id;
      $("chatTitle").textContent = chat.title;
      const [context, run] = await Promise.all([
        request(`/api/chats/${encodeURIComponent(state.sessionId)}/context`),
        request(`/api/chats/${encodeURIComponent(state.sessionId)}/run`),
      ]);
      const {messages} = await request(
        `/api/chats/${encodeURIComponent(state.sessionId)}/messages`,
      );
      state.messages = messages;
      const restoredPausedRetry = restorePausedRetry(state.sessionId);
      if (!restoredPausedRetry) renderMessages();
      renderContext(context);
      if (!restoredPausedRetry && (run.active || run.workflow_events.length || run.pending_approvals?.length)) {
        watchBackgroundRun(state.sessionId, run);
      }
      await loadChats();
    } catch (error) {
      showError(error.message);
    }
  }

  function watchBackgroundRun(sessionId, snapshot) {
    let workflowEvents = snapshot.workflow_events.slice();
    let workflowCursor = snapshot.workflow_cursor;
    let textCursor = snapshot.text_cursor;
    let reasoningCursor = snapshot.reasoning_cursor || 0;
    let assistantIndex = state.messages.length - 1;
    if (assistantIndex < 0 || state.messages[assistantIndex].role !== "assistant") {
      assistantIndex = state.messages.length;
      state.messages.push({role: "assistant", content: snapshot.partial_text || "", html: null});
    } else if (snapshot.active && snapshot.partial_text) {
      state.messages[assistantIndex].content = snapshot.partial_text;
      state.messages[assistantIndex].html = null;
    }
    renderMessages();
    const answer = $("messages").querySelector(`[data-message-index="${assistantIndex}"] .message-content`);
    const replayWorkflow = () => {
      const timeline = beginWorkflow(answer, snapshot.started_at || undefined);
      workflowEvents.forEach(recordWorkflow);
      if (snapshot.reasoning_text) recordReasoning(timeline, snapshot.reasoning_text);
      if (!snapshot.active) finishWorkflow(timeline);
    };
    if (snapshot.active || workflowEvents.length || snapshot.reasoning_text) replayWorkflow();
    syncPendingApprovals(snapshot.pending_approvals || []);
    if (!snapshot.active) return;
    state.activeSessionId = sessionId;
    setBusy(true);
    const checkRun = async () => {
      try {
        const update = await request(
          `/api/chats/${encodeURIComponent(sessionId)}/run?after=${workflowCursor}&text_after=${textCursor}&reasoning_after=${reasoningCursor}`,
        );
        if (state.sessionId !== sessionId) return;
        update.workflow_events.forEach((event) => {
          workflowEvents.push(event);
          recordWorkflow(event);
        });
        if (update.reasoning_text) recordReasoning(state.currentWorkflow, update.reasoning_text);
        reasoningCursor = update.reasoning_cursor || reasoningCursor;
        syncPendingApprovals(update.pending_approvals || []);
        workflowCursor = update.workflow_cursor;
        if (update.partial_text) {
          state.messages[assistantIndex].content += update.partial_text;
          state.messages[assistantIndex].html = null;
          answer.textContent += update.partial_text;
          scrollMessages();
        }
        textCursor = update.text_cursor;
        if (update.active) {
          state.backgroundRunTimer = setTimeout(checkRun, 1200);
          return;
        }
        const [{messages}, context] = await Promise.all([
          request(`/api/chats/${encodeURIComponent(sessionId)}/messages`),
          request(`/api/chats/${encodeURIComponent(sessionId)}/context`),
        ]);
        if (state.sessionId !== sessionId) return;
        finishWorkflow(state.currentWorkflow);
        state.messages = messages;
        renderMessages();
        const completedAssistantIndex = state.messages.map((message) => message.role).lastIndexOf("assistant");
        if (completedAssistantIndex >= 0) {
          const completedAnswer = $("messages").querySelector(
            `[data-message-index="${completedAssistantIndex}"] .message-content`,
          );
          const timeline = beginWorkflow(completedAnswer, snapshot.started_at || undefined);
          workflowEvents.forEach(recordWorkflow);
          if (snapshot.reasoning_text) recordReasoning(timeline, snapshot.reasoning_text);
          finishWorkflow(timeline);
        }
        renderContext(context);
        state.activeSessionId = null;
        setBusy(false);
        await Promise.all([loadChats(), loadMemories()]);
        toast("Background response is ready");
      } catch (error) {
        showError(error.message);
        state.activeSessionId = null;
        setBusy(false);
      }
    };
    state.backgroundRunTimer = setTimeout(checkRun, 1200);
  }

  async function loadMemories() {
    const {memories} = await request("/api/memories");
    const target = $("memories");
    target.replaceChildren();
    $("memoryCount").textContent = memories.length ? String(memories.length) : "";
    if (!memories.length) {
      target.appendChild(node("div", "activity-empty", "Ask Mindchan to remember something useful."));
      return;
    }
    for (const memory of memories) {
      const row = node("div", "memory-row");
      row.appendChild(node("span", "", memory.content));
      const remove = node("button", "memory-delete");
      remove.type = "button";
      remove.title = "Delete memory";
      remove.setAttribute("aria-label", "Delete saved memory");
      remove.appendChild(icon("close"));
      remove.addEventListener("click", async () => {
        try {
          await request(`/api/memories/${memory.id}`, {method: "DELETE"});
          await loadMemories();
          toast("Memory deleted");
        } catch (error) {
          showError(error.message);
        }
      });
      row.appendChild(remove);
      target.appendChild(row);
    }
  }

  function clearPendingAttachments() {
    state.pendingAttachments = [];
    $("fileInput").value = "";
    renderPendingAttachments();
  }

  function renderPendingAttachments() {
    const target = $("attachmentList");
    target.replaceChildren();
    target.classList.toggle("hidden", !state.pendingAttachments.length);
    state.pendingAttachments.forEach((file, index) => {
      const chip = node("div", "pending-file");
      chip.appendChild(icon("file"));
      chip.appendChild(node("span", "", file.file_name));
      const remove = node("button");
      remove.type = "button";
      remove.setAttribute("aria-label", `Remove ${file.file_name}`);
      remove.appendChild(icon("close"));
      remove.addEventListener("click", () => {
        state.pendingAttachments.splice(index, 1);
        renderPendingAttachments();
      });
      chip.appendChild(remove);
      target.appendChild(chip);
    });
  }

  function encodeBase64(bytes) {
    let result = "";
    const chunkSize = 32768;
    for (let offset = 0; offset < bytes.length; offset += chunkSize) {
      result += String.fromCharCode(...bytes.subarray(offset, offset + chunkSize));
    }
    return btoa(result);
  }

  async function readFiles(files) {
    if (state.pendingAttachments.length + files.length > MAX_FILES) {
      toast(`Attach up to ${MAX_FILES} files per message.`);
      return;
    }
    for (const file of files) {
      if (file.size > MAX_FILE_SIZE) {
        toast(`${file.name} is larger than 4 MB.`);
        continue;
      }
      const extension = file.name.split(".").pop().toLowerCase();
      const mime = MIME_BY_EXTENSION[extension] || file.type;
      if (!mime || !Object.values(MIME_BY_EXTENSION).includes(mime)) {
        toast(`${file.name} is not a supported text or image file.`);
        continue;
      }
      const bytes = new Uint8Array(await file.arrayBuffer());
      const currentSize = state.pendingAttachments.reduce(
        (total, attachment) => total + Math.floor(attachment.data.length * 3 / 4), 0,
      );
      if (currentSize + bytes.length > MAX_TOTAL_FILE_SIZE) {
        toast("Attachments cannot exceed 12 MB total.");
        continue;
      }
      state.pendingAttachments.push({
        file_name: file.name,
        mime_type: mime,
        data: encodeBase64(bytes),
      });
    }
    renderPendingAttachments();
  }

  function displayAttachments() {
    return state.pendingAttachments.map(({file_name, mime_type, data}) => {
      const key = uploadKey({file_name, mime_type, data});
      if (!pendingUploadUrls.has(key)) {
        const binary = atob(data);
        const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
        pendingUploadUrls.set(key, URL.createObjectURL(new Blob([bytes], {type: mime_type})));
      }
      return {
        file_name,
        mime_type,
        source: "upload",
        preview_url: pendingUploadUrls.get(key),
        upload_key: key,
      };
    });
  }

  // -----------------------------------------------------------------------
  // Provider retry behavior.
  // -----------------------------------------------------------------------

  function retryMarkerKey(sessionId) {
    return `mindchan-paused-retry:${sessionId}`;
  }

  function isRetryableProviderError(message) {
    return /upstream provider|routed attempt|fetch failed|ENOTFOUND|ECONNRESET|ETIMEDOUT|\b(?:429|502|503|504)\b/i.test(message);
  }

  function retryActions(assistantIndex) {
    return $("messages").querySelector(`[data-message-index="${assistantIndex}"] .message-actions`);
  }

  function clearRetryActions(assistantIndex) {
    const actions = retryActions(assistantIndex);
    actions?.querySelector(".retry-actions")?.remove();
    if (actions) actions.style.opacity = "";
  }

  function addRetryAction(actions, label, handler) {
    const button = node("button", "message-action", label);
    button.type = "button";
    button.addEventListener("click", handler);
    actions.appendChild(button);
  }

  function showRetryChoices(job) {
    const actions = retryActions(job.assistantIndex);
    if (!actions) return;
    clearRetryActions(job.assistantIndex);
    actions.style.opacity = "1";
    const controls = node("span", "retry-actions");
    const status = node("span", "retry-status", job.isRetrying ? "Retrying automatically" : "Provider unavailable");
    controls.appendChild(status);
    addRetryAction(controls, "Pause", () => pauseRetry(job));
    if (!job.isRetrying) {
      addRetryAction(controls, "Keep trying", () => {
        job.isRetrying = true;
        showRetryChoices(job);
        scheduleRetry(job);
      });
    }
    actions.appendChild(controls);
  }

  function showResumeAction(job) {
    const actions = retryActions(job.assistantIndex);
    if (!actions) return;
    clearRetryActions(job.assistantIndex);
    actions.style.opacity = "1";
    const controls = node("span", "retry-actions");
    addRetryAction(controls, "Resume", () => resumeRetry(job));
    actions.appendChild(controls);
  }

  function pauseRetry(job) {
    if (job.timeout) clearTimeout(job.timeout);
    job.timeout = null;
    job.isRetrying = false;
    job.paused = true;
    if (state.retryJob === job) state.retryJob = null;
    localStorage.setItem(retryMarkerKey(job.sessionId), String(job.userIndex));
    showResumeAction(job);
    if (job.attemptInProgress) {
      void request(`/api/chats/${encodeURIComponent(job.sessionId)}/stop`, {method: "POST"})
        .catch((error) => showError(error.message));
    }
  }

  function resumeRetry(job) {
    if (state.busy) {
      toast("Wait for the current attempt to finish before resuming.");
      return;
    }
    if (state.sessionId !== job.sessionId) {
      toast("Open this conversation to resume the response.");
      return;
    }
    localStorage.removeItem(retryMarkerKey(job.sessionId));
    job.paused = false;
    job.isRetrying = true;
    state.retryJob = job;
    void sendMessage(job.message, {editIndex: job.userIndex, retryJob: job});
  }

  function scheduleRetry(job) {
    if (job.timeout || !job.isRetrying || state.retryJob !== job) return;
    const delay = Math.min(1000 * (2 ** Math.min(job.attempts - 1, 5)), 30000);
    job.timeout = setTimeout(() => {
      job.timeout = null;
      if (state.retryJob !== job || !job.isRetrying) return;
      if (state.sessionId !== job.sessionId) {
        pauseRetry(job);
        return;
      }
      void sendMessage(job.message, {editIndex: job.userIndex, retryJob: job});
    }, delay);
  }

  function handleProviderFailure(message, messageIndex, assistantIndex, retryJob, selectedSkills) {
    if (retryJob?.paused) {
      showResumeAction(retryJob);
      return null;
    }
    if (!isRetryableProviderError(message)) {
      if (retryJob) {
        if (retryJob.timeout) clearTimeout(retryJob.timeout);
        localStorage.removeItem(retryMarkerKey(retryJob.sessionId));
        if (state.retryJob === retryJob) state.retryJob = null;
        clearRetryActions(assistantIndex);
      }
      return null;
    }
    const job = retryJob || {
      sessionId: state.sessionId,
      message: state.messages[messageIndex].content,
      userIndex: messageIndex,
      assistantIndex,
      attempts: 1,
      selectedSkills: [...selectedSkills],
      timeout: null,
      isRetrying: false,
      paused: false,
    };
    state.retryJob = job;
    showRetryChoices(job);
    return job.isRetrying ? job : null;
  }

  function clearRetryJob(job) {
    if (job.timeout) clearTimeout(job.timeout);
    localStorage.removeItem(retryMarkerKey(job.sessionId));
    if (state.retryJob === job) state.retryJob = null;
    clearRetryActions(job.assistantIndex);
  }

  function restorePausedRetry(sessionId) {
    const key = retryMarkerKey(sessionId);
    const savedIndex = localStorage.getItem(key);
    if (savedIndex === null) return false;
    const userIndex = Number(savedIndex);
    const assistantIndex = userIndex + 1;
    if (
      !Number.isInteger(userIndex) || userIndex < 0
      || assistantIndex > state.messages.length
      || state.messages.slice(assistantIndex + 1).length
    ) {
      localStorage.removeItem(key);
      return false;
    }
    const userMessage = state.messages[userIndex];
    const assistantMessage = state.messages[assistantIndex];
    if (!userMessage || userMessage.role !== "user" || (assistantMessage && assistantMessage.role !== "assistant")) {
      localStorage.removeItem(key);
      return false;
    }
    const job = {
      sessionId,
      message: userMessage.content,
      userIndex,
      assistantIndex,
      attempts: 0,
      timeout: null,
      isRetrying: false,
      paused: true,
    };
    if (!assistantMessage) state.messages.push({role: "assistant", content: ""});
    if (!state.messages[assistantIndex].content) {
      state.messages[assistantIndex].content = "Paused after a provider failure. Resume to retry this turn.";
    }
    renderMessages();
    showResumeAction(job);
    return true;
  }

  function discardPausedRetryBeforeNewMessage() {
    const key = retryMarkerKey(state.sessionId);
    const savedIndex = localStorage.getItem(key);
    if (savedIndex === null) return;
    const assistantIndex = Number(savedIndex) + 1;
    const placeholder = state.messages[assistantIndex];
    if (placeholder?.role === "assistant") {
      state.messages.splice(assistantIndex, 1);
      $("messages").querySelector(`[data-message-index="${assistantIndex}"]`)?.remove();
    }
    clearRetryActions(assistantIndex);
    localStorage.removeItem(key);
  }
<<<<<<< HEAD
=======
  function beginEdit(index, wrapper) {
    if (state.busy) return;
    const message = state.messages[index];
    if (!message || message.role !== "user") return;
    wrapper.querySelector(".message-actions")?.remove();
    const content = wrapper.querySelector(".message-content");
    content.replaceChildren();
    const textarea = document.createElement("textarea");
    textarea.className = "edit-area";
    textarea.value = message.content;
    const actions = document.createElement("div");
    actions.className = "message-actions";
    actions.style.opacity = "1";
    const cancel = document.createElement("button");
    cancel.className = "message-action";
    cancel.textContent = "Cancel";
    cancel.addEventListener("click", () => renderMessages());
    const resend = document.createElement("button");
    resend.className = "message-action";
    resend.textContent = "Save & resend";
    resend.addEventListener("click", () => sendMessage(textarea.value, {editIndex: index}));
    actions.append(cancel, resend);
    content.append(textarea, actions);
    textarea.focus();
    $("messages").scrollTop = $("messages").scrollHeight;
  }
  function renderMessages() {
    $("messages").querySelectorAll(".message").forEach((message) => message.remove());
    if (!state.messages.length) {
      $("welcome").classList.remove("hidden");
      return;
    }
    $("welcome").classList.add("hidden");
    state.messages.forEach((message, index) => {
      addMessage(message.role, message.content, index, message.attachments, message.html);
    });
  }
  function tokenActionLabel(usage) {
    if (!usage) return "Tokens used · —";
    const total = usage.input_tokens + usage.output_tokens;
    return `Tokens used · ${total.toLocaleString()}`;
  }
  async function copyText(text) {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }

    // Clipboard access is unavailable in some plain-HTTP LAN browsers.
    const field = document.createElement("textarea");
    field.value = text;
    field.setAttribute("readonly", "");
    field.style.position = "fixed";
    field.style.top = "0";
    field.style.left = "-9999px";
    document.body.appendChild(field);
    try {
      field.focus();
      field.select();
      field.setSelectionRange(0, text.length);
      const copied = document.execCommand("copy");
      if (!copied) throw new Error("Clipboard access is unavailable. Select the response text and copy it manually.");
    } finally {
      field.remove();
    }
  }
  function renderContext(context) {
    state.contextData = context;
    const categories = context?.categories || {};
    const values = CONTEXT_CATEGORIES.map((category) => ({
      ...category,
      tokens: Number.isFinite(categories[category.key]) ? categories[category.key] : 0,
    }));
    const total = values.reduce((sum, category) => sum + category.tokens, 0);
    const limit = Number.isSafeInteger(context?.context_window) && context.context_window > 0
      ? context.context_window
      : Number.isSafeInteger(state.contextWindows[state.model]) && state.contextWindows[state.model] > 0
        ? state.contextWindows[state.model]
        : null;
    $("contextUsage").textContent = limit
      ? `~${total.toLocaleString()} / ${limit.toLocaleString()} tokens`
      : `~${total.toLocaleString()} tokens · model limit unavailable`;
>>>>>>> 57197267a76e9e11318623e38f029e40c49f27f4

  // -----------------------------------------------------------------------
  // Sending and stopping.
  // -----------------------------------------------------------------------

  function setBusy(value) {
    state.busy = value;
    $("sendButton").disabled = value;
    $("sendButton").classList.toggle("hidden", value);
    $("stopButton").classList.toggle("hidden", !value);
    $("messageInput").disabled = value;
    $("attachButton").disabled = value;
    $("liveState").classList.toggle("active", value);
    $("liveText").textContent = value ? "Working" : "Ready";
  }

  async function stopActiveRun() {
    const sessionId = state.activeSessionId;
    if (!sessionId) return;
    $("stopButton").disabled = true;
    try {
      const {stopped} = await request(`/api/chats/${encodeURIComponent(sessionId)}/stop`, {method: "POST"});
      toast(stopped ? "Response stopped" : "The response has already finished");
    } catch (error) {
      showError(error.message);
    } finally {
      $("stopButton").disabled = false;
    }
  }

  async function sendMessage(text, options = {}) {
    if (state.busy || !text.trim()) return;
    if (!options.retryJob && state.retryJob) {
      toast("Pause the retry before sending another message.");
      return;
    }
    let messageText = text;
    let selectedSkills = options.retryJob?.selectedSkills || options.selectedSkills || [];
    if (options.fromComposer) {
      const parsed = parseSkillCommands(text);
      if (parsed.unknown.length) {
        showError(`Unknown skill${parsed.unknown.length === 1 ? "" : "s"}: ${parsed.unknown.join(", ")}. Type /skill to browse available skills.`);
        $("messageInput").focus();
        return;
      }
      messageText = parsed.message;
      selectedSkills = [...new Set([...state.selectedSkills, ...parsed.selected])];
      if (!messageText && selectedSkills.length) {
        messageText = `Apply the selected skill${selectedSkills.length === 1 ? "" : "s"} to my next request.`;
      }
      if (!messageText) return;
      $("messageInput").value = "";
      resizeComposer();
      state.selectedSkills = [];
      state.skillCommand = null;
      state.skillPickerDismissed = false;
      renderSelectedSkills();
      closeSkillPicker();
    }
    if (!options.retryJob) discardPausedRetryBeforeNewMessage();
    clearError();
    const message = messageText.trim();
    const editIndex = options.editIndex;
    const previousAttachments = editIndex === undefined ? [] : state.messages[editIndex]?.attachments || [];
    const attachments = state.pendingAttachments.slice();
    const retainedAttachments = editIndex === undefined ? attachments : attachments.length ? attachments : null;
    const visibleAttachments = editIndex === undefined
      ? displayAttachments()
      : [...previousAttachments, ...displayAttachments()];
    if (editIndex !== undefined) {
      state.messages = state.messages.slice(0, editIndex);
      $("messages").querySelectorAll(".message").forEach((item) => {
        if (Number(item.dataset.messageIndex) >= editIndex) item.remove();
      });
    }
    const messageIndex = state.messages.length;
    const assistantIndex = messageIndex + 1;
    if (options.retryJob) {
      options.retryJob.assistantIndex = assistantIndex;
      options.retryJob.attempts += 1;
      options.retryJob.attemptInProgress = true;
      state.retryJob = options.retryJob;
    }
    const decoratedMessage = message + (visibleAttachments.length
      ? `\n[${visibleAttachments.length} attached file${visibleAttachments.length === 1 ? "" : "s"}]`
      : "");
    state.messages.push({role: "user", content: message, attachments: visibleAttachments});
    state.messages.push({role: "assistant", content: "", html: null});
    $("chatTitle").textContent = state.messages.find((item) => item.role === "user")?.content.slice(0, 48) || message.slice(0, 48);
    const userContent = addMessage("user", decoratedMessage, messageIndex, visibleAttachments);
    const answer = addMessage("assistant", "", assistantIndex);
    beginWorkflow(answer);
    const userMessageState = state.messages[messageIndex];
    const messageSessionId = state.sessionId;
    request("/api/markdown", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({content: message}),
    }).then(({html}) => {
      if (userContent.isConnected) setMarkdown(userContent, html, visibleAttachments);
      if (state.sessionId === messageSessionId && state.messages[messageIndex] === userMessageState) {
        userMessageState.html = html;
      }
    }).catch((error) => showError(`Could not format the message: ${error.message}`));
    clearPendingAttachments();
    state.activeSessionId = messageSessionId;
    setBusy(true);
    let retryAfterAttempt = null;
    let responseCompleted = false;
    try {
      const body = {
        session_id: messageSessionId,
        message,
        selected_skills: selectedSkills,
        model: state.model,
        attachments: retainedAttachments,
      };
      if (editIndex !== undefined) body.edit_index = editIndex;
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || `Request failed (${response.status})`);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const {value, done} = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, {stream: true});
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop();
        for (const chunk of chunks) {
          const line = chunk.split("\n").find((part) => part.startsWith("data: "));
          if (!line) continue;
          const event = JSON.parse(line.slice(6));
          if (event.type === "delta") {
            answer.textContent += event.text;
            state.messages[assistantIndex].content += event.text;
            scrollMessages();
          } else if (event.type === "reasoning") {
            recordReasoning(state.currentWorkflow, event.text);
          } else if (event.type === "workflow") {
            recordWorkflow(event);
          } else if (event.type === "approval_required") {
            addApprovalCard(event.approval);
          } else if (event.type === "markdown") {
            const mediaAttachments = event.attachments || [];
            state.messages[assistantIndex].attachments = mediaAttachments;
            state.messages[assistantIndex].html = event.html;
            setMarkdown(answer, event.html, mediaAttachments);
            if (mediaAttachments.length) {
              answer.appendChild(attachmentMarkup(mediaAttachments));
            }
          } else if (event.type === "done") {
            responseCompleted = true;
            finishWorkflow(state.currentWorkflow);
            renderContext(event.context);
            const usage = event.usage;
            if (usage) {
              state.messages[assistantIndex].usage = usage;
              const tokenButton = answer.parentElement.querySelector(".token-action");
              tokenButton.textContent = tokenActionLabel(usage);
              tokenButton.title = `Input: ${usage.input_tokens.toLocaleString()}, output: ${usage.output_tokens.toLocaleString()}`;
            }
          } else if (event.type === "error") {
            showError(event.message);
            recordWorkflow({state: "error", title: "The agent could not complete this turn"});
            finishWorkflow(state.currentWorkflow, "error");
            retryAfterAttempt = handleProviderFailure(
              event.message, messageIndex, assistantIndex, options.retryJob, selectedSkills,
            );
          }
        }
      }
      await Promise.all([loadChats(), loadMemories()]);
    } catch (error) {
      showError(error.message);
      recordWorkflow({state: "error", title: error.message});
      finishWorkflow(state.currentWorkflow, "error");
      retryAfterAttempt = handleProviderFailure(
        error.message, messageIndex, assistantIndex, options.retryJob, selectedSkills,
      );
    } finally {
      if (options.retryJob) options.retryJob.attemptInProgress = false;
      if (state.activeSessionId === messageSessionId) state.activeSessionId = null;
      setBusy(false);
      if (responseCompleted && options.retryJob) clearRetryJob(options.retryJob);
      else if (retryAfterAttempt) scheduleRetry(retryAfterAttempt);
      $("messageInput").focus();
    }
  }

  function startNewChat() {
    if (state.busy) return;
    if (state.retryJob) pauseRetry(state.retryJob);
    state.sessionId = createSessionId();
    state.messages = [];
    state.currentWorkflow = null;
    state.selectedSkills = [];
    renderSelectedSkills();
    renderSidebarSkills([]);
    $("chatTitle").textContent = "New conversation";
    renderContext(null);
    renderMessages();
    renderWelcomeSuggestions();
    loadChats();
    loadContext().catch((error) => showError(error.message));
    app.classList.remove("sidebar-open");
    $("messageInput").focus();
  }

  // -----------------------------------------------------------------------
  // Unified settings sheet and provider/account forms.
  // -----------------------------------------------------------------------

  function selectSettingsTab(tab) {
    state.settingsTab = ["general", "model", "account"].includes(tab) ? tab : "general";
    if (state.settingsTab === "account" && !state.profile) {
      const profileLoadVersion = ++state.profileLoadVersion;
      request("/api/profile").then(({profile}) => {
        if (profileLoadVersion === state.profileLoadVersion) populateProfileForm(profile);
      }).catch((error) => {
        if (profileLoadVersion === state.profileLoadVersion) setFormError("profileError", error.message);
      });
    }
    document.querySelectorAll("[data-settings-tab]").forEach((button) => {
      const active = button.dataset.settingsTab === state.settingsTab;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", String(active));
      button.tabIndex = active ? 0 : -1;
    });
    for (const name of ["general", "model", "account"]) {
      $(`${name}Settings`).classList.toggle("hidden", name !== state.settingsTab);
    }
  }

  async function openSettings(tab = "general") {
    if (!state.authenticated) return;
    state.settingsReturnFocus = document.activeElement;
    const profileLoadVersion = ++state.profileLoadVersion;
    selectSettingsTab(tab);
    $("settingsBackdrop").classList.remove("hidden");
    $("settingsSheet").classList.remove("hidden");
    $("settingsButton").setAttribute("aria-expanded", "true");
    $("baseUrl").value = state.baseUrl || $("baseUrl").value;
    $("modelName").value = state.model;
    $("apiKey").value = "";
    $("permissionMode").value = state.permission;
    $("mediumRiskPolicy").value = state.mediumRiskPolicy;
    setFormError("providerError", "");
    setFormError("profileError", "");
    applyTheme();
    updateProviderStatus();
    if (tab === "model" && state.configured) await loadModels(state.model);
    if (tab === "account") {
      try {
        const {profile} = await request("/api/profile");
        if (profileLoadVersion === state.profileLoadVersion) populateProfileForm(profile);
      } catch (error) {
        if (profileLoadVersion === state.profileLoadVersion) setFormError("profileError", error.message);
      }
    }
    requestAnimationFrame(() => {
      const activeTab = document.querySelector(`[data-settings-tab="${state.settingsTab}"]`);
      activeTab?.focus();
    });
  }

  function closeSettings() {
    if ($("settingsSheet").classList.contains("hidden")) return;
    state.profileLoadVersion += 1;
    $("settingsBackdrop").classList.add("hidden");
    $("settingsSheet").classList.add("hidden");
    $("settingsButton").setAttribute("aria-expanded", "false");
    if (state.settingsReturnFocus?.isConnected) state.settingsReturnFocus.focus();
  }

  function populateProfileForm(profile) {
    state.profile = profile;
    $("accountDisplayName").textContent = profile?.display_name || "Local user";
    $("profileName").value = profile?.display_name || "";
    $("profileGithub").value = profile?.github_account || "";
    $("profilePronouns").value = profile?.pronouns || "";
    $("profileHobbies").value = profile?.hobbies || "";
    $("profileObjective").value = profile?.objective || "";
    $("customObjective").value = profile?.custom_objective || "";
    $("currentPassword").value = "";
    $("newPassword").value = "";
    updateCustomObjective();
  }

  function updateCustomObjective() {
    const custom = $("profileObjective").value === "custom";
    $("customObjectiveField").classList.toggle("hidden", !custom);
    $("customObjective").required = custom;
  }

  async function saveProvider(event) {
    event.preventDefault();
    setFormError("providerError", "");
    const button = $("connectButton");
    button.disabled = true;
    button.textContent = "Saving securely…";
    try {
      const result = await request("/api/configure", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          base_url: $("baseUrl").value,
          api_key: $("apiKey").value || null,
          model: $("modelName").value.trim(),
        }),
      });
      state.configured = true;
      state.hasProvider = true;
      state.model = result.model;
      state.baseUrl = $("baseUrl").value;
      $("apiKey").value = "";
      $("keyOptional").textContent = "(optional — saved key will be reused)";
      updateProviderStatus();
      await loadModels(state.model);
      await loadContext();
      toast("Model connection saved");
    } catch (error) {
      setFormError("providerError", error.message);
    } finally {
      button.disabled = false;
      button.textContent = "Save connection";
    }
  }

  async function savePermission(event) {
    const permission = event.target.value;
    event.target.disabled = true;
    try {
      const result = await request("/api/permission", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({permission}),
      });
      state.permission = result.permission;
      toast(`Tool permissions set to ${result.permission}`);
    } catch (error) {
      event.target.value = state.permission;
      showError(error.message);
    } finally {
      event.target.disabled = false;
    }
  }

  async function saveMediumRiskPolicy(event) {
    const medium_risk_policy = event.target.value;
    event.target.disabled = true;
    try {
      const result = await request("/api/permission", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({medium_risk_policy}),
      });
      state.mediumRiskPolicy = result.medium_risk_policy;
      toast(`Medium-risk database actions: ${result.medium_risk_policy}`);
    } catch (error) {
      event.target.value = state.mediumRiskPolicy;
      showError(error.message);
    } finally {
      event.target.disabled = false;
    }
  }

  async function saveProfile(event) {
    event.preventDefault();
    setFormError("profileError", "");
    const button = $("saveProfileButton");
    button.disabled = true;
    const newPassword = $("newPassword").value;
    if (newPassword && !$("currentPassword").value) {
      setFormError("profileError", "Enter your current password to set a new one.");
      button.disabled = false;
      return;
    }
    const profile = {
      display_name: $("profileName").value,
      github_account: $("profileGithub").value,
      pronouns: $("profilePronouns").value,
      hobbies: $("profileHobbies").value,
      objective: $("profileObjective").value,
      custom_objective: $("customObjective").value,
    };
    try {
      await request("/api/profile", {
        method: "PUT",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(profile),
      });
      if (newPassword) {
        await request("/api/profile/password", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({current_password: $("currentPassword").value, new_password: newPassword}),
        });
      }
      state.profile = profile;
      $("accountDisplayName").textContent = profile.display_name;
      $("currentPassword").value = "";
      $("newPassword").value = "";
      toast("Profile saved");
    } catch (error) {
      setFormError("profileError", error.message);
    } finally {
      button.disabled = false;
    }
  }

  async function showLogin(profileExists) {
    state.authenticated = false;
    $("app").setAttribute("aria-hidden", "true");
    $("profileSetup").classList.remove("hidden");
    $("profileTitle").textContent = profileExists ? "Welcome back" : "Welcome to Mindchan";
    $("profileDescription").textContent = profileExists
      ? "Enter your local password to unlock your Mindchan dashboard."
      : "Create a local profile to personalize Mindchan. Your profile stays in this dashboard’s local database.";
    $("loginForm").classList.toggle("hidden", !profileExists);
    $("createProfileForm").classList.toggle("hidden", profileExists);
    $("loginPassword").value = "";
    setFormError("loginError", "");
    state.profileMode = profileExists ? "login" : "create";
    requestAnimationFrame(() => (profileExists ? $("loginPassword") : $("createProfileName")).focus());
  }

  async function enterDashboard(provider) {
    state.authenticated = true;
    $("app").removeAttribute("aria-hidden");
    $("profileSetup").classList.add("hidden");
    state.configured = provider.configured;
    state.hasProvider = provider.has_provider;
    state.model = provider.model;
    state.permission = provider.permission || "auto";
    state.mediumRiskPolicy = provider.medium_risk_policy || "manual";
    state.baseUrl = provider.base_url;
    $("permissionMode").value = state.permission;
    $("mediumRiskPolicy").value = state.mediumRiskPolicy;
    $("baseUrl").value = state.baseUrl || $("baseUrl").value;
    $("modelName").value = provider.model;
    $("apiKey").required = !provider.configured;
    $("keyOptional").textContent = provider.configured ? "(optional — saved key will be reused)" : "";
    updateProviderStatus();
    if (provider.credential_error) toast(`Could not read the saved OS credential: ${provider.credential_error}`);
    if (provider.configured) {
      await loadModels(provider.model);
      await loadContext();
    } else {
      await openSettings("model");
    }
    await Promise.all([loadChats(), loadMemories(), loadSkills()]);
  }

  async function refreshAuthentication() {
    const provider = await request("/api/status");
    if (!provider.profile_exists || !provider.authenticated) {
      await showLogin(provider.profile_exists);
      return;
    }
    await enterDashboard(provider);
  }

  // -----------------------------------------------------------------------
  // Panels, resizing, keyboard behavior, and event bindings.
  // -----------------------------------------------------------------------

  function resizeComposer() {
    const input = $("messageInput");
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
  }

  function resizePanel(handle, side) {
    let startX = 0;
    let startWidth = 0;
    const property = side === "left" ? "--sidebar-width" : "--drawer-width";
    const settings = side === "left"
      ? {widthKey: "mindchan-sidebar-width", minimum: 220, maximum: 420}
      : {widthKey: "mindchan-drawer-width", minimum: 240, maximum: 420};
    function resizeTo(proposed) {
      const oppositeWidth = side === "left" ? $("drawer").getBoundingClientRect().width : $("sidebar").getBoundingClientRect().width;
      const availableMaximum = window.innerWidth - 380 - oppositeWidth - 10;
      const width = Math.max(settings.minimum, Math.min(settings.maximum, availableMaximum, proposed));
      app.style.setProperty(property, `${width}px`);
      handle.setAttribute("aria-valuenow", String(Math.round(width)));
      localStorage.setItem(settings.widthKey, String(Math.round(width)));
    }
    handle.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      startX = event.clientX;
      startWidth = side === "left" ? $("sidebar").getBoundingClientRect().width : $("drawer").getBoundingClientRect().width;
      handle.setPointerCapture(event.pointerId);
      document.body.classList.add("resizing");
      event.preventDefault();
    });
    handle.addEventListener("pointermove", (event) => {
      if (!handle.hasPointerCapture(event.pointerId)) return;
      const delta = event.clientX - startX;
      resizeTo(side === "left" ? startWidth + delta : startWidth - delta);
    });
    const stopResizing = () => document.body.classList.remove("resizing");
    handle.addEventListener("pointerup", stopResizing);
    handle.addEventListener("pointercancel", stopResizing);
    handle.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      const direction = (event.key === "ArrowRight" ? 1 : -1) * (side === "left" ? 1 : -1);
      const current = side === "left" ? $("sidebar").getBoundingClientRect().width : $("drawer").getBoundingClientRect().width;
      resizeTo(current + direction * 12);
    });
  }

  function syncPanelToggles() {
    const drawerCollapsed = app.classList.contains("drawer-collapsed") && !app.classList.contains("drawer-open");
    $("drawerToggle").setAttribute("aria-pressed", String(!drawerCollapsed));
    $("sidebarToggle").setAttribute("aria-expanded", String(!app.classList.contains("sidebar-collapsed") || app.classList.contains("sidebar-open")));
  }

  function toggleDrawer() {
    if (window.innerWidth <= 1180) {
      const open = app.classList.toggle("drawer-open");
      if (open) app.classList.remove("sidebar-open");
    } else {
      app.classList.toggle("drawer-collapsed");
    }
    syncPanelToggles();
  }

  function toggleSidebar() {
    if (window.innerWidth <= 820) {
      const open = app.classList.toggle("sidebar-open");
      if (open) app.classList.remove("drawer-open");
    } else {
      app.classList.toggle("sidebar-collapsed");
    }
    syncPanelToggles();
  }

  $("newChat").addEventListener("click", startNewChat);
  $("composer").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = $("messageInput");
    if (state.skillCommand) {
      const match = state.skillPickerOptions[state.activeSkillOption];
      if (match && !$("skillPicker").classList.contains("hidden")) {
        selectSkill(match.name);
        return;
      }
      const skill = findSkill(state.skillCommand.query);
      if (skill) {
        selectSkill(skill.name);
        if (!input.value.trim()) {
          sendMessage("", {fromComposer: true});
        }
        return;
      }
      showError(`No skill named “${state.skillCommand.query || "(missing name)"}”. Choose an available skill or press Escape to edit your message.`);
      input.focus();
      return;
    }
    sendMessage(input.value, {fromComposer: true});
  });

  $("messageInput").addEventListener("keydown", (event) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      requestAnimationFrame(updateSkillPicker);
    }
    if (state.skillCommand && !event.shiftKey && event.key === "Enter") {
      event.preventDefault();
      $("composer").requestSubmit();
      return;
    }
    if (state.skillCommand && event.key === "Escape") {
      event.preventDefault();
      state.skillPickerDismissed = true;
      closeSkillPicker();
      state.skillCommand = null;
      clearError();
      return;
    }
    if (!$("skillPicker").classList.contains("hidden") && ["ArrowDown", "ArrowUp"].includes(event.key)) {
      event.preventDefault();
      if (state.skillPickerOptions.length) {
        const delta = event.key === "ArrowDown" ? 1 : -1;
        activateSkillOption(
          (state.activeSkillOption + delta + state.skillPickerOptions.length) % state.skillPickerOptions.length,
        );
      }
      return;
    }
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      $("composer").requestSubmit();
    }
  });

  $("messageInput").addEventListener("input", () => {
    resizeComposer();
    state.skillPickerDismissed = false;
    updateSkillPicker();
  });
  $("messageInput").addEventListener("click", updateSkillPicker);
  $("messageInput").addEventListener("keyup", (event) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) updateSkillPicker();
  });
  $("attachButton").addEventListener("click", () => $("fileInput").click());
  $("fileInput").addEventListener("change", (event) => {
    const files = Array.from(event.target.files);
    event.target.value = "";
    readFiles(files);
  });
  $("stopButton").addEventListener("click", stopActiveRun);

  const composer = $("composer");
  let dragDepth = 0;
  composer.addEventListener("dragenter", (event) => {
    if (!Array.from(event.dataTransfer.types).includes("Files")) return;
    event.preventDefault();
    dragDepth += 1;
    composer.classList.add("drag-over");
  });
  composer.addEventListener("dragover", (event) => {
    if (Array.from(event.dataTransfer.types).includes("Files")) event.preventDefault();
  });
  composer.addEventListener("dragleave", (event) => {
    event.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (!dragDepth) composer.classList.remove("drag-over");
  });
  composer.addEventListener("drop", (event) => {
    event.preventDefault();
    dragDepth = 0;
    composer.classList.remove("drag-over");
    readFiles(Array.from(event.dataTransfer.files));
  });

  $("settingsButton").addEventListener("click", () => openSettings("general"));
  $("sidebarSettingsButton").addEventListener("click", () => openSettings("general"));
  $("closeSettingsButton").addEventListener("click", closeSettings);
  $("settingsBackdrop").addEventListener("click", closeSettings);
  document.querySelectorAll("[data-settings-tab]").forEach((button) => {
    button.addEventListener("click", () => selectSettingsTab(button.dataset.settingsTab));
    button.addEventListener("keydown", (event) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
      event.preventDefault();
      const tabs = ["general", "model", "account"];
      let index = tabs.indexOf(state.settingsTab);
      if (event.key === "Home") index = 0;
      else if (event.key === "End") index = tabs.length - 1;
      else index = (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
      selectSettingsTab(tabs[index]);
      document.querySelector(`[data-settings-tab="${tabs[index]}"]`).focus();
    });
  });
  $("modelSettings").addEventListener("click", (event) => {
    if (event.target.closest("[data-open-account]")) selectSettingsTab("account");
  });
  document.querySelectorAll("[data-theme-value]").forEach((button) => {
    button.addEventListener("click", () => {
      applyTheme(button.dataset.themeValue);
      localStorage.setItem("mindchan-theme", state.themePreference);
    });
  });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (state.themePreference === "system") applyTheme("system");
  });
  window.addEventListener("pagehide", (event) => {
    if (event.persisted) return;
    for (const url of pendingUploadUrls.values()) URL.revokeObjectURL(url);
    pendingUploadUrls.clear();
  });
  $("setupForm").addEventListener("submit", saveProvider);
  $("permissionMode").addEventListener("change", savePermission);
  $("mediumRiskPolicy").addEventListener("change", saveMediumRiskPolicy);
  $("refreshModelsButton").addEventListener("click", () => loadModels($("modelName").value.trim() || state.model, true));
  $("modelSelect").addEventListener("change", async (event) => {
    const selected = event.target.value;
    $("modelName").value = selected;
    try {
      await request("/api/model", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({model: selected}),
      });
      state.model = selected;
      updateProviderStatus();
      await loadContext();
      toast(`Default model set to ${selected}`);
    } catch (error) {
      setFormError("providerError", error.message);
    }
  });
  $("profileObjective").addEventListener("change", updateCustomObjective);
  $("profileForm").addEventListener("submit", saveProfile);
  $("logoutButton").addEventListener("click", async () => {
    try {
      closeSettings();
      await request("/api/auth/logout", {method: "POST"});
      const provider = await request("/api/status");
      await showLogin(provider.profile_exists);
    } catch (error) {
      setFormError("profileError", error.message);
    }
  });

  $("loginForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    setFormError("loginError", "");
    const button = $("loginButton");
    button.disabled = true;
    try {
      await request("/api/auth/login", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({password: $("loginPassword").value}),
      });
      await refreshAuthentication();
    } catch (error) {
      setFormError("loginError", error.message);
    } finally {
      button.disabled = false;
      $("loginPassword").value = "";
    }
  });

  $("createProfileObjective").addEventListener("change", () => {
    const custom = $("createProfileObjective").value === "custom";
    $("createCustomObjectiveField").classList.toggle("hidden", !custom);
    $("createCustomObjective").required = custom;
  });
  $("createProfileForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    setFormError("loginError", "");
    if ($("createPassword").value !== $("confirmPassword").value) {
      setFormError("loginError", "Passwords do not match.");
      return;
    }
    const button = $("createProfileButton");
    button.disabled = true;
    try {
      await request("/api/auth/create", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          display_name: $("createProfileName").value,
          github_account: $("createProfileGithub").value,
          pronouns: $("createProfilePronouns").value,
          hobbies: $("createProfileHobbies").value,
          objective: $("createProfileObjective").value,
          custom_objective: $("createCustomObjective").value,
          password: $("createPassword").value,
        }),
      });
      await refreshAuthentication();
      toast("Profile created");
    } catch (error) {
      setFormError("loginError", error.message);
    } finally {
      button.disabled = false;
    }
  });

  $("sidebarToggle").addEventListener("click", toggleSidebar);
  $("drawerToggle").addEventListener("click", toggleDrawer);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (!$("settingsSheet").classList.contains("hidden")) {
        closeSettings();
        return;
      }
      app.classList.remove("sidebar-open", "drawer-open");
      syncPanelToggles();
      return;
    }
    if (event.key === "Tab" && !$("settingsSheet").classList.contains("hidden")) {
      const focusable = Array.from($("settingsSheet").querySelectorAll(
        'button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), summary, [tabindex="0"]',
      )).filter((element) => element.offsetParent !== null);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  });

  const sidebarWidth = Math.max(220, Math.min(420, Number(localStorage.getItem("mindchan-sidebar-width")) || 264));
  const drawerWidth = Math.max(240, Math.min(420, Number(localStorage.getItem("mindchan-drawer-width")) || 296));
  app.style.setProperty("--sidebar-width", `${sidebarWidth}px`);
  app.style.setProperty("--drawer-width", `${drawerWidth}px`);
  if (window.innerWidth <= 1180) app.classList.add("drawer-collapsed");
  resizePanel($("sidebarResizer"), "left");
  resizePanel($("drawerResizer"), "right");
  applyTheme();
  syncPanelToggles();
  renderWelcomeSuggestions();
  renderSelectedSkills();
  renderSidebarSkills([]);

  (async () => {
    try {
      await refreshAuthentication();
    } catch (error) {
      showError(error.message);
    }
  })();
})();
