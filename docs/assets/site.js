/* Mindchan docs — small enhancement layer. No frameworks, no CDN. */
(function () {
  "use strict";

  var root = document.documentElement;

  /* ---------- Theme ---------- */
  var THEME_KEY = "mindchan-docs-theme";
  var toggle = document.getElementById("themeToggle");

  function preferredTheme() {
    var saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch (e) { /* ignore */ }
    if (saved === "light" || saved === "dark") return saved;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function applyTheme(theme) {
    root.setAttribute("data-theme", theme);
    if (toggle) {
      toggle.textContent = theme === "dark" ? "☀" : "☾";
      toggle.setAttribute("aria-label", theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
      toggle.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
    }
  }

  applyTheme(preferredTheme());

  if (toggle) {
    toggle.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
      try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* ignore */ }
    });
  }

  /* ---------- Mobile table of contents ---------- */
  var tocToggle = document.getElementById("tocToggle");
  if (tocToggle) {
    tocToggle.addEventListener("click", function () {
      var open = document.body.classList.toggle("toc-open");
      tocToggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.querySelectorAll(".toc a").forEach(function (link) {
      link.addEventListener("click", function () {
        document.body.classList.remove("toc-open");
        tocToggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  /* ---------- Heading anchors ---------- */
  document.querySelectorAll(".content h2[id], .content h3[id]").forEach(function (heading) {
    var link = document.createElement("a");
    link.className = "anchor-link";
    link.href = "#" + heading.id;
    link.setAttribute("aria-label", "Link to this section");
    link.textContent = "#";
    heading.appendChild(link);
  });

  /* ---------- Syntax highlighting ---------- */
  var TOKEN = /(#[^\n]*|\/\/[^\n]*)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|(\b\d+(?:\.\d+)?\b)|(\b(?:True|False|None|true|false|null|async|await|def|class|return|import|from|if|else|elif|for|while|in|not|and|or|is|try|except|finally|with|as|raise|yield|lambda|pass|global|nonlocal|assert|del|break|continue|match|case|const|let|var|function|new|export|default|of)\b)|([A-Za-z_]\w*)(?=\s*\()/g;

  function escapeHtml(value) {
    return value
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function highlight(code) {
    var text = code.textContent;
    var out = "";
    var last = 0;
    var match;
    TOKEN.lastIndex = 0;
    while ((match = TOKEN.exec(text)) !== null) {
      out += escapeHtml(text.slice(last, match.index));
      var cls = match[1] ? "tok-comment"
        : match[2] ? "tok-string"
        : match[3] ? "tok-num"
        : match[4] ? "tok-key"
        : "tok-func";
      out += '<span class="' + cls + '">' + escapeHtml(match[0]) + "</span>";
      last = match.index + match[0].length;
    }
    out += escapeHtml(text.slice(last));
    code.innerHTML = out;
  }

  function languageOf(code) {
    var cls = code.className || "";
    var match = /language-([\w-]+)/.exec(cls);
    return match ? match[1] : "";
  }

  function enhanceCode(code) {
    var lang = languageOf(code);
    if (lang && lang !== "text" && lang !== "plain") {
      highlight(code);
    }

    var pre = code.parentElement;
    if (!pre || pre.parentElement.classList.contains("code-block")) return;

    var wrapper = document.createElement("div");
    wrapper.className = "code-block";
    pre.parentNode.insertBefore(wrapper, pre);
    wrapper.appendChild(pre);

    var head = document.createElement("div");
    head.className = "code-head";

    var label = document.createElement("span");
    label.textContent = lang || "code";

    var copy = document.createElement("button");
    copy.type = "button";
    copy.className = "copy-button";
    copy.textContent = "Copy";

    copy.addEventListener("click", function () {
      var value = code.textContent;
      function done() {
        copy.textContent = "Copied";
        window.setTimeout(function () { copy.textContent = "Copy"; }, 1600);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(value).then(done, function () { copy.textContent = "Press Ctrl+C"; });
      } else {
        var area = document.createElement("textarea");
        area.value = value;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        try { document.execCommand("copy"); done(); } catch (e) { copy.textContent = "Press Ctrl+C"; }
        document.body.removeChild(area);
      }
    });

    head.appendChild(label);
    head.appendChild(copy);
    wrapper.insertBefore(head, pre);
  }

  document.querySelectorAll(".content pre > code").forEach(enhanceCode);

  /* ---------- Active TOC entry ---------- */
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll(".toc a[href^='#']"));
  if (tocLinks.length) {
    var targets = tocLinks.map(function (link) {
      return document.getElementById(link.getAttribute("href").slice(1));
    });

    var ticking = false;
    function syncToc() {
      ticking = false;
      var offset = window.innerHeight * 0.25 + 64;
      var active = 0;
      for (var i = 0; i < targets.length; i++) {
        if (targets[i] && targets[i].getBoundingClientRect().top <= offset) {
          active = i;
        }
      }
      tocLinks.forEach(function (link, index) {
        link.classList.toggle("active", index === active);
      });
    }

    window.addEventListener("scroll", function () {
      if (!ticking) {
        ticking = true;
        window.requestAnimationFrame(syncToc);
      }
    }, { passive: true });
    syncToc();
  }

  /* ---------- Keyboard: "t" toggles theme, "/" focuses search-less skip ---------- */
  document.addEventListener("keydown", function (event) {
    if (event.target && /^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) return;
    if (event.key === "t" && toggle) toggle.click();
  });
})();
