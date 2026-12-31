(function () {
  var header = document.getElementById("site-header");
  function onScroll() {
    header.classList.toggle("scrolled", window.scrollY > 12);
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  var BENCH_DATA = {
    search: {
      note: "Measured on the anomalyco/blood repository (7,461 source entries) with identical 24-file match parity across all tools. Lower is faster.",
      legend: ["agy-blood MCP", "CLI baseline"],
      rows: [
        { label: "Exact search (1q)", sub: "batch_search vs rg / bgrep", a: 16.9, aTag: "16.9 ms", b: 18.4, bTag: "18.4 ms", delta: "Faster than rg & bgrep" },
        { label: "Case-insensitive (1q)", sub: "AVX2 fast_icase vs rg -i", a: 17.1, aTag: "17.1 ms", b: 19.3, bTag: "19.3 ms", delta: "Zero lowercase copy" },
        { label: "4-query batch", sub: "13.4 ms/q vs 4 serial rg", a: 53.4, aTag: "53.4 ms", b: 73.6, bTag: "73.6 ms", delta: "Shared walk cache" },
        { label: "Cold directory walk", sub: "16-core walk vs serial", a: 30.9, aTag: "30.9 ms", b: 174.1, bTag: "174.1 ms", delta: "5.6x faster cold walk" }
      ]
    },
    daemon: {
      note: "Single-writer BoundServer daemon sustains 45,705 req/s on /health and 44,145 req/s on POST /rpc daemon.stats. Hook latencies compare cold spawns against Node.",
      legend: ["agy-blood", "Node baseline"],
      rows: [
        { label: "SessionStart hook", sub: "Workspace snapshot", a: 1.20, aTag: "1.20 ms", b: 68.06, bTag: "68.06 ms", delta: "56.6x faster" },
        { label: "PreToolUse hook", sub: "Read guard evaluation", a: 1.22, aTag: "1.22 ms", b: 47.46, bTag: "47.46 ms", delta: "38.8x faster" },
        { label: "Stop hook", sub: "Clean exit & checkpoint", a: 1.25, aTag: "1.25 ms", b: 32.84, bTag: "32.84 ms", delta: "26.2x faster" },
        { label: "Daemon RSS", sub: "1 shared daemon vs 8 Node sessions", a: 45.4, aTag: "45.4 MB", b: 318.4, bTag: "318.4 MB", delta: "Shared across sessions" }
      ]
    },
    savings: {
      note: "Real context reductions recorded in ~/.agy-blood/context.db across multi-repo coding sessions. Full payloads stay searchable in FTS5.",
      legend: ["Returned", "Raw payload"],
      rows: [
        { label: "git diff filter", sub: "483 KB compressed to 52 KB", a: 52, aTag: "52 KB", b: 483, bTag: "483 KB", delta: "89.2% smaller" },
        { label: "blood lint filter", sub: "12.6 KB compressed to 1.8 KB", a: 1.8, aTag: "1.8 KB", b: 12.6, bTag: "12.6 KB", delta: "85.7% smaller" },
        { label: "cargo test filter", sub: "177 KB compressed to 42 KB", a: 42, aTag: "42 KB", b: 177, bTag: "177 KB", delta: "76.5% smaller" },
        { label: "Read Guard blocks", sub: "3.12 MB blind reads stopped", a: 1.4, aTag: "Outline", b: 3120, bTag: "3.12 MB", delta: "Zero full recalls" }
      ]
    },
    arch: {
      note: "Select any node above to inspect its role and single-writer guarantee.",
      legend: null,
      rows: []
    }
  };

  var ARCH_INFO = {
    clients: ["Agent clients & hooks", "Antigravity, Claude Code, Codex CLI, and Pi share one local daemon instead of launching duplicate stdio runtimes."],
    http: ["Streamable HTTP & /rpc", "Serves 12 dual-era MCP tools across /mcp, /mcp/unified, /mcp/fast, and /mcp/context (2025-* sessions, 2026-07-28 stateless POST, SEP-2663 tasks, and live SSE progress), plus 5 lifecycle hooks over POST /rpc."],
    core: ["Single-writer core", "Owns SQLite WAL, shared LRU caches, hot_chunks, and keepalive in one BoundServer reactor loop with zero SQLITE_BUSY contention."],
    simd: ["slow_worker SIMD pool", "Runs parallel batch_search with per-worker reusable byte buffers, raw AVX2 fast_lit/fast_icase prefilters, and 16-core cold walks."],
    subproc: ["Async subprocess pool", "Executes run_checks, ctx_execute, and apply_edits verify off the main loop, redacts secrets, and indexes overflow into FTS5."]
  };

  var SIM_DATA = {
    diff: {
      summary: "483 KB -> 52 KB (89.2% smaller)",
      ratio: 0.108,
      rawSize: "483 KB",
      outSize: "52 KB + FTS5 handle",
      raw: [
        "diff --git a/fast_search.blood b/fast_search.blood",
        "index 49f0d2b..e19d740 100644",
        "--- a/fast_search.blood",
        "+++ b/fast_search.blood",
        "@@ -1,480 +1,512 @@",
        "... 11,400 lines of repeated hunk context",
        "... generated lockfile and snapshot churn",
        "... scrolling past model attention window"
      ].join("\n"),
      out: [
        "[filtered git-diff: 483,104B -> 52,079B]",
        "Changed: 6 files (+248 / -42)",
        "  agy/rt/fast_search.blood       +31 -16",
        "  agy/rt/fast_search_par.blood   +176 -26",
        "  agy/rt/daemon_tests.blood      +41 -0",
        "",
        "[indexed as src_8f1c0a92; query via ctx_search]"
      ].join("\n")
    },
    cargo: {
      summary: "177 KB -> 42 KB (76.5% smaller)",
      ratio: 0.235,
      rawSize: "177 KB",
      outSize: "42 KB + failure anchors",
      raw: [
        "   Compiling serde v1.0.217",
        "   Compiling tokio v1.42.0",
        "   ... 1,920 passing test lines",
        "test net::retry::backoff_jitter ... ok",
        "test wal::checkpoint::idempotent ... ok",
        "test parser::utf8::boundary ... FAILED",
        "   ... 400 lines of trailing stack noise"
      ].join("\n"),
      out: [
        "[run_checks indexed check-1 as src_a057d160 (177KB -> 42KB)]",
        "### check-1 [FAIL exit=1]",
        "error: parser::utf8::boundary failed at line 142",
        "  expected valid boundary offset, got 19",
        "",
        "Query details with ctx_search(sourceId: \"src_a057d160\")"
      ].join("\n")
    },
    read: {
      summary: "208 KB -> 1.4 KB outline (99.3% smaller)",
      ratio: 0.015,
      rawSize: "208 KB",
      outSize: "1.4 KB outline",
      raw: [
        "read_file({ Path: \"concord/proxy/proxy_tests.blood\" })",
        "",
        "// 4,820 lines dumped straight into prompt history",
        "// Consumes ~52,000 tokens before editing starts",
        "// Pushes prior decisions toward compaction"
      ].join("\n"),
      out: [
        "Read guard: file exceeds 46,080B (207,834B).",
        "Use ranged read_file (<=800 lines) or read_slices:",
        "  L1-L64     proxy test harness",
        "  L412-L498  test relay_reconnect_backoff",
        "  L1120-L1204 test splice_partial_flush",
        "  L2890-L2965 test tls_pin_rotation"
      ].join("\n")
    }
  };

  var INSTALL_DATA = {
    antigravity: {
      note: "Installs prebuilt Linux x86_64 or macOS arm64 binary with SHA-256 verification and defaults to fast-eager (6 top-level tools: batch_search, read_slices, apply_edits, run_checks, ctx_execute, ctx_search). Also exposes /mcp and /mcp/unified.",
      code: [
        "# Prebuilt install (no Blood toolchain required)",
        "curl -fsSL https://raw.githubusercontent.com/dyxushuai/agy-blood/main/scripts/install.sh | sh",
        "",
        "# Or build from source with Blood 0.0.28",
        "blood pkg fetch",
        "blood build --release --lto full agy_cli.main -o target/agy-blood",
        "./target/agy-blood install --replace \\",
        "  --target ~/.gemini/config/plugins/agy-blood \\",
        "  --tool-loading fast-eager \\",
        "  --backup-dir ~/.agy-blood/backups/plugin-prev"
      ].join("\n")
    },
    claude: {
      note: "Point ~/.claude.json at the shared local Streamable HTTP daemon so Claude Code shares LRU and hot_chunks caches with other agents.",
      code: [
        "{",
        "  \"mcpServers\": {",
        "    \"agy-blood_fast\": {",
        "      \"url\": \"http://127.0.0.1:47891/mcp/fast\"",
        "    },",
        "    \"agy-blood_context\": {",
        "      \"url\": \"http://127.0.0.1:47891/mcp/context\"",
        "    }",
        "  }",
        "}"
      ].join("\n")
    },
    codex: {
      note: "Add Streamable HTTP MCP endpoints in ~/.codex/config.toml to connect Codex CLI to the same daemon.",
      code: [
        "[mcp_servers.agy_blood_fast]",
        "url = \"http://127.0.0.1:47891/mcp/fast\"",
        "",
        "[mcp_servers.agy_blood_context]",
        "url = \"http://127.0.0.1:47891/mcp/context\""
      ].join("\n")
    },
    pi: {
      note: "Connect Pi in ~/.pi/agent/mcp.json using the shared Streamable HTTP endpoints.",
      code: [
        "{",
        "  \"mcpServers\": {",
        "    \"agy-blood-fast\": {",
        "      \"url\": \"http://127.0.0.1:47891/mcp/fast\"",
        "    },",
        "    \"agy-blood-context\": {",
        "      \"url\": \"http://127.0.0.1:47891/mcp/context\",",
        "      \"timeout\": 310",
        "    }",
        "  }",
        "}"
      ].join("\n")
    },
    systemd: {
      note: "Run agy-blood as a persistent user service with automatic restart and instant health checks.",
      code: [
        "systemctl --user enable --now agy-blood.service",
        "systemctl --user status agy-blood",
        "curl -s http://127.0.0.1:47891/health",
        "agy-blood doctor"
      ].join("\n")
    }
  };

  var barsEl = document.getElementById("bench-bars");
  var archEl = document.getElementById("arch-panel");
  var legendEl = document.getElementById("bench-legend");
  var noteEl = document.getElementById("bench-note");

  function renderBench(key) {
    var ds = BENCH_DATA[key];
    noteEl.textContent = ds.note;
    if (key === "arch") {
      barsEl.hidden = true;
      archEl.hidden = false;
      legendEl.hidden = true;
      return;
    }
    barsEl.hidden = false;
    archEl.hidden = true;
    legendEl.hidden = false;
    legendEl.innerHTML =
      "<span class=\"legend-item\"><span class=\"swatch swatch-blood\" aria-hidden=\"true\"></span>" + ds.legend[0] + "</span>" +
      "<span class=\"legend-item\"><span class=\"swatch swatch-ref\" aria-hidden=\"true\"></span>" + ds.legend[1] + "</span>";
    barsEl.innerHTML = "";
    ds.rows.forEach(function (r) {
      var rowMax = Math.max(r.a, r.b) || 1;
      var aPct = Math.max(0.03, r.a / rowMax);
      var bPct = Math.max(0.03, r.b / rowMax);
      var row = document.createElement("div");
      row.className = "bar-row";
      row.innerHTML =
        "<div class=\"bar-label\">" + r.label + "<span class=\"bar-sub\">" + r.sub + "</span></div>" +
        "<div class=\"bar-delta\">" + r.delta + "</div>" +
        "<div class=\"bar-tracks\">" +
          "<div class=\"track-line\">" +
            "<div class=\"track\" aria-hidden=\"true\"><div class=\"fill fill-blood\" style=\"transform:scaleX(" + aPct.toFixed(4) + ")\"></div></div>" +
            "<span class=\"track-tag primary\"><span class=\"sr-only\">" + ds.legend[0] + ": </span>" + r.aTag + "</span>" +
          "</div>" +
          "<div class=\"track-line\">" +
            "<div class=\"track\" aria-hidden=\"true\"><div class=\"fill fill-ref\" style=\"transform:scaleX(" + bPct.toFixed(4) + ")\"></div></div>" +
            "<span class=\"track-tag\"><span class=\"sr-only\">" + ds.legend[1] + ": </span>" + r.bTag + "</span>" +
          "</div>" +
        "</div>";
      barsEl.appendChild(row);
    });
  }

  function wireTabGroup(selector, panelId, onSelect) {
    var tabs = Array.prototype.slice.call(document.querySelectorAll(selector));
    var panel = document.getElementById(panelId);
    function activate(btn) {
      tabs.forEach(function (b) {
        var active = b === btn;
        b.setAttribute("aria-selected", active ? "true" : "false");
        b.setAttribute("tabindex", active ? "0" : "-1");
      });
      if (panel && btn.id) panel.setAttribute("aria-labelledby", btn.id);
      onSelect(btn);
    }
    tabs.forEach(function (btn, idx) {
      btn.addEventListener("click", function () { activate(btn); });
      btn.addEventListener("keydown", function (e) {
        var next = -1;
        if (e.key === "ArrowRight") next = (idx + 1) % tabs.length;
        else if (e.key === "ArrowLeft") next = (idx - 1 + tabs.length) % tabs.length;
        else if (e.key === "Home") next = 0;
        else if (e.key === "End") next = tabs.length - 1;
        if (next !== -1) {
          e.preventDefault();
          activate(tabs[next]);
          tabs[next].focus();
        }
      });
    });
  }

  wireTabGroup("[data-bench]", "bench-panel", function (btn) {
    renderBench(btn.getAttribute("data-bench"));
  });

  var capTitle = document.getElementById("arch-cap-title");
  var capBody = document.getElementById("arch-cap-body");
  function selectArch(node) {
    var key = node.getAttribute("data-node");
    var info = ARCH_INFO[key];
    if (!info) return;
    document.querySelectorAll(".arch-node").forEach(function (n) {
      var active = n.getAttribute("data-node") === key;
      n.setAttribute("data-active", active ? "true" : "false");
      n.setAttribute("aria-pressed", active ? "true" : "false");
    });
    capTitle.textContent = info[0];
    capBody.textContent = info[1];
  }
  document.querySelectorAll(".arch-node").forEach(function (node) {
    node.addEventListener("mouseenter", function () { selectArch(node); });
    node.addEventListener("click", function () { selectArch(node); });
    node.addEventListener("focus", function () { selectArch(node); });
    node.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        selectArch(node);
      }
    });
  });

  var mobileMenu = document.getElementById("mobile-menu");
  if (mobileMenu) {
    mobileMenu.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function () { mobileMenu.open = false; });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && mobileMenu.open) {
        mobileMenu.open = false;
        var sum = mobileMenu.querySelector("summary");
        if (sum) sum.focus();
      }
    });
  }

  var simSummary = document.getElementById("sim-summary");
  var simMeter = document.getElementById("sim-meter-fill");
  var simRawSize = document.getElementById("sim-raw-size");
  var simOutSize = document.getElementById("sim-out-size");
  var simRawCode = document.getElementById("sim-raw-code");
  var simOutCode = document.getElementById("sim-out-code");

  function renderSim(key) {
    var d = SIM_DATA[key];
    simSummary.textContent = d.summary;
    simMeter.style.transform = "scaleX(" + d.ratio.toFixed(4) + ")";
    simRawSize.textContent = d.rawSize;
    simOutSize.textContent = d.outSize;
    simRawCode.textContent = d.raw;
    simOutCode.textContent = d.out;
  }

  wireTabGroup("[data-sim]", "sim-panel", function (btn) {
    renderSim(btn.getAttribute("data-sim"));
  });

  var codeEl = document.getElementById("install-code");
  var installNoteEl = document.getElementById("install-note");
  var copyBtn = document.getElementById("copy-btn");
  var copyStatus = document.getElementById("copy-status");
  var copyTimer = null;

  function announceCopy(msg) {
    if (!copyStatus) return;
    copyStatus.textContent = "";
    setTimeout(function () { copyStatus.textContent = msg; }, 20);
  }

  function renderInstall(key) {
    var item = INSTALL_DATA[key];
    codeEl.textContent = item.code;
    installNoteEl.textContent = item.note;
    copyBtn.textContent = "Copy snippet";
  }

  wireTabGroup("[data-client]", "install-panel", function (btn) {
    renderInstall(btn.getAttribute("data-client"));
  });

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-9999px";
    ta.style.left = "-9999px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (e) {
      ok = false;
    }
    document.body.removeChild(ta);
    return ok;
  }

  copyBtn.addEventListener("click", function () {
    var txt = codeEl.textContent || "";
    if (copyTimer) clearTimeout(copyTimer);
    function onSuccess() {
      copyBtn.textContent = "Copied";
      announceCopy("Snippet copied to clipboard.");
      copyTimer = setTimeout(function () { copyBtn.textContent = "Copy snippet"; }, 1800);
    }
    function onFail() {
      if (fallbackCopy(txt)) {
        onSuccess();
        return;
      }
      copyBtn.textContent = "Copy failed";
      announceCopy("Unable to copy automatically. Select the snippet and press Ctrl+C.");
      try {
        var range = document.createRange();
        range.selectNodeContents(codeEl);
        var sel = window.getSelection();
        if (sel) { sel.removeAllRanges(); sel.addRange(range); }
      } catch (e) {}
      copyTimer = setTimeout(function () { copyBtn.textContent = "Copy snippet"; }, 2400);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(onSuccess).catch(onFail);
    } else {
      onFail();
    }
  });

  renderBench("search");
  renderSim("diff");
  renderInstall("antigravity");

  /* Restrained architectural grid canvas with crimson signal pulses (settles < 5s) */
  var canvas = document.getElementById("hero-canvas");
  if (canvas && canvas.getContext) {
    var ctx = canvas.getContext("2d");
    var mq = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
    var reduce = mq ? mq.matches : false;
    var w = 0, h = 0, dpr = 1;
    var rafId = null;
    var startTs = performance.now();
    var MAX_MS = 4500;
    var pulses = [];
    for (var i = 0; i < 6; i++) {
      pulses.push({ lane: i, t: i / 6, speed: 0.0028 + (i % 3) * 0.0007 });
    }

    function resize() {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = Math.max(1, Math.floor(w * dpr));
      canvas.height = Math.max(1, Math.floor(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function stopLoop() {
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
    }

    function drawFrame(animate) {
      ctx.clearRect(0, 0, w, h);
      var step = 56;
      ctx.strokeStyle = "rgba(255, 255, 255, 0.035)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (var x = step / 2; x < w; x += step) {
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
      }
      for (var y = step / 2; y < h; y += step) {
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
      }
      ctx.stroke();

      var cx = w * 0.5;
      var cy = Math.min(h * 0.28, 240);
      var sources = [
        [w * 0.08, cy - 120],
        [w * 0.14, cy + 40],
        [w * 0.24, cy + 160],
        [w * 0.92, cy - 120],
        [w * 0.86, cy + 40],
        [w * 0.76, cy + 160]
      ];

      for (var k = 0; k < sources.length; k++) {
        var sx = sources[k][0], sy = sources[k][1];
        ctx.strokeStyle = "rgba(225, 29, 42, 0.11)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.quadraticCurveTo((sx + cx) * 0.5, sy * 0.75 + cy * 0.25, cx, cy);
        ctx.stroke();

        if (animate) {
          var p = pulses[k];
          p.t = (p.t + p.speed) % 1;
          var t = p.t;
          var mx = (sx + cx) * 0.5;
          var my = sy * 0.75 + cy * 0.25;
          var px = (1 - t) * (1 - t) * sx + 2 * (1 - t) * t * mx + t * t * cx;
          var py = (1 - t) * (1 - t) * sy + 2 * (1 - t) * t * my + t * t * cy;
          var alpha = Math.sin(t * Math.PI) * 0.72;
          var g = ctx.createRadialGradient(px, py, 0, px, py, 9);
          g.addColorStop(0, "rgba(255, 65, 78, " + alpha.toFixed(3) + ")");
          g.addColorStop(1, "rgba(225, 29, 42, 0)");
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(px, py, 9, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      if (animate && !document.hidden && (performance.now() - startTs < MAX_MS)) {
        rafId = requestAnimationFrame(function () { drawFrame(true); });
      } else {
        rafId = null;
      }
    }

    resize();
    window.addEventListener("resize", function () {
      resize();
      if (reduce || rafId === null) drawFrame(false);
    });
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) stopLoop();
      else if (!reduce && performance.now() - startTs < MAX_MS) drawFrame(true);
    });
    if (mq && mq.addEventListener) {
      mq.addEventListener("change", function (e) {
        reduce = e.matches;
        if (reduce) { stopLoop(); drawFrame(false); }
      });
    }
    drawFrame(!reduce);
  }
})();
