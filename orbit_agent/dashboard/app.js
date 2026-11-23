(() => {
  const $ = (id) => document.getElementById(id);
  const state = {
    sessionId: crypto.randomUUID(),
    busy: false,
    activeSessionId: null,
    backgroundRunTimer: null,
    model: "gpt-4o-mini",
    messages: [],
    pendingAttachments: [],
    currentWorkflow: null,
    configured: false,
    hasProvider: false,
    baseUrl: "",
  };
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
  function toast(text) {
    const node = document.createElement("div");
    node.className = "toast";
    node.textContent = text;
    $("toastRegion").appendChild(node);
    setTimeout(() => node.remove(), 3800);
  }
  async function request(url, options = {}) {
    const response = await fetch(url, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `Request failed (${response.status})`);
    return payload;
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
    name.textContent = role === "user" ? "You" : "Orbit";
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
          await navigator.clipboard.writeText(state.messages[index]?.content || "");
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
  function addWorkflow(target, event) {
    const empty = target.querySelector(".activity-empty");
    if (empty) target.replaceChildren();
    const row = document.createElement("div");
    row.className = `workflow-step ${event.state || "active"}`;
    if (event.tool) row.dataset.tool = event.tool;
    const icon = document.createElement("span");
    icon.className = "step-icon";
    icon.textContent = event.state === "complete" ? "✓" : event.state === "error" ? "!" : "◌";
    if (event.state !== "complete" && event.state !== "error") icon.classList.add("step-spinner");
    const text = document.createElement("div");
    const title = document.createElement("div");
    title.className = "step-title";
    title.textContent = event.title || "Working";
    text.appendChild(title);
    if (event.detail) {
      const detail = document.createElement("div");
      detail.className = "step-detail";
      detail.textContent = event.detail;
      text.appendChild(detail);
    }
    row.append(icon, text);
    target.appendChild(row);
    return row;
  }
  function completeWorkflowTool(target, event, selector) {
    if (!event.tool) return null;
    const active = Array.from(target.querySelectorAll(selector))
      .reverse()
      .find((row) => row.dataset.tool === event.tool && row.classList.contains("active"));
    if (!active) return null;
    active.classList.remove("active");
    active.classList.add("complete");
    const icon = active.querySelector(".step-icon, .trace-icon");
    if (!icon) return null;
    icon.classList.remove("step-spinner");
    icon.textContent = "✓";
    const title = active.querySelector(".step-title, .trace-main span:last-child");
    if (!title) return null;
    title.textContent = event.title || title.textContent;
    if (event.detail) {
      const detail = document.createElement("div");
      detail.className = active.classList.contains("trace-item")
        ? "trace-detail"
        : "step-detail";
      detail.textContent = event.detail;
      const container = active.classList.contains("trace-item")
        ? active
        : active.querySelector("div");
      container.appendChild(detail);
    }
    return active;
  }
  function addTrace(event) {
    const target = $("activity");
    const empty = target.querySelector(".activity-empty");
    if (empty) target.replaceChildren();
    const card = document.createElement("div");
    card.className = "trace-item";
    if (event.tool) card.dataset.tool = event.tool;
    const main = document.createElement("div");
    main.className = "trace-main";
    const icon = document.createElement("span");
    icon.className = "trace-icon";
    icon.textContent = event.state === "complete" ? "✓" : "◌";
    const title = document.createElement("span");
    title.textContent = event.title || "Working";
    main.append(icon, title);
    card.appendChild(main);
    if (event.detail) {
      const detail = document.createElement("div");
      detail.className = "trace-detail";
      detail.textContent = event.detail;
      card.appendChild(detail);
    }
    target.appendChild(card);
    return card;
  }
  function recordWorkflow(event) {
    if (state.currentWorkflow) {
      const completed = event.state === "complete"
        ? completeWorkflowTool(state.currentWorkflow, event, ".workflow-step")
        : null;
      if (!completed) addWorkflow(state.currentWorkflow, event);
    }
    const completedTrace = event.state === "complete"
      ? completeWorkflowTool($("activity"), event, ".trace-item")
      : null;
    if (!completedTrace) addTrace(event);
    if (event.skill) {
      const skills = $("skills");
      const empty = skills.querySelector(".activity-empty");
      if (empty) skills.replaceChildren();
      const chip = document.createElement("span");
      chip.className = "skill-chip";
      chip.textContent = event.skill;
      skills.appendChild(chip);
    }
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
    heading.textContent = `Orbit wants to ${approval.tool.replace(/_/g, " ")}`;
    const note = document.createElement("p");
    note.textContent = [
      approval.description,
      "Approval applies once; it does not elevate Windows access or override Orbit's path and network restrictions.",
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
  function beginWorkflow(assistantMessage) {
    const log = document.createElement("div");
    log.className = "workflow-log";
    const heading = document.createElement("div");
    heading.className = "workflow-heading";
    heading.textContent = "Agent workflow";
    log.appendChild(heading);
    assistantMessage.parentElement.insertBefore(log, assistantMessage);
    state.currentWorkflow = log;
    $("activity").replaceChildren();
    $("skills").innerHTML = '<div class="activity-empty">Skills load when the task needs them.</div>';
  }
  async function loadModels(selected) {
    try {
      const {models} = await request("/api/models");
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
  }
  async function openChat(chat) {
    if (state.busy) return;
    try {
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
      renderMessages();
      $("contextUsage").textContent = `~${context.tokens.toLocaleString()} tokens · ${context.items} items`;
      $("activity").innerHTML = '<div class="activity-empty">The agent’s steps will appear here as it works.</div>';
      state.currentWorkflow = null;
      if (run.active || run.workflow_events.length || run.pending_approvals?.length) {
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
      beginWorkflow(answer);
      workflowEvents.forEach(recordWorkflow);
    };
    if (workflowEvents.length) replayWorkflow();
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
          replayWorkflowFor(completedAnswer, workflowEvents);
        }
        $("contextUsage").textContent = `~${context.tokens.toLocaleString()} tokens · ${context.items} items`;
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
  function replayWorkflowFor(answer, events) {
    beginWorkflow(answer);
    events.forEach(recordWorkflow);
  }
  async function loadMemories() {
    const {memories} = await request("/api/memories");
    const target = $("memories");
    target.replaceChildren();
    $("memoryCount").textContent = memories.length ? String(memories.length) : "";
    if (!memories.length) {
      target.innerHTML = '<div class="activity-empty">Ask Orbit to remember something useful.</div>';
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
    try {
      const body = {
        session_id: messageSessionId,
        message,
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
            const {tokens, items} = event.context;
            $("contextUsage").textContent = `~${tokens.toLocaleString()} tokens · ${items} items`;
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
          }
        }
      }
      await Promise.all([loadChats(), loadMemories()]);
    } catch (error) {
      showError(error.message);
      recordWorkflow({state: "error", title: error.message});
    } finally {
      if (state.activeSessionId === messageSessionId) state.activeSessionId = null;
      setBusy(false);
      $("messageInput").focus();
    }
  }
  function startNewChat() {
    if (state.busy) return;
    state.sessionId = crypto.randomUUID();
    state.messages = [];
    state.currentWorkflow = null;
    $("chatTitle").textContent = "New chat";
    $("contextUsage").textContent = "Context —";
    $("activity").innerHTML = '<div class="activity-empty">The agent’s steps will appear here as it works.</div>';
    renderMessages();
    loadChats();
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
      toast("Provider saved to your OS credential store");
    } catch (error) {
      showError(error.message);
      toast(error.message);
    } finally {
      button.disabled = false;
      button.textContent = "Save and connect";
    }
  }
  function cancelProviderEdit() {
    $("baseUrl").value = state.baseUrl || "https://api.openai.com/v1";
    $("modelName").value = state.model;
    $("apiKey").value = "";
    $("setup").classList.add("hidden");
  }
  $("composer").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = $("messageInput");
    const value = input.value;
    input.value = "";
    input.style.height = "auto";
    sendMessage(value);
  });
  $("messageInput").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      $("composer").requestSubmit();
    }
  });
  $("messageInput").addEventListener("input", (event) => {
    event.target.style.height = "auto";
    event.target.style.height = `${Math.min(event.target.scrollHeight, 180)}px`;
  });
  $("attachButton").addEventListener("click", () => $("fileInput").click());
  $("stopButton").addEventListener("click", stopActiveRun);
  $("fileInput").addEventListener("change", (event) => {
    const files = Array.from(event.target.files);
    event.target.value = "";
    readFiles(files);
  });
  $("newChat").addEventListener("click", startNewChat);
  document.querySelectorAll(".suggestion").forEach((button) => {
    button.addEventListener("click", () => {
      $("messageInput").value = button.textContent;
      $("messageInput").focus();
    });
  });
  $("modelSelect").addEventListener("change", async (event) => {
    state.model = event.target.value;
    $("modelName").value = state.model;
    try {
      await request("/api/model", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({model: state.model}),
      });
    } catch (error) { toast(error.message); }
  });
  const app = document.querySelector(".app");
  const sidebarResizer = $("sidebarResizer");
  const drawerResizer = $("drawerResizer");
  const sidebarWidth = Math.max(200, Math.min(420, Number(localStorage.getItem("orbit-sidebar-width")) || 252));
  const drawerWidth = Math.max(220, Math.min(460, Number(localStorage.getItem("orbit-drawer-width")) || 296));
  app.style.setProperty("--sidebar-width", `${sidebarWidth}px`);
  app.style.setProperty("--drawer-width", `${drawerWidth}px`);
  function resizePanel(handle, side) {
    let startX = 0;
    let startWidth = 0;
    const widthKey = side === "left" ? "orbit-sidebar-width" : "orbit-drawer-width";
    const minimum = side === "left" ? 200 : 220;
    const maximum = side === "left" ? 420 : 460;
    const property = side === "left" ? "--sidebar-width" : "--drawer-width";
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
      const oppositeWidth = side === "left"
        ? $("drawer").getBoundingClientRect().width
        : $("sidebar").getBoundingClientRect().width;
      const availableMaximum = window.innerWidth - 420 - oppositeWidth - 12;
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
      const oppositeWidth = side === "left"
        ? $("drawer").getBoundingClientRect().width
        : $("sidebar").getBoundingClientRect().width;
      const availableMaximum = window.innerWidth - 420 - oppositeWidth - 12;
      const width = Math.max(minimum, Math.min(maximum, availableMaximum, current + direction * 10));
      app.style.setProperty(property, `${width}px`);
      handle.setAttribute("aria-valuenow", String(Math.round(width)));
      localStorage.setItem(widthKey, String(Math.round(width)));
    });
  }
  resizePanel(sidebarResizer, "left");
  resizePanel(drawerResizer, "right");
  $("drawerToggle").addEventListener("click", () => {
    const collapsed = $("drawer").classList.toggle("collapsed");
    app.classList.toggle("drawer-collapsed", collapsed);
    drawerResizer.classList.toggle("hidden", collapsed);
  });
  $("settingsButton").addEventListener("click", () => {
    $("baseUrl").value = state.baseUrl || $("baseUrl").value;
    $("modelName").value = state.model;
    $("apiKey").value = "";
    $("setup").classList.remove("hidden");
  });
  $("closeSetup").addEventListener("click", cancelProviderEdit);
  $("setupForm").addEventListener("submit", saveProvider);

  (async () => {
    try {
      const provider = await request("/api/status");
      state.configured = provider.configured;
      state.hasProvider = provider.has_provider;
      state.model = provider.model;
      state.baseUrl = provider.base_url;
      $("baseUrl").value = state.baseUrl || $("baseUrl").value;
      $("modelName").value = provider.model;
      $("apiKey").required = !provider.configured;
      $("keyOptional").textContent = provider.configured ? "(optional — saved key will be reused)" : "";
      $("closeSetup").classList.toggle("hidden", !state.hasProvider);
      if (!provider.configured) $("setup").classList.remove("hidden");
      if (provider.credential_error) toast(`Could not read the saved OS credential: ${provider.credential_error}`);
      if (provider.configured) await loadModels(provider.model);
      await Promise.all([loadChats(), loadMemories()]);
    } catch (error) { showError(error.message); }
  })();
})();
