(() => {
  const $ = (id) => document.getElementById(id);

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
    messages: [],
    pendingAttachments: [],
    selectedSkills: [],
    skillsCatalog: [],
    skillCommand: null,
    skillPickerOptions: [],
    activeSkillOption: 0,
    skillPickerDismissed: false,
    currentWorkflow: null,
    workflowTimerInterval: null,
    workflowStartedAt: null,
    retryJob: null,
    configured: false,
    hasProvider: false,
    authenticated: false,
    profileMode: null,
    baseUrl: "",
    contextData: null,
    contextWindows: {},
    welcomeRequestVersion: 0,
    mode: "normal",
    codeDirectory: null,
    lastWorkspace: null,
    pendingWorkspace: null,
    workspaceDirectories: new Map(),
    expandedDirectories: new Set(["."]),
    loadingDirectories: new Set(),
    truncatedDirectories: new Set(),
    selectedFilePath: null,
    previewRequestVersion: 0,
  };
  const CONTEXT_CATEGORIES = [
    {key: "agent_instructions", label: "Agent instructions", color: "instructions"},
    {key: "skills", label: "Skills", color: "skills"},
    {key: "prompt", label: "Prompt", color: "prompt"},
    {key: "history", label: "Prior turns", color: "history"},
  ];
  const WELCOME_HEADLINES = [
    "Let's brainstorm.",
    "What's today's deal?",
    "Where should we start?",
    "Let's untangle this.",
    "Make a plan that works.",
    "What's on your mind?",
    "Let's explore an idea.",
    "Help me find a fresh angle.",
    "Ready when you are.",
    "Let's make progress.",
    "Pick up where you left off.",
    "Let's make sense of it.",
    "Curious about something?",
    "Let's get practical.",
    "Turn a thought into a plan.",
    "Let's think out loud.",
    "Start with a small step.",
    "What are you working on?",
    "Let's map it out.",
    "Got a problem to solve?",
    "Let's sketch the possibilities.",
    "Make room for a new idea.",
    "Let's find the signal.",
    "What's the next move?",
    "Let's build on that.",
    "Ready to explore?",
    "Let's find a better way.",
    "Bring me a question.",
    "Let's get unstuck.",
    "Let's shape the idea.",
    "One good question can start it.",
    "Let's look closer.",
    "Let's connect the dots.",
    "What's worth figuring out?",
    "Let's get a little creative.",
    "Make the complicated clearer.",
    "Let's think this through.",
    "Let's turn curiosity into action.",
    "Need a second perspective?",
    "Let's explore what's possible.",
    "What's the big idea?",
    "Let's find a starting point.",
    "Let's work through the details.",
    "Ready to make something?",
    "Let's take the next step.",
    "Tell me what's on your mind.",
    "Let's make it actionable.",
    "Let's test an idea.",
    "Let's take it one step at a time.",
    "A little more Mindchan.",
  ];
  const DEFAULT_SUGGESTIONS = [
    "Help me think through an idea",
    "Find a fresh perspective on a problem",
    "Turn something on my mind into a plan",
    "Explore a question with me",
    "Help me get unstuck",
    "Map out my next step",
    "Search the web for a topic",
    "Help me compare a few options",
    "Summarize something for me",
    "Remember a detail for later",
    "Brainstorm a project idea",
    "Make a plan for today",
    "Help me write a first draft",
    "Explain something clearly",
    "Find a way to simplify this",
    "Help me prioritize my tasks",
    "Turn a goal into small steps",
    "Help me prepare for a conversation",
    "What should I learn next?",
    "Let's explore what's possible",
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

  function showError(text) {
    $("errorBox").textContent = text;
    $("errorBox").classList.remove("hidden");
  }
  function clearError() { $("errorBox").classList.add("hidden"); }
  function setProfileError(text) {
    $("profileError").textContent = text;
    $("profileError").classList.toggle("hidden", !text);
  }
  function toast(text) {
    const node = document.createElement("div");
    node.className = "toast";
    node.textContent = text;
    $("toastRegion").appendChild(node);
    setTimeout(() => node.remove(), 3800);
  }
  function applyTheme(theme) {
    const light = theme === "light";
    document.documentElement.dataset.theme = light ? "light" : "dark";
    const toggle = $("themeToggle");
    const nextMode = light ? "dark" : "light";
    const label = `Switch to ${nextMode} mode`;
    toggle.textContent = light ? "☾" : "☼";
    toggle.title = label;
    toggle.setAttribute("aria-label", label);
    document.querySelector('meta[name="color-scheme"]').content = light ? "light" : "dark";
  }
  function chooseRandom(items, count = items.length) {
    const choices = [...items];
    for (let index = choices.length - 1; index > 0; index--) {
      const swapIndex = Math.floor(Math.random() * (index + 1));
      [choices[index], choices[swapIndex]] = [choices[swapIndex], choices[index]];
    }
    return choices.slice(0, count);
  }
  function setWelcomeHeadline() {
    $("welcomeTitle").textContent = chooseRandom(WELCOME_HEADLINES, 1)[0];
  }
  function renderWelcomeSuggestions(suggestions = chooseRandom(DEFAULT_SUGGESTIONS, 3)) {
    const container = $("suggestions");
    container.replaceChildren();
    for (const suggestion of suggestions) {
      const button = document.createElement("button");
      button.className = "suggestion";
      button.type = "button";
      button.textContent = suggestion;
      button.addEventListener("click", () => {
        $("messageInput").value = suggestion;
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
    const topic = firstLine.length > 72
      ? `${firstLine.slice(0, 69).trimEnd()}…`
      : firstLine;
    if (topic.length < 8) return chooseRandom(DEFAULT_SUGGESTIONS, 3);
    return [
      `Continue exploring: ${topic}`,
      `What's a useful next step for ${topic}?`,
      `Summarize what we've covered about ${topic}`,
    ];
  }
  async function request(url, options = {}) {
    const response = await fetch(url, options);
    const payload = await response.json().catch(() => ({}));
    if (
      response.status === 401 &&
      payload.detail === "Unlock your Mindchan profile to continue."
    ) {
      await showLogin(true);
      setProfileError("Your local session expired. Enter your password to unlock Mindchan.");
    }
    if (!response.ok) throw new Error(payload.detail || `Request failed (${response.status})`);
    return payload;
  }
  async function loadSkills() {
    const {skills} = await request("/api/skills");
    state.skillsCatalog = skills;
    if (state.skillCommand) updateSkillPicker();
  }
  function renderSelectedSkills() {
    const target = $("selectedSkills");
    target.replaceChildren();
    target.classList.toggle("hidden", !state.selectedSkills.length);
    state.selectedSkills.forEach((name) => {
      const chip = document.createElement("span");
      chip.className = "selected-skill-chip";
      chip.setAttribute("role", "listitem");
      const code = document.createElement("code");
      code.textContent = name;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "selected-skill-remove";
      remove.textContent = "×";
      remove.setAttribute("aria-label", `Remove ${name} skill`);
      remove.addEventListener("click", () => {
        state.selectedSkills = state.selectedSkills.filter((skill) => skill !== name);
        renderSelectedSkills();
        if (state.skillCommand) updateSkillPicker();
      });
      chip.append(code, remove);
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
  function renderSkillPicker(query) {
    const target = $("skillPicker");
    target.replaceChildren();
    const normalizedQuery = query.trim().toLowerCase();
    state.skillPickerOptions = state.skillsCatalog.filter((skill) => (
      !state.selectedSkills.includes(skill.name)
      && `${skill.name} ${skill.description}`.toLowerCase().includes(normalizedQuery)
    ));
    if (!state.skillPickerOptions.length) {
      const empty = document.createElement("div");
      empty.className = "skill-picker-empty";
      empty.textContent = "No matching skills.";
      target.appendChild(empty);
    } else {
      state.skillPickerOptions.forEach((skill, index) => {
        const option = document.createElement("div");
        option.className = "skill-option";
        option.id = `skill-option-${skill.name.replace(/[^a-z0-9_-]/gi, "-")}`;
        option.setAttribute("role", "option");
        option.setAttribute("aria-selected", "false");
        option.addEventListener("click", () => selectSkill(skill.name));
        const name = document.createElement("code");
        name.textContent = skill.name;
        const description = document.createElement("span");
        description.textContent = skill.description;
        option.append(name, description);
        target.appendChild(option);
        if (index === state.activeSkillOption) {
          option.classList.add("active");
          option.setAttribute("aria-selected", "true");
        }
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
      start: match.index,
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
  function renderSidebarSkills(names) {
    const target = $("skills");
    target.replaceChildren();
    if (!names.length) {
      const empty = document.createElement("div");
      empty.className = "activity-empty";
      empty.textContent = "Skills load when the task needs them.";
      target.appendChild(empty);
      return;
    }
    names.forEach((name) => {
      const chip = document.createElement("span");
      chip.className = "skill-chip";
      chip.textContent = name;
      target.appendChild(chip);
    });
  }
  function selectSkill(name) {
    const command = state.skillCommand;
    if (!command || state.selectedSkills.includes(name)) return;
    const input = $("messageInput");
    const remainder = input.value.slice(0, command.start) + input.value.slice(command.end);
    state.selectedSkills.push(name);
    renderSelectedSkills();
    renderSidebarSkills(state.selectedSkills);
    input.value = remainder;
    input.setSelectionRange(command.start, command.start);
    input.dispatchEvent(new Event("input", {bubbles: true}));
    input.focus();
  }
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
      const {stopped} = await request(
        `/api/chats/${encodeURIComponent(sessionId)}/stop`,
        {method: "POST"},
      );
      toast(stopped ? "Response stopped" : "The response has already finished");
    } catch (error) {
      showError(error.message);
    } finally {
      $("stopButton").disabled = false;
    }
  }
  function attachmentName(attachment) {
    return attachment.file_name || attachment.name || "Attached file";
  }
  function attachmentMarkup(attachments) {
    if (!attachments || !attachments.length) return null;
    const chips = document.createElement("div");
    chips.className = "attachment-chips";
    for (const attachment of attachments) {
      const chip = document.createElement("div");
      chip.className = "attachment-chip";
      const icon = document.createElement("b");
      icon.textContent = attachment.mime_type?.startsWith("image/") ? "▧" : "⌑";
      const name = document.createElement("span");
      name.textContent = attachmentName(attachment);
      chip.append(icon, name);
      chips.appendChild(chip);
    }
    return chips;
  }
  function setMarkdown(content, html) {
    content.innerHTML = html;
    content.classList.add("markdown");
    const workspacePath = /^(?:[a-zA-Z]:[\\/])?(?:[\w .-]+[\\/])+[\w .-]+\.[a-zA-Z0-9]{1,10}$/;
    for (const code of content.querySelectorAll("code")) {
      if (code.closest("pre") || !workspacePath.test(code.textContent.trim())) continue;
      const path = code.textContent.trim();
      const reference = document.createElement("span");
      reference.className = "file-reference";
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "file-path";
      toggle.textContent = path;
      toggle.title = "Show file actions";
      const menu = document.createElement("span");
      menu.className = "file-menu hidden";
      for (const [action, label] of [
        ["open", "Open"],
        ["reveal", "Show in folder"],
        ["open_with", "Open with…"],
      ]) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = label;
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
  function addMessage(role, text, index, attachments = [], html = null) {
    $("welcome").classList.add("hidden");
    const wrapper = document.createElement("article");
    wrapper.className = `message ${role}`;
    if (index !== undefined) wrapper.dataset.messageIndex = String(index);
    const label = document.createElement("div");
    label.className = "message-label";
    const name = document.createElement("span");
    name.textContent = role === "user" ? "You" : "Mindchan";
    label.appendChild(name);
    const actions = document.createElement("div");
    actions.className = "message-actions";
    if (role === "user" && index !== undefined) {
      const edit = document.createElement("button");
      edit.className = "message-action";
      edit.type = "button";
      edit.textContent = "Edit";
      edit.addEventListener("click", () => beginEdit(index, wrapper));
      actions.appendChild(edit);
    } else if (role === "assistant" && index !== undefined) {
      const copy = document.createElement("button");
      copy.className = "message-action";
      copy.type = "button";
      copy.textContent = "Copy";
      copy.addEventListener("click", async () => {
        try {
          await copyText(state.messages[index]?.content || "");
          toast("Response copied");
        } catch (error) {
          toast(`Could not copy response: ${error.message}`);
        }
      });
      const usage = state.messages[index]?.usage;
      const tokens = document.createElement("button");
      tokens.className = "message-action token-action";
      tokens.type = "button";
      tokens.textContent = tokenActionLabel(usage);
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
    const content = document.createElement("div");
    content.className = "message-content";
    if (html !== null) setMarkdown(content, html);
    else content.textContent = text;
    wrapper.append(label, content);
    const chips = attachmentMarkup(attachments);
    if (chips) wrapper.appendChild(chips);
    if (actions.childElementCount) wrapper.appendChild(actions);
    $("messages").appendChild(wrapper);
    $("messages").scrollTop = $("messages").scrollHeight;
    return content;
  }
  function retryMarkerKey(sessionId) {
    return `mindchan-paused-retry:${sessionId}`;
  }
  function isRetryableProviderError(message) {
    return /upstream provider|routed attempt|fetch failed|ENOTFOUND|ECONNRESET|ETIMEDOUT|\b(?:429|502|503|504)\b/i
      .test(message);
  }
  function retryActions(assistantIndex) {
    return $("messages")
      .querySelector(`[data-message-index="${assistantIndex}"] .message-actions`);
  }
  function clearRetryActions(assistantIndex) {
    const actions = retryActions(assistantIndex);
    actions?.querySelector(".retry-actions")?.remove();
    if (actions) actions.style.opacity = "";
  }
  function addRetryAction(actions, label, handler) {
    const button = document.createElement("button");
    button.className = "message-action";
    button.type = "button";
    button.textContent = label;
    button.addEventListener("click", handler);
    actions.appendChild(button);
  }
  function showRetryChoices(job) {
    const actions = retryActions(job.assistantIndex);
    if (!actions) return;
    clearRetryActions(job.assistantIndex);
    actions.style.opacity = "1";
    const controls = document.createElement("span");
    controls.className = "retry-actions";
    const status = document.createElement("span");
    status.className = "retry-status";
    if (job.isRetrying) {
      status.textContent = "Retrying automatically";
      controls.appendChild(status);
      addRetryAction(controls, "Pause", () => pauseRetry(job));
    } else {
      status.textContent = "Provider unavailable";
      controls.appendChild(status);
      addRetryAction(controls, "Pause", () => pauseRetry(job));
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
    const controls = document.createElement("span");
    controls.className = "retry-actions";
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
      void request(
        `/api/chats/${encodeURIComponent(job.sessionId)}/stop`,
        {method: "POST"},
      ).catch((error) => showError(error.message));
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
    void sendMessage(job.message, {
      editIndex: job.userIndex,
      retryJob: job,
    });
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
      void sendMessage(job.message, {
        editIndex: job.userIndex,
        retryJob: job,
      });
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
      !Number.isInteger(userIndex)
      || userIndex < 0
      || assistantIndex > state.messages.length
      || state.messages.slice(assistantIndex + 1).length
    ) {
      localStorage.removeItem(key);
      return false;
    }
    const userMessage = state.messages[userIndex];
    const assistantMessage = state.messages[assistantIndex];
    if (
      !userMessage
      || userMessage.role !== "user"
      || (assistantMessage && assistantMessage.role !== "assistant")
    ) {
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
    if (!assistantMessage) {
      state.messages.push({role: "assistant", content: ""});
    }
    if (!state.messages[assistantIndex].content) {
      state.messages[assistantIndex].content =
        "Paused after a provider failure. Resume to retry this turn.";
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
      $("messages")
        .querySelector(`[data-message-index="${assistantIndex}"]`)
        ?.remove();
    }
    clearRetryActions(assistantIndex);
    localStorage.removeItem(key);
  }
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

    const bar = $("contextBar");
    bar.replaceChildren();
    bar.classList.toggle("over-limit", Boolean(limit && total > limit));
    bar.setAttribute(
      "aria-label",
      limit
        ? `Estimated context use: ${total.toLocaleString()} of ${limit.toLocaleString()} tokens`
        : `Model context limit unavailable; bar shows the distribution of ${total.toLocaleString()} estimated tokens`,
    );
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
      const segment = document.createElement("span");
      segment.className = `context-segment ${category.color}`;
      segment.style.width = `${width}%`;
      segment.title = `${category.label}: approximately ${category.tokens.toLocaleString()} tokens`;
      bar.appendChild(segment);
      remainingWidth -= width;
    }

    const legend = $("contextLegend");
    legend.replaceChildren();
    for (const category of values) {
      const key = document.createElement("span");
      key.className = "context-key";
      key.title = category.key === "history"
        ? `Continuous inference: prior conversation turns carried into this request; approximately ${category.tokens.toLocaleString()} tokens`
        : `${category.label}: approximately ${category.tokens.toLocaleString()} tokens`;
      const swatch = document.createElement("span");
      swatch.className = `context-swatch ${category.color}`;
      const label = document.createElement("span");
      label.textContent = category.label;
      const count = document.createElement("span");
      count.className = "context-value";
      count.textContent = `~${category.tokens.toLocaleString()}`;
      key.append(swatch, label, count);
      legend.appendChild(key);
    }
  }
  async function loadContext(sessionId = state.sessionId) {
    const context = await request(`/api/chats/${encodeURIComponent(sessionId)}/context`);
    if (state.sessionId === sessionId) renderContext(context);
  }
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
  function addActivitySection(card, labelText, content, code = false) {
    if (content === undefined || content === null || content === "") return;
    const section = document.createElement("section");
    section.className = "activity-section";
    const label = document.createElement("div");
    label.className = "activity-section-label";
    label.textContent = labelText;
    const value = document.createElement(code ? "pre" : "div");
    value.className = code ? "activity-code" : "activity-value";
    value.textContent = content;
    section.append(label, value);
    card.querySelector(".activity-body-inner").appendChild(section);
  }
  function activityStatusText(status) {
    if (status === "complete") return "Completed";
    if (status === "error") return "Failed";
    return "In progress";
  }
  function updateActivityStatus(card, status) {
    card.classList.remove("active", "complete", "error");
    card.classList.add(status);
    const icon = card.querySelector(".activity-status-icon");
    icon.textContent = status === "complete" ? "✓" : status === "error" ? "!" : "◌";
    icon.classList.toggle("step-spinner", status === "active");
    card.querySelector(".activity-status-text").textContent = activityStatusText(status);
    card.open = status === "active";
  }
  function addActivity(target, event) {
    const empty = target.querySelector(".activity-empty");
    if (empty) target.replaceChildren();
    const kind = event.tool ? "tool" : "reasoning";
    const status = event.state === "error"
      ? "error"
      : event.state === "complete" ? "complete" : "active";
    const card = document.createElement("details");
    card.className = `activity-card ${status}`;
    card.dataset.activityKind = kind;
    if (event.tool) card.dataset.tool = event.tool;
    card.open = status === "active";

    const summary = document.createElement("summary");
    summary.className = "activity-summary";
    const main = document.createElement("span");
    main.className = "activity-summary-main";
    const kindIcon = document.createElement("span");
    kindIcon.className = "activity-kind-icon";
    kindIcon.textContent = kind === "tool" ? "⌘" : "✦";
    const titleWrap = document.createElement("span");
    titleWrap.className = "activity-title-wrap";
    const kindLabel = document.createElement("span");
    kindLabel.className = "activity-kind-label";
    kindLabel.textContent = kind === "tool" ? "Tool call" : "Reasoning";
    const title = document.createElement("span");
    title.className = "activity-title";
    title.textContent = event.title || "Working";
    titleWrap.append(kindLabel, title);
    main.append(kindIcon, titleWrap);
    if (event.tool) {
      const toolName = document.createElement("span");
      toolName.className = "activity-tool-name";
      toolName.textContent = event.tool.replace(/_/g, " ");
      main.appendChild(toolName);
    }
    const statusBadge = document.createElement("span");
    statusBadge.className = "activity-status";
    const statusIcon = document.createElement("span");
    statusIcon.className = "activity-status-icon";
    statusIcon.textContent = status === "complete" ? "✓" : status === "error" ? "!" : "◌";
    if (status === "active") statusIcon.classList.add("step-spinner");
    const statusText = document.createElement("span");
    statusText.className = "activity-status-text";
    statusText.textContent = activityStatusText(status);
    statusBadge.append(statusIcon, statusText);
    summary.append(main, statusBadge);

    const body = document.createElement("div");
    body.className = "activity-body";
    const bodyInner = document.createElement("div");
    bodyInner.className = "activity-body-inner";
    body.appendChild(bodyInner);
    card.append(summary, body);
    target.appendChild(card);

    if (kind === "tool") {
      if (status === "active") {
        addActivitySection(
          card,
          "Input",
          event.detail ? formatActivityDetail(event.detail) : "No input details provided.",
          true,
        );
      } else {
        if (event.detail) addActivitySection(card, "Output", event.detail, true);
        addActivitySection(card, "Execution result", event.title || activityStatusText(status));
      }
    } else if (status === "active") {
      addActivitySection(card, "Reasoning", event.detail || event.title || "Working");
    } else {
      addActivitySection(card, "Execution result", event.title || activityStatusText(status));
    }
    return card;
  }
  function completeActivity(card, event) {
    const status = event.state === "error" ? "error" : "complete";
    updateActivityStatus(card, status);
    if (card.dataset.activityKind === "tool") {
      if (event.detail) addActivitySection(card, "Output", event.detail, true);
    } else if (event.detail) {
      addActivitySection(card, "Reasoning", event.detail);
    }
    addActivitySection(
      card,
      "Execution result",
      event.title || activityStatusText(status),
    );
  }
  function activeActivity(target, kind, tool) {
    return Array.from(target.querySelectorAll(".activity-card.active"))
      .reverse()
      .find((card) => card.dataset.activityKind === kind
        && (kind !== "tool" || card.dataset.tool === tool));
  }
  function recordActivity(target, event) {
    const kind = event.tool ? "tool" : "reasoning";
    const terminal = event.state === "complete" || event.state === "error";
    if (terminal) {
      const active = activeActivity(target, kind, event.tool);
      if (active) completeActivity(active, event);
      else addActivity(target, event);
      return;
    }
    const activeReasoning = Array.from(target.querySelectorAll(
      '.activity-card.active[data-activity-kind="reasoning"]',
    ));
    activeReasoning.forEach((card) => completeActivity(card, {
      state: "complete",
      title: `Continued to ${event.title || "the next step"}`,
    }));
    addActivity(target, event);
  }
  function recordWorkflow(event) {
    if (state.currentWorkflow) recordActivity(state.currentWorkflow, event);
    recordActivity($("activity"), event);
    if (event.skill) {
      const names = Array.from($("skills").querySelectorAll(".skill-chip"))
        .map((chip) => chip.textContent);
      if (!names.includes(event.skill)) names.push(event.skill);
      renderSidebarSkills(names);
    }
    if (
      event.state === "error"
      || event.title === "Response complete"
      || event.title === "Response stopped"
    ) finishWorkflowTimer();
  }
  function updateWorkflowTimer(timer, startedAt) {
    const elapsed = Math.max(0, Math.floor(Date.now() / 1000 - startedAt));
    timer.textContent = `Reasoning ${elapsed}s`;
    timer.dataset.elapsed = elapsed;
  }
  function finishWorkflowTimer() {
    if (state.workflowTimerInterval) {
      clearInterval(state.workflowTimerInterval);
      state.workflowTimerInterval = null;
    }
    const timer = state.currentWorkflow?.querySelector(".workflow-timer");
    if (!timer) return;
    if (state.workflowStartedAt !== null) {
      updateWorkflowTimer(timer, state.workflowStartedAt);
    }
    const elapsed = Number(timer.dataset.elapsed || 0);
    timer.textContent = `Reasoned for ${elapsed}s`;
    state.workflowStartedAt = null;
  }
  function resolveApprovalCard(card, message) {
    card.classList.add("approval-resolved");
    card.querySelector(".approval-state").textContent = message;
    card.querySelector(".approval-actions")?.remove();
  }
  function addApprovalCard(approval) {
    const existing = document.querySelector(
      `[data-approval-id="${approval.id}"]`,
    );
    if (existing) return existing;
    const target = state.currentWorkflow || $("activity");
    target.querySelector(".activity-empty")?.remove();

    const card = document.createElement("section");
    card.className = "approval-card";
    card.dataset.approvalId = approval.id;
    const heading = document.createElement("strong");
    heading.textContent = `Mindchan wants to ${approval.tool.replace(/_/g, " ")}`;
    const note = document.createElement("p");
    note.textContent = [
      approval.description,
      "Approval applies once; it does not elevate Windows access or override Mindchan's path and network restrictions.",
    ].filter(Boolean).join(" ");
    const details = document.createElement("pre");
    details.className = "approval-details";
    details.textContent = JSON.stringify(approval.arguments, null, 2);
    const status = document.createElement("div");
    status.className = "approval-state";
    status.setAttribute("role", "status");
    status.textContent = "Waiting for your decision";
    const actions = document.createElement("div");
    actions.className = "approval-actions";
    const approve = document.createElement("button");
    approve.type = "button";
    approve.textContent = "Approve once";
    const deny = document.createElement("button");
    deny.type = "button";
    deny.textContent = "Deny";
    actions.append(approve, deny);
    card.append(heading, note, details, status, actions);

    const decide = async (approved) => {
      approve.disabled = true;
      deny.disabled = true;
      try {
        await request(
          `/api/chats/${encodeURIComponent(state.sessionId)}`
            + `/approvals/${encodeURIComponent(approval.id)}`,
          {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({approved}),
          },
        );
        resolveApprovalCard(
          card,
          approved ? "Approved for this action only." : "Denied.",
        );
      } catch (error) {
        showError(error.message);
        approve.disabled = false;
        deny.disabled = false;
      }
    };
    approve.addEventListener("click", () => decide(true));
    deny.addEventListener("click", () => decide(false));
    target.appendChild(card);
    return card;
  }
  function syncPendingApprovals(approvals) {
    const pendingIds = new Set(approvals.map((approval) => approval.id));
    for (const card of document.querySelectorAll(
      ".approval-card:not(.approval-resolved)",
    )) {
      if (!pendingIds.has(card.dataset.approvalId)) {
        resolveApprovalCard(card, "Resolved in another view.");
      }
    }
    approvals.forEach(addApprovalCard);
  }
  function beginWorkflow(assistantMessage, startedAt = Date.now() / 1000) {
    if (state.workflowTimerInterval) clearInterval(state.workflowTimerInterval);
    const log = document.createElement("div");
    log.className = "workflow-log";
    const heading = document.createElement("div");
    heading.className = "workflow-heading";
    const title = document.createElement("span");
    title.textContent = "Workflow";
    const timer = document.createElement("span");
    timer.className = "workflow-timer";
    heading.append(title, timer);
    log.appendChild(heading);
    assistantMessage.parentElement.insertBefore(log, assistantMessage);
    state.currentWorkflow = log;
    const startedAtSeconds = startedAt > 1e12 ? startedAt / 1000 : startedAt;
    state.workflowStartedAt = startedAtSeconds;
    updateWorkflowTimer(timer, startedAtSeconds);
    state.workflowTimerInterval = setInterval(
      () => updateWorkflowTimer(timer, startedAtSeconds),
      1000,
    );
    $("activity").replaceChildren();
    renderSidebarSkills([]);
  }
  async function loadModels(selected) {
    state.contextWindows = {};
    try {
      const {models, context_windows: contextWindows = {}} = await request("/api/models");
      state.contextWindows = contextWindows;
      const select = $("modelSelect");
      select.replaceChildren();
      for (const id of models) {
        const option = document.createElement("option");
        option.value = id;
        option.textContent = id;
        select.appendChild(option);
      }
      if (!models.includes(selected)) {
        const option = document.createElement("option");
        option.value = selected;
        option.textContent = selected;
        select.prepend(option);
      }
      select.value = selected;
      state.model = select.value;
      if (state.contextData) renderContext(state.contextData);
    } catch (error) {
      toast(error.message);
      $("modelSelect").replaceChildren();
      const option = document.createElement("option");
      option.value = selected;
      option.textContent = selected;
      $("modelSelect").appendChild(option);
    }
  }
  async function loadChats() {
    const {chats} = await request("/api/chats");
    const list = $("chatList");
    list.replaceChildren();
    for (const chat of chats) {
      const row = document.createElement("div");
      row.className = `chat-row${chat.session_id === state.sessionId ? " active" : ""}`;
      const button = document.createElement("button");
      button.className = "chat-link";
      button.textContent = chat.active ? `${chat.title} · Working` : chat.title;
      button.title = chat.title;
      button.addEventListener("click", () => openChat(chat));
      const remove = document.createElement("button");
      remove.className = "row-action";
      remove.type = "button";
      remove.textContent = "×";
      remove.title = "Delete conversation";
      remove.setAttribute("aria-label", `Delete ${chat.title}`);
      remove.addEventListener("click", async (event) => {
        event.stopPropagation();
        if (!confirm(`Delete “${chat.title}” and its conversation history?`)) return;
        try {
          await request(`/api/chats/${encodeURIComponent(chat.session_id)}`, {method: "DELETE"});
          if (state.sessionId === chat.session_id) startNewChat();
          await loadChats();
          toast("Conversation deleted");
        } catch (error) { showError(error.message); }
      });
      row.append(button, remove);
      list.appendChild(row);
    }
    if (!state.messages.length) await loadWelcomeSuggestions(chats);
  }
  async function loadWelcomeSuggestions(chats) {
    const requestVersion = ++state.welcomeRequestVersion;
    const sessionId = state.sessionId;
    const previousChat = chats.find((chat) => chat.session_id !== sessionId);
    if (!previousChat) {
      renderWelcomeSuggestions();
      return;
    }
    try {
      const {messages} = await request(
        `/api/chats/${encodeURIComponent(previousChat.session_id)}/messages`,
      );
      if (
        state.welcomeRequestVersion !== requestVersion
        || state.sessionId !== sessionId
        || state.messages.length
      ) return;
      renderWelcomeSuggestions(suggestionsForMessages(messages));
    } catch (error) {
      if (
        state.welcomeRequestVersion !== requestVersion
        || state.sessionId !== sessionId
        || state.messages.length
      ) return;
      renderWelcomeSuggestions();
      toast(`Could not load tailored suggestions: ${error.message}`);
    }
  }
  async function openChat(chat) {
    if (state.busy) return;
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
      $("activity").innerHTML = '<div class="activity-empty">The agent’s steps will appear here as it works.</div>';
      state.currentWorkflow = null;
      if (!restoredPausedRetry && (run.active || run.workflow_events.length || run.pending_approvals?.length)) {
        watchBackgroundRun(state.sessionId, run);
      }
      await loadChats();
    } catch (error) { showError(error.message); }
  }
  function watchBackgroundRun(sessionId, snapshot) {
    let workflowEvents = snapshot.workflow_events.slice();
    let workflowCursor = snapshot.workflow_cursor;
    let textCursor = snapshot.text_cursor;
    let assistantIndex = state.messages.length - 1;
    if (assistantIndex < 0 || state.messages[assistantIndex].role !== "assistant") {
      assistantIndex = state.messages.length;
      state.messages.push({
        role: "assistant",
        content: snapshot.partial_text || "",
        html: null,
      });
    } else if (snapshot.active && snapshot.partial_text) {
      state.messages[assistantIndex].content = snapshot.partial_text;
      state.messages[assistantIndex].html = null;
    }
    renderMessages();
    const answer = $("messages")
      .querySelector(`[data-message-index="${assistantIndex}"] .message-content`);
    const replayWorkflow = () => {
      beginWorkflow(answer, snapshot.started_at || undefined);
      workflowEvents.forEach(recordWorkflow);
    };
    if (snapshot.active || workflowEvents.length) replayWorkflow();
    syncPendingApprovals(snapshot.pending_approvals || []);
    if (!snapshot.active) return;

    state.activeSessionId = sessionId;
    setBusy(true);
    if (!workflowEvents.length) {
      $("activity").innerHTML = '<div class="activity-empty">This response is continuing in the background.</div>';
    }
    const checkRun = async () => {
      try {
        const update = await request(
          `/api/chats/${encodeURIComponent(sessionId)}/run?after=${workflowCursor}&text_after=${textCursor}`,
        );
        if (state.sessionId !== sessionId) return;
        update.workflow_events.forEach((event) => {
          workflowEvents.push(event);
          recordWorkflow(event);
        });
        syncPendingApprovals(update.pending_approvals || []);
        workflowCursor = update.workflow_cursor;
        if (update.partial_text) {
          state.messages[assistantIndex].content += update.partial_text;
          state.messages[assistantIndex].html = null;
          answer.textContent += update.partial_text;
        }
        textCursor = update.text_cursor;
        if (update.active) {
          state.backgroundRunTimer = setTimeout(checkRun, 1500);
          return;
        }
        const [{messages}, context] = await Promise.all([
          request(`/api/chats/${encodeURIComponent(sessionId)}/messages`),
          request(`/api/chats/${encodeURIComponent(sessionId)}/context`),
        ]);
        if (state.sessionId !== sessionId) return;
        state.messages = messages;
        renderMessages();
        const completedAssistantIndex = state.messages
          .map((message) => message.role)
          .lastIndexOf("assistant");
        if (completedAssistantIndex >= 0) {
          const completedAnswer = $("messages")
            .querySelector(`[data-message-index="${completedAssistantIndex}"] .message-content`);
          replayWorkflowFor(completedAnswer, workflowEvents, snapshot.started_at);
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
    state.backgroundRunTimer = setTimeout(checkRun, 1500);
  }
  function replayWorkflowFor(answer, events, startedAt) {
    beginWorkflow(answer, startedAt || undefined);
    events.forEach(recordWorkflow);
  }
  async function loadMemories() {
    const {memories} = await request("/api/memories");
    const target = $("memories");
    target.replaceChildren();
    $("memoryCount").textContent = memories.length ? String(memories.length) : "";
    if (!memories.length) {
      target.innerHTML = '<div class="activity-empty">Ask Mindchan to remember something useful.</div>';
      return;
    }
    for (const memory of memories) {
      const row = document.createElement("div");
      row.className = "memory-row";
      const text = document.createElement("span");
      text.textContent = memory.content;
      const remove = document.createElement("button");
      remove.className = "memory-delete";
      remove.textContent = "×";
      remove.title = "Delete memory";
      remove.setAttribute("aria-label", "Delete saved memory");
      remove.addEventListener("click", async () => {
        try {
          await request(`/api/memories/${memory.id}`, {method: "DELETE"});
          await loadMemories();
          toast("Memory deleted");
        } catch (error) { showError(error.message); }
      });
      row.append(text, remove);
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
      const chip = document.createElement("div");
      chip.className = "pending-file";
      const name = document.createElement("span");
      name.textContent = file.file_name;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "×";
      remove.setAttribute("aria-label", `Remove ${file.file_name}`);
      remove.addEventListener("click", () => {
        state.pendingAttachments.splice(index, 1);
        renderPendingAttachments();
      });
      chip.append(name, remove);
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
    const existing = state.pendingAttachments.length;
    if (existing + files.length > MAX_FILES) {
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
        (total, attachment) => total + Math.floor(attachment.data.length * 3 / 4),
        0,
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
    if (!state.pendingAttachments.length) return [];
    return state.pendingAttachments.map(({file_name, mime_type}) => ({file_name, mime_type}));
  }
  async function sendMessage(text, options = {}) {
    if (state.busy || !text.trim()) return;
    if (!options.retryJob && state.retryJob) {
      toast("Pause the retry before sending another message.");
      return;
    }
    const selectedSkills = options.retryJob?.selectedSkills
      || options.selectedSkills
      || [];
    if (options.fromComposer) {
      $("messageInput").value = "";
      $("messageInput").style.height = "auto";
      state.selectedSkills = [];
      state.skillCommand = null;
      state.skillPickerDismissed = false;
      renderSelectedSkills();
      closeSkillPicker();
    }
    if (!options.retryJob) discardPausedRetryBeforeNewMessage();
    clearError();
    const message = text.trim();
    const editIndex = options.editIndex;
    const previousAttachments = editIndex === undefined
      ? []
      : state.messages[editIndex]?.attachments || [];
    const attachments = state.pendingAttachments.slice();
    const retainedAttachments = editIndex === undefined
      ? attachments
      : attachments.length ? attachments : null;
    const visibleAttachments = editIndex === undefined
      ? displayAttachments()
      : [...previousAttachments, ...displayAttachments()];
    if (editIndex !== undefined) {
      state.messages = state.messages.slice(0, editIndex);
      $("messages").querySelectorAll(".message").forEach((node) => {
        if (Number(node.dataset.messageIndex) >= editIndex) node.remove();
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
      if (userContent.isConnected) setMarkdown(userContent, html);
      if (
        state.sessionId === messageSessionId
        && state.messages[messageIndex] === userMessageState
      ) userMessageState.html = html;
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
        model: $("modelSelect").value || state.model,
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
            $("messages").scrollTop = $("messages").scrollHeight;
          } else if (event.type === "workflow") {
            recordWorkflow(event);
          } else if (event.type === "approval_required") {
            addApprovalCard(event.approval);
          } else if (event.type === "markdown") {
            setMarkdown(answer, event.html);
            state.messages[assistantIndex].html = event.html;
          } else if (event.type === "done") {
            responseCompleted = true;
            renderContext(event.context);
            const usage = event.usage;
            if (usage) {
              state.messages[assistantIndex].usage = usage;
              const tokenButton = answer.parentElement.querySelector(".token-action");
              tokenButton.textContent = tokenActionLabel(usage);
              tokenButton.title =
                `Input: ${usage.input_tokens.toLocaleString()}, output: ${usage.output_tokens.toLocaleString()}`;
            }
          } else if (event.type === "error") {
            showError(event.message);
            recordWorkflow({state: "error", title: "The agent could not complete this turn"});
            retryAfterAttempt = handleProviderFailure(
              event.message,
              messageIndex,
              assistantIndex,
              options.retryJob,
              selectedSkills,
            );
          }
        }
      }
      await Promise.all([loadChats(), loadMemories()]);
      if (responseCompleted && state.mode === "code") await refreshWorkspace();
    } catch (error) {
      showError(error.message);
      recordWorkflow({state: "error", title: error.message});
      retryAfterAttempt = handleProviderFailure(
        error.message,
        messageIndex,
        assistantIndex,
        options.retryJob,
        selectedSkills,
      );
    } finally {
      if (options.retryJob) options.retryJob.attemptInProgress = false;
      if (state.activeSessionId === messageSessionId) state.activeSessionId = null;
      setBusy(false);
      if (responseCompleted && options.retryJob) {
        clearRetryJob(options.retryJob);
      } else if (retryAfterAttempt) {
        scheduleRetry(retryAfterAttempt);
      }
      $("messageInput").focus();
    }
  }
  function startNewChat() {
    if (state.busy) return;
    if (state.retryJob) pauseRetry(state.retryJob);
    state.sessionId = createSessionId();
    state.messages = [];
    state.currentWorkflow = null;
    setWelcomeHeadline();
    renderWelcomeSuggestions();
    $("chatTitle").textContent = "New chat";
    renderContext(null);
    $("activity").innerHTML = '<div class="activity-empty">The agent’s steps will appear here as it works.</div>';
    renderMessages();
    loadChats();
    loadContext().catch((error) => showError(error.message));
  }
  async function saveProvider(event) {
    event.preventDefault();
    clearError();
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
          model: $("modelName").value,
        }),
      });
      state.configured = true;
      state.hasProvider = true;
      state.model = result.model;
      state.baseUrl = $("baseUrl").value;
      $("setup").classList.add("hidden");
      $("apiKey").value = "";
      $("closeSetup").classList.remove("hidden");
      await loadModels(state.model);
      await loadContext();
      toast("Provider saved to your OS credential store");
    } catch (error) {
      showError(error.message);
      toast(error.message);
    } finally {
      button.disabled = false;
      button.textContent = "Save and connect";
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
      toast(`Permission mode set to ${result.permission}`);
    } catch (error) {
      event.target.value = state.permission;
      showError(error.message);
    } finally {
      event.target.disabled = false;
    }
  }
  function cancelProviderEdit() {
    $("baseUrl").value = state.baseUrl || "https://api.openai.com/v1";
    $("modelName").value = state.model;
    $("apiKey").value = "";
    $("setup").classList.add("hidden");
  }
  function setProfileMode(mode, profile = null) {
    state.profileMode = mode;
    const creating = mode === "create";
    $("profileTitle").textContent = creating ? "Welcome to Mindchan" : "Your profile";
    $("profileDescription").textContent = creating
      ? "Create a local profile to personalize Mindchan. Your profile stays in this dashboard's local database."
      : "Update the profile Mindchan uses for personalization and local memory.";
    $("loginForm").classList.add("hidden");
    $("profileForm").classList.remove("hidden");
    $("createPasswordField").classList.toggle("hidden", !creating);
    $("confirmPasswordField").classList.toggle("hidden", !creating);
    $("currentPasswordField").classList.toggle("hidden", creating);
    $("newPasswordField").classList.toggle("hidden", creating);
    $("createPassword").required = creating;
    $("confirmPassword").required = creating;
    $("currentPassword").required = false;
    $("newPassword").required = false;
    $("saveProfileButton").textContent = creating ? "Create profile" : "Save profile";
    $("logoutButton").classList.toggle("hidden", creating);
    $("closeProfileButton").classList.toggle("hidden", creating);
    $("profileName").value = profile?.display_name || "";
    $("profileGithub").value = profile?.github_account || "";
    $("profilePronouns").value = profile?.pronouns || "";
    $("profileHobbies").value = profile?.hobbies || "";
    $("profileObjective").value = profile?.objective || "";
    $("customObjective").value = profile?.custom_objective || "";
    updateCustomObjective();
    $("loginPassword").value = "";
    $("createPassword").value = "";
    $("confirmPassword").value = "";
    $("currentPassword").value = "";
    $("newPassword").value = "";
    setProfileError("");
    $("profileSetup").classList.remove("hidden");
  }
  function updateCustomObjective() {
    const custom = $("profileObjective").value === "custom";
    $("customObjectiveField").classList.toggle("hidden", !custom);
    $("customObjective").required = custom;
  }
  async function showLogin(profileExists) {
    state.authenticated = false;
    $("profileButton").classList.add("hidden");
    $("app").setAttribute("aria-hidden", "true");
    $("profileTitle").textContent = profileExists ? "Welcome back" : "Welcome to Mindchan";
    $("profileDescription").textContent = profileExists
      ? "Enter your local password to unlock your Mindchan dashboard."
      : "Create a local profile to personalize Mindchan. Your profile stays in this dashboard's local database.";
    $("profileForm").classList.add("hidden");
    $("loginForm").classList.toggle("hidden", !profileExists);
    $("logoutButton").classList.add("hidden");
    $("closeProfileButton").classList.add("hidden");
    $("profileSetup").classList.remove("hidden");
    $("loginPassword").value = "";
    setProfileError("");
    if (!profileExists) setProfileMode("create");
  }
  function renderFileTree() {
    const tree = $("fileTree");
    tree.replaceChildren();
    const rootEntries = state.workspaceDirectories.get(".");
    if (!rootEntries) {
      if (state.loadingDirectories.has(".")) {
        const loading = document.createElement("div");
        loading.className = "explorer-loading";
        loading.textContent = "Loading project files…";
        tree.appendChild(loading);
      }
      return;
    }
    if (!rootEntries.length) {
      const empty = document.createElement("div");
      empty.className = "explorer-loading";
      empty.textContent = "This workspace is empty.";
      tree.appendChild(empty);
      return;
    }
    renderDirectoryEntries(tree, rootEntries, 0);
    if (state.truncatedDirectories.has(".")) {
      const truncated = document.createElement("div");
      truncated.className = "explorer-loading";
      truncated.textContent = "Showing the first 2,000 items.";
      tree.appendChild(truncated);
    }
  }
  function renderDirectoryEntries(container, entries, depth) {
    for (const entry of entries) {
      const item = document.createElement("div");
      const row = document.createElement("button");
      row.type = "button";
      row.className = `tree-row${entry.is_dir ? " directory" : " file"}${state.selectedFilePath === entry.path ? " selected" : ""}`;
      row.style.setProperty("--tree-depth", String(depth));
      row.setAttribute("role", "treeitem");
      row.setAttribute("aria-level", String(depth + 1));
      if (entry.is_dir) row.setAttribute("aria-expanded", String(state.expandedDirectories.has(entry.path)));
      if (!entry.is_dir) row.setAttribute("aria-selected", String(state.selectedFilePath === entry.path));
      const caret = document.createElement("span");
      caret.className = "tree-caret";
      caret.textContent = entry.is_dir
        ? (state.expandedDirectories.has(entry.path) ? "⌄" : "›")
        : "";
      const icon = document.createElement("span");
      icon.className = "tree-icon";
      icon.textContent = entry.is_dir ? "▰" : fileTypeLabel(entry.extension);
      const name = document.createElement("span");
      name.className = "tree-name";
      name.textContent = entry.name;
      row.append(caret, icon, name);
      row.addEventListener("click", async () => {
        if (!entry.is_dir) {
          await selectWorkspaceFile(entry.path);
          return;
        }
        if (state.expandedDirectories.has(entry.path)) {
          state.expandedDirectories.delete(entry.path);
          renderFileTree();
          return;
        }
        state.expandedDirectories.add(entry.path);
        renderFileTree();
        if (!state.workspaceDirectories.has(entry.path)) {
          await loadWorkspaceDirectory(entry.path);
        }
      });
      item.appendChild(row);
      if (entry.is_dir && state.expandedDirectories.has(entry.path)) {
        const children = document.createElement("div");
        children.className = "tree-children";
        children.setAttribute("role", "group");
        if (state.loadingDirectories.has(entry.path)) {
          const loading = document.createElement("div");
          loading.className = "explorer-loading";
          loading.textContent = "Loading…";
          children.appendChild(loading);
        } else if (state.workspaceDirectories.has(entry.path)) {
          const nested = state.workspaceDirectories.get(entry.path);
          if (nested.length) renderDirectoryEntries(children, nested, depth + 1);
          else {
            const empty = document.createElement("div");
            empty.className = "explorer-loading";
            empty.textContent = "Empty folder";
            children.appendChild(empty);
          }
          if (state.truncatedDirectories.has(entry.path)) {
            const truncated = document.createElement("div");
            truncated.className = "explorer-loading";
            truncated.textContent = "Showing the first 2,000 items.";
            children.appendChild(truncated);
          }
        }
        item.appendChild(children);
      }
      container.appendChild(item);
    }
  }
  function fileTypeLabel(extension) {
    const labels = {
      py: "PY", js: "JS", jsx: "JS", ts: "TS", tsx: "TS", html: "HTM",
      css: "CSS", scss: "CSS", json: "{}", md: "MD", yaml: "YML", yml: "YML",
      toml: "TOML", xml: "XML", sql: "SQL", sh: "SH", go: "GO", rs: "RS",
    };
    return labels[extension] || (extension ? extension.slice(0, 4).toUpperCase() : "TXT");
  }
  async function loadWorkspaceDirectory(path, rerender = true) {
    if (state.loadingDirectories.has(path)) return;
    state.loadingDirectories.add(path);
    if (rerender) renderFileTree();
    try {
      const query = new URLSearchParams({path});
      const result = await request(`/api/workspace/tree?${query}`);
      state.workspaceDirectories.set(path, result.entries);
      if (result.truncated) state.truncatedDirectories.add(path);
      else state.truncatedDirectories.delete(path);
      if (path === ".") $("treeError").classList.add("hidden");
    } catch (error) {
      if (path === ".") {
        $("treeError").textContent = error.message;
        $("treeError").classList.remove("hidden");
      } else {
        toast(error.message);
      }
      state.workspaceDirectories.set(path, []);
    } finally {
      state.loadingDirectories.delete(path);
      if (rerender) renderFileTree();
    }
  }
  async function refreshWorkspace() {
    if (state.mode !== "code" || !state.codeDirectory) return;
    state.workspaceDirectories.clear();
    state.expandedDirectories = new Set(["."]);
    state.loadingDirectories.clear();
    state.truncatedDirectories.clear();
    $("treeError").classList.add("hidden");
    renderFileTree();
    await loadWorkspaceDirectory(".", false);
    if (state.selectedFilePath) {
      const segments = state.selectedFilePath.split("/");
      for (let index = 1; index < segments.length; index++) {
        const parent = segments.slice(0, index).join("/");
        state.expandedDirectories.add(parent);
        await loadWorkspaceDirectory(parent, false);
      }
    }
    renderFileTree();
    if (state.selectedFilePath) await loadWorkspaceFile(state.selectedFilePath);
  }
  function toggleWorkspaceFolderForm() {
    const form = $("workspaceFolderForm");
    const opening = form.classList.contains("hidden");
    form.classList.toggle("hidden", !opening);
    $("treeError").classList.add("hidden");
    if (!opening) {
      $("workspaceFolderName").value = "";
    } else {
      $("workspaceFolderName").focus();
    }
  }
  async function submitWorkspaceFolder(event) {
    event.preventDefault();
    if (!state.codeDirectory) return;
    const name = $("workspaceFolderName").value.trim();
    const button = $("confirmWorkspaceFolder");
    if (!name) {
      $("treeError").textContent = "Enter a name for the new folder.";
      $("treeError").classList.remove("hidden");
      return;
    }
    button.disabled = true;
    try {
      await createFolderAt(state.codeDirectory, name);
      $("workspaceFolderForm").classList.add("hidden");
      $("workspaceFolderName").value = "";
      await refreshWorkspace();
      toast(`Created ${name}`);
    } catch (error) {
      $("treeError").textContent = error.message;
      $("treeError").classList.remove("hidden");
    } finally {
      button.disabled = false;
    }
  }
  function languageForPath(path) {
    const extension = path.split(".").pop().toLowerCase();
    const languages = {
      py: "python", js: "javascript", jsx: "javascript", mjs: "javascript", cjs: "javascript",
      ts: "typescript", tsx: "typescript", html: "html", htm: "html", xml: "html",
      css: "css", scss: "css", json: "json", md: "markdown", markdown: "markdown",
      yaml: "yaml", yml: "yaml", toml: "toml", sh: "shell", bash: "shell",
      sql: "sql", go: "go", rs: "rust", java: "java", c: "c", h: "c", cpp: "cpp",
    };
    return languages[extension] || "text";
  }
  function escapeHtml(text) {
    return text.replace(/[&<>"']/g, (character) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[character]);
  }
  function highlightSource(content, language) {
    const lineComment = ["python", "yaml", "toml", "shell"].includes(language)
      ? "#[^\\n]*"
      : language === "sql" ? "--[^\\n]*"
        : ["javascript", "typescript", "css", "go", "rust", "java", "c", "cpp"].includes(language)
          ? "\\/\\/[^\\n]*|\\/\\*[\\s\\S]*?\\*\\/"
          : ["html", "markdown"].includes(language) ? "<!--[\\s\\S]*?-->" : "(?!)";
    const tag = language === "html" ? "<\\/?[A-Za-z][A-Za-z0-9:-]*" : "(?!)";
    const strings = `"(?:\\\\.|[^"\\\\])*"|'(?:\\\\.|[^'\\\\])*'`;
    const keywords = language === "json"
      ? "true|false|null"
      : "as|async|await|break|case|catch|class|const|continue|def|else|elif|export|extends|false|finally|for|from|function|if|import|in|interface|let|new|null|of|return|self|static|super|switch|this|throw|true|try|type|var|while|with|yield";
    const tokens = new RegExp(
      `(${lineComment})|(${tag})|(${strings})|(\\b(?:${keywords})\\b)|(\\b\\d+(?:\\.\\d+)?\\b)`,
      "g",
    );
    let output = "";
    let previous = 0;
    for (const match of content.matchAll(tokens)) {
      output += escapeHtml(content.slice(previous, match.index));
      const type = match[1] ? "comment"
        : match[2] ? "tag"
          : match[3] ? "string"
            : match[4] ? "keyword"
              : "number";
      output += `<span class="syntax-${type}">${escapeHtml(match[0])}</span>`;
      previous = match.index + match[0].length;
    }
    return output + escapeHtml(content.slice(previous));
  }
  async function selectWorkspaceFile(path) {
    state.selectedFilePath = path;
    renderFileTree();
    await loadWorkspaceFile(path);
  }
  async function loadWorkspaceFile(path) {
    const version = ++state.previewRequestVersion;
    $("previewFileName").textContent = workspaceName(path);
    $("previewFilePath").textContent = path;
    $("previewError").classList.add("hidden");
    $("previewEmptyState").classList.add("hidden");
    $("previewCode").classList.add("hidden");
    try {
      const query = new URLSearchParams({path});
      const result = await request(`/api/workspace/file?${query}`);
      if (version !== state.previewRequestVersion) return;
      const language = languageForPath(path);
      $("previewSource").innerHTML = highlightSource(result.content, language);
      $("previewSource").setAttribute("data-language", language);
      $("previewLineNumbers").textContent = result.content
        .split("\n")
        .map((_, index) => String(index + 1))
        .join("\n");
      $("previewFileName").textContent = result.name || workspaceName(path);
      $("previewCode").classList.remove("hidden");
    } catch (error) {
      if (version !== state.previewRequestVersion) return;
      $("previewError").textContent = error.message;
      $("previewError").classList.remove("hidden");
    }
  }
  function workspaceName(path) {
    return path.split(/[\\/]+/).filter(Boolean).pop() || path;
  }
  function showSelectedWorkspace(path) {
    state.pendingWorkspace = path || null;
    $("selectedCodeDir").textContent = path || "Choose a folder on this computer.";
    $("confirmCodeDirButton").disabled = !path;
    $("createSelectedWorkspaceFolder").disabled = !path;
  }
  function applyMode(mode, codeDirectory) {
    const previousMode = state.mode;
    const wasCodeMode = previousMode === "code";
    state.mode = mode === "code" ? "code" : "normal";
    state.codeDirectory = state.mode === "code" ? (codeDirectory || null) : null;
    const app = $("app");
    const codeMode = state.mode === "code";
    if (codeMode && !wasCodeMode) {
      state.sidebarWasCollapsed = app.classList.contains("sidebar-collapsed");
      state.drawerWasCollapsed = $("drawer").classList.contains("collapsed");
      app.classList.remove("sidebar-collapsed");
      $("drawer").classList.remove("collapsed");
      app.classList.remove("drawer-collapsed");
    } else if (!codeMode && wasCodeMode) {
      app.classList.toggle("sidebar-collapsed", Boolean(state.sidebarWasCollapsed));
      $("drawer").classList.toggle("collapsed", Boolean(state.drawerWasCollapsed));
      app.classList.toggle("drawer-collapsed", Boolean(state.drawerWasCollapsed));
    }
    app.classList.toggle("code-mode", codeMode);
    app.classList.remove("sidebar-open", "drawer-open");
    document.body.classList.toggle("code-mode", codeMode);
    $("projectExplorer").classList.toggle("hidden", !codeMode);
    $("codePreviewPane").classList.toggle("hidden", !codeMode);
    $("drawer").classList.remove("workflow-visible");
    $("normalModeBtn").classList.toggle("active", !codeMode);
    $("codeModeBtn").classList.toggle("active", codeMode);
    $("sidebarToggle").title = codeMode ? "Toggle project explorer" : "Toggle conversation sidebar";
    $("sidebarToggle").setAttribute("aria-label", $("sidebarToggle").title);
    $("drawerToggle").title = codeMode ? "Toggle code preview" : "Toggle activity drawer";
    $("drawerToggle").setAttribute("aria-label", $("drawerToggle").title);
    const display = $("codeDirDisplay");
    display.classList.toggle("hidden", !codeMode);
    if (codeMode && state.codeDirectory) {
      display.textContent = workspaceName(state.codeDirectory);
      display.title = `Workspace — ${state.codeDirectory}`;
      $("workspaceName").textContent = workspaceName(state.codeDirectory);
      $("workspacePath").textContent = state.codeDirectory;
      if (state.codeDirectory !== state.lastWorkspace) state.selectedFilePath = null;
      state.lastWorkspace = state.codeDirectory;
    } else if (codeMode) {
      display.textContent = "Choose workspace…";
      display.title = "Choose a code workspace";
      $("workspaceName").textContent = "No workspace";
      $("workspacePath").textContent = "";
    }
    const normalWidth = Math.max(220, Math.min(460, Number(localStorage.getItem("mindchan-drawer-width")) || 296));
    const codeWidth = Math.max(300, Math.min(560, Number(localStorage.getItem("mindchan-code-preview-width")) || 400));
    app.style.setProperty("--drawer-width", `${codeMode ? codeWidth : normalWidth}px`);
    sidebarResizer.classList.remove("hidden");
    drawerResizer.classList.toggle(
      "hidden",
      codeMode ? false : Boolean(state.drawerWasCollapsed),
    );
    $("messageInput").placeholder = codeMode
      ? "Describe the change you want in this project…"
      : "Message Mindchan…";
  }
  function openCodeDirModal() {
    $("codeDirHint").classList.add("hidden");
    $("newWorkspaceFolderName").value = "";
    showSelectedWorkspace(state.codeDirectory || state.lastWorkspace);
    $("codeDirModal").classList.remove("hidden");
  }
  function showCodeDirError(message) {
    const hint = $("codeDirHint");
    hint.textContent = message;
    hint.classList.remove("hidden");
  }
  async function pickCodeDirectory() {
    const button = $("browseCodeDirButton");
    button.disabled = true;
    $("codeDirHint").classList.add("hidden");
    try {
      const result = await request("/api/workspace/pick", {method: "POST"});
      if (result.cancelled || !result.path) return;
      showSelectedWorkspace(result.path);
    } catch (error) {
      showCodeDirError(error.message);
    } finally {
      button.disabled = false;
    }
  }
  async function createFolderAt(parentPath, name) {
    return request("/api/workspace/create-folder", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({parent_path: parentPath, name}),
    });
  }
  async function createSelectedWorkspaceFolder() {
    const parentPath = state.pendingWorkspace;
    const name = $("newWorkspaceFolderName").value.trim();
    if (!parentPath) {
      showCodeDirError("Choose a parent folder first.");
      return;
    }
    if (!name) {
      showCodeDirError("Enter a name for the new folder.");
      return;
    }
    const button = $("createSelectedWorkspaceFolder");
    button.disabled = true;
    $("codeDirHint").classList.add("hidden");
    try {
      const result = await createFolderAt(parentPath, name);
      showSelectedWorkspace(result.path);
      $("newWorkspaceFolderName").value = "";
      toast(`Created ${workspaceName(result.path)}`);
    } catch (error) {
      showCodeDirError(error.message);
    } finally {
      button.disabled = !state.pendingWorkspace;
    }
  }
  async function submitCodeDir(event) {
    if (event) event.preventDefault();
    const path = state.pendingWorkspace;
    if (!path) {
      showCodeDirError("Choose a workspace folder first.");
      return;
    }
    const button = $("confirmCodeDirButton");
    button.disabled = true;
    try {
      const result = await request("/api/mode", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({mode: "code", code_directory: path}),
      });
      applyMode(result.mode, result.code_directory);
      state.lastWorkspace = result.code_directory;
      $("codeDirModal").classList.add("hidden");
      await refreshWorkspace();
      toast(`Code mode: ${result.code_directory}`);
    } catch (error) {
      showCodeDirError(error.message);
    } finally {
      button.disabled = false;
    }
  }
  async function switchMode(mode) {
    if (mode === "normal") {
      if (state.mode === "normal") return;
      try {
        const result = await request("/api/mode", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({mode: "normal"}),
        });
        applyMode(result.mode, result.code_directory);
        toast("Switched to normal mode");
      } catch (error) {
        showError(error.message);
      }
      return;
    }
    openCodeDirModal();
  }
  async function enterDashboard(provider) {
    state.authenticated = true;
    $("app").removeAttribute("aria-hidden");
    $("profileSetup").classList.add("hidden");
    $("profileButton").classList.remove("hidden");
    state.configured = provider.configured;
    state.hasProvider = provider.has_provider;
    state.model = provider.model;
    state.permission = provider.permission || "auto";
    state.baseUrl = provider.base_url;
    state.lastWorkspace = provider.last_workspace || null;
    applyMode(provider.mode || "normal", provider.code_directory || null);
    if (state.mode === "code" && state.codeDirectory) await refreshWorkspace();
    $("permissionMode").value = state.permission;
    $("baseUrl").value = state.baseUrl || $("baseUrl").value;
    $("modelName").value = provider.model;
    $("apiKey").required = !provider.configured;
    $("keyOptional").textContent = provider.configured ? "(optional — saved key will be reused)" : "";
    $("closeSetup").classList.toggle("hidden", !provider.has_provider);
    if (!provider.configured) $("setup").classList.remove("hidden");
    if (provider.credential_error) toast(`Could not read the saved OS credential: ${provider.credential_error}`);
    if (provider.configured) {
      await loadModels(provider.model);
      await loadContext();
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
  async function saveProfile(event) {
    event.preventDefault();
    setProfileError("");
    const button = $("saveProfileButton");
    button.disabled = true;
    const creating = state.profileMode === "create";
    const profile = {
      display_name: $("profileName").value,
      github_account: $("profileGithub").value,
      pronouns: $("profilePronouns").value,
      hobbies: $("profileHobbies").value,
      objective: $("profileObjective").value,
      custom_objective: $("customObjective").value,
    };
    try {
      if (creating) {
        const password = $("createPassword").value;
        if (password !== $("confirmPassword").value) {
          throw new Error("Passwords do not match.");
        }
        await request("/api/auth/create", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({...profile, password}),
        });
      } else {
        await request("/api/profile", {
          method: "PUT",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(profile),
        });
        const newPassword = $("newPassword").value;
        if (newPassword) {
          await request("/api/profile/password", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
              current_password: $("currentPassword").value,
              new_password: newPassword,
            }),
          });
        }
      }
      const provider = await request("/api/status");
      await enterDashboard(provider);
      toast(creating ? "Profile created" : "Profile saved");
    } catch (error) {
      setProfileError(error.message);
    } finally {
      button.disabled = false;
    }
  }
  async function loadProfileEditor() {
    try {
      const {profile} = await request("/api/profile");
      setProfileMode("edit", profile);
    } catch (error) {
      showError(error.message);
    }
  }
  $("profileObjective").addEventListener("change", updateCustomObjective);
  $("profileForm").addEventListener("submit", saveProfile);
  $("loginForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    setProfileError("");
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
      setProfileError(error.message);
    } finally {
      button.disabled = false;
      $("loginPassword").value = "";
    }
  });
  $("profileButton").addEventListener("click", loadProfileEditor);
  $("closeProfileButton").addEventListener("click", () => $("profileSetup").classList.add("hidden"));
  $("logoutButton").addEventListener("click", async () => {
    try {
      await request("/api/auth/logout", {method: "POST"});
      const provider = await request("/api/status");
      await showLogin(provider.profile_exists);
    } catch (error) {
      setProfileError(error.message);
    }
  });
  $("composer").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = $("messageInput");
    if (state.skillCommand) {
      input.focus();
      return;
    }
    sendMessage(input.value, {
      fromComposer: true,
      selectedSkills: state.selectedSkills.slice(),
    });
  });
  $("messageInput").addEventListener("keydown", (event) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      updateSkillPicker();
    }
    if (state.skillCommand && !event.shiftKey && event.key === "Enter") {
      event.preventDefault();
      if (!$("skillPicker").classList.contains("hidden")) {
        const skill = state.skillPickerOptions[state.activeSkillOption];
        if (skill) selectSkill(skill.name);
      }
      return;
    }
    if (state.skillCommand && event.key === "Escape") {
      event.preventDefault();
      state.skillPickerDismissed = true;
      closeSkillPicker();
      return;
    }
    if (!$("skillPicker").classList.contains("hidden") && event.key === "ArrowDown") {
      event.preventDefault();
      if (state.skillPickerOptions.length) {
        activateSkillOption(
          (state.activeSkillOption + 1) % state.skillPickerOptions.length,
        );
      }
      return;
    }
    if (!$("skillPicker").classList.contains("hidden") && event.key === "ArrowUp") {
      event.preventDefault();
      if (state.skillPickerOptions.length) {
        activateSkillOption(
          (state.activeSkillOption - 1 + state.skillPickerOptions.length)
            % state.skillPickerOptions.length,
        );
      }
      return;
    }
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      $("composer").requestSubmit();
    }
  });
  $("messageInput").addEventListener("input", (event) => {
    event.target.style.height = "auto";
    event.target.style.height = `${Math.min(event.target.scrollHeight, 180)}px`;
    state.skillPickerDismissed = false;
    updateSkillPicker();
  });
  $("messageInput").addEventListener("click", updateSkillPicker);
  $("attachButton").addEventListener("click", () => $("fileInput").click());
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
  $("stopButton").addEventListener("click", stopActiveRun);
  $("fileInput").addEventListener("change", (event) => {
    const files = Array.from(event.target.files);
    event.target.value = "";
    readFiles(files);
  });
  $("newChat").addEventListener("click", startNewChat);
  $("modelSelect").addEventListener("change", async (event) => {
    state.model = event.target.value;
    $("modelName").value = state.model;
    try {
      await request("/api/model", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({model: state.model}),
      });
      await loadContext();
    } catch (error) { toast(error.message); }
  });
  const app = document.querySelector(".app");
  const sidebarResizer = $("sidebarResizer");
  const drawerResizer = $("drawerResizer");
  const sidebarWidth = Math.max(200, Math.min(420, Number(localStorage.getItem("mindchan-sidebar-width")) || 252));
  const drawerWidth = Math.max(220, Math.min(460, Number(localStorage.getItem("mindchan-drawer-width")) || 296));
  app.style.setProperty("--sidebar-width", `${sidebarWidth}px`);
  app.style.setProperty("--drawer-width", `${drawerWidth}px`);
  function resizePanel(handle, side) {
    let startX = 0;
    let startWidth = 0;
    const property = side === "left" ? "--sidebar-width" : "--drawer-width";
    function settings() {
      if (side === "left") {
        return {widthKey: "mindchan-sidebar-width", minimum: 200, maximum: 420};
      }
      return state.mode === "code"
        ? {widthKey: "mindchan-code-preview-width", minimum: 300, maximum: 560}
        : {widthKey: "mindchan-drawer-width", minimum: 220, maximum: 460};
    }
    handle.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      startX = event.clientX;
      startWidth = side === "left"
        ? $("sidebar").getBoundingClientRect().width
        : $("drawer").getBoundingClientRect().width;
      handle.setPointerCapture(event.pointerId);
      document.body.classList.add("resizing");
      event.preventDefault();
    });
    handle.addEventListener("pointermove", (event) => {
      if (!handle.hasPointerCapture(event.pointerId)) return;
      const delta = event.clientX - startX;
      const proposed = side === "left" ? startWidth + delta : startWidth - delta;
      const {minimum, maximum, widthKey} = settings();
      const oppositeWidth = side === "left"
        ? $("drawer").getBoundingClientRect().width
        : $("sidebar").getBoundingClientRect().width;
      const availableMaximum = window.innerWidth - (state.mode === "code" ? 320 : 420) - oppositeWidth - 12;
      const width = Math.max(minimum, Math.min(maximum, availableMaximum, proposed));
      app.style.setProperty(property, `${width}px`);
      handle.setAttribute("aria-valuenow", String(Math.round(width)));
      localStorage.setItem(widthKey, String(Math.round(width)));
    });
    const stopResizing = () => document.body.classList.remove("resizing");
    handle.addEventListener("pointerup", stopResizing);
    handle.addEventListener("pointercancel", stopResizing);
    handle.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      const direction = (event.key === "ArrowRight" ? 1 : -1) * (side === "left" ? 1 : -1);
      const current = side === "left"
        ? $("sidebar").getBoundingClientRect().width
        : $("drawer").getBoundingClientRect().width;
      const {minimum, maximum, widthKey} = settings();
      const oppositeWidth = side === "left"
        ? $("drawer").getBoundingClientRect().width
        : $("sidebar").getBoundingClientRect().width;
      const availableMaximum = window.innerWidth - (state.mode === "code" ? 320 : 420) - oppositeWidth - 12;
      const width = Math.max(minimum, Math.min(maximum, availableMaximum, current + direction * 10));
      app.style.setProperty(property, `${width}px`);
      handle.setAttribute("aria-valuenow", String(Math.round(width)));
      localStorage.setItem(widthKey, String(Math.round(width)));
    });
  }
  resizePanel(sidebarResizer, "left");
  resizePanel(drawerResizer, "right");
  $("themeToggle").addEventListener("click", () => {
    const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    applyTheme(theme);
    localStorage.setItem("mindchan-theme", theme);
  });
  applyTheme(document.documentElement.dataset.theme);
  $("drawerToggle").addEventListener("click", () => {
    if (state.mode === "code" && window.innerWidth <= 1000) {
      const open = app.classList.toggle("drawer-open");
      if (open) app.classList.remove("sidebar-open");
      return;
    }
    const collapsed = $("drawer").classList.toggle("collapsed");
    app.classList.toggle("drawer-collapsed", collapsed);
    drawerResizer.classList.toggle("hidden", collapsed);
  });
  $("sidebarToggle").addEventListener("click", () => {
    if (state.mode === "code" && window.innerWidth <= 1000) {
      const open = app.classList.toggle("sidebar-open");
      if (open) app.classList.remove("drawer-open");
      return;
    }
    app.classList.toggle("sidebar-collapsed");
  });
  $("closeProjectExplorer").addEventListener("click", () => {
    app.classList.remove("sidebar-open");
    $("sidebarToggle").focus();
  });
  $("closeCodePreview").addEventListener("click", () => {
    app.classList.remove("drawer-open");
    $("drawerToggle").focus();
  });
  $("codeActivityToggle").addEventListener("click", () => {
    $("drawer").classList.add("workflow-visible");
  });
  $("showCodePreviewButton").addEventListener("click", () => {
    $("drawer").classList.remove("workflow-visible");
  });
  $("settingsButton").addEventListener("click", () => {
    $("baseUrl").value = state.baseUrl || $("baseUrl").value;
    $("modelName").value = state.model;
    $("apiKey").value = "";
    $("setup").classList.remove("hidden");
  });
  $("closeSetup").addEventListener("click", cancelProviderEdit);
  $("setupForm").addEventListener("submit", saveProvider);
  $("permissionMode").addEventListener("change", savePermission);
  $("normalModeBtn").addEventListener("click", () => switchMode("normal"));
  $("codeModeBtn").addEventListener("click", () => switchMode("code"));
  $("codeDirDisplay").addEventListener("click", openCodeDirModal);
  $("workspaceSwitchButton").addEventListener("click", openCodeDirModal);
  $("codeDirForm").addEventListener("submit", submitCodeDir);
  $("browseCodeDirButton").addEventListener("click", pickCodeDirectory);
  $("createSelectedWorkspaceFolder").addEventListener("click", createSelectedWorkspaceFolder);
  $("newWorkspaceFolderName").addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    createSelectedWorkspaceFolder();
  });
  $("refreshTree").addEventListener("click", refreshWorkspace);
  $("createWorkspaceFolder").addEventListener("click", toggleWorkspaceFolderForm);
  $("workspaceFolderForm").addEventListener("submit", submitWorkspaceFolder);
  $("cancelWorkspaceFolder").addEventListener("click", () => {
    $("workspaceFolderForm").classList.add("hidden");
    $("workspaceFolderName").value = "";
  });
  $("cancelCodeDirButton").addEventListener("click", () => $("codeDirModal").classList.add("hidden"));
  $("closeCodeDir").addEventListener("click", () => $("codeDirModal").classList.add("hidden"));
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (!$("codeDirModal").classList.contains("hidden")) {
      $("codeDirModal").classList.add("hidden");
      return;
    }
    if (app.classList.contains("sidebar-open")) {
      app.classList.remove("sidebar-open");
      $("sidebarToggle").focus();
    } else if (app.classList.contains("drawer-open")) {
      app.classList.remove("drawer-open");
      $("drawerToggle").focus();
    }
  });

  setWelcomeHeadline();
  renderWelcomeSuggestions();

  (async () => {
    try {
      await refreshAuthentication();
    } catch (error) { showError(error.message); }
  })();
})();
