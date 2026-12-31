interface BenchRow {
  label: string;
  sub: string;
  a: number;
  aTag: string;
  b: number;
  bTag: string;
  delta: string;
}

interface BenchDataset {
  note: string;
  legend: [string, string] | null;
  rows: BenchRow[];
}

interface SimExample {
  summary: string;
  ratio: number;
  rawSize: string;
  outSize: string;
  raw: string;
  out: string;
}

interface InstallClient {
  note: string;
  code: string;
}

interface ClientSiteData {
  benchmarks: Record<string, BenchDataset>;
  archInfo: Record<string, [string, string]>;
  sim: Record<string, SimExample>;
  install: Record<string, InstallClient>;
}

const dataEl = document.getElementById('site-data');
if (dataEl?.textContent) {
  const data = JSON.parse(dataEl.textContent) as ClientSiteData;

  const wireTabGroup = (selector: string, panelId: string, onSelect: (btn: HTMLElement) => void) => {
    const tabs = Array.from(document.querySelectorAll<HTMLElement>(selector));
    const panel = document.getElementById(panelId);
    const activate = (btn: HTMLElement) => {
      for (const tab of tabs) {
        const active = tab === btn;
        tab.setAttribute('aria-selected', active ? 'true' : 'false');
        tab.setAttribute('tabindex', active ? '0' : '-1');
      }
      if (panel && btn.id) panel.setAttribute('aria-labelledby', btn.id);
      onSelect(btn);
    };
    tabs.forEach((btn, idx) => {
      btn.addEventListener('click', () => activate(btn));
      btn.addEventListener('keydown', (e) => {
        let next = -1;
        if (e.key === 'ArrowRight') next = (idx + 1) % tabs.length;
        else if (e.key === 'ArrowLeft') next = (idx - 1 + tabs.length) % tabs.length;
        else if (e.key === 'Home') next = 0;
        else if (e.key === 'End') next = tabs.length - 1;
        if (next !== -1) {
          e.preventDefault();
          const target = tabs[next];
          if (target) {
            activate(target);
            target.focus();
          }
        }
      });
    });
  };

  const barsEl = document.getElementById('bench-bars');
  const archEl = document.getElementById('arch-panel');
  const legendEl = document.getElementById('bench-legend');
  const noteEl = document.getElementById('bench-note');

  const renderBench = (key: string) => {
    const ds = data.benchmarks[key];
    if (!ds || !barsEl || !archEl || !legendEl || !noteEl) return;
    noteEl.textContent = ds.note;
    if (key === 'arch' || !ds.legend) {
      barsEl.hidden = true;
      archEl.hidden = false;
      legendEl.hidden = true;
      return;
    }
    const [legendA, legendB] = ds.legend;
    barsEl.hidden = false;
    archEl.hidden = true;
    legendEl.hidden = false;
    legendEl.innerHTML =
      `<span class="legend-item"><span class="swatch swatch-blood" aria-hidden="true"></span>${legendA}</span>` +
      `<span class="legend-item"><span class="swatch swatch-ref" aria-hidden="true"></span>${legendB}</span>`;
    barsEl.innerHTML = '';
    for (const r of ds.rows) {
      const rowMax = Math.max(r.a, r.b) || 1;
      const aPct = Math.max(0.03, r.a / rowMax);
      const bPct = Math.max(0.03, r.b / rowMax);
      const row = document.createElement('div');
      row.className = 'bar-row';
      row.innerHTML =
        `<div class="bar-label">${r.label}<span class="bar-sub">${r.sub}</span></div>` +
        `<div class="bar-delta">${r.delta}</div>` +
        `<div class="bar-tracks">` +
        `<div class="track-line"><div class="track" aria-hidden="true"><div class="fill fill-blood" style="transform:scaleX(${aPct.toFixed(4)})"></div></div>` +
        `<span class="track-tag primary"><span class="sr-only">${legendA}: </span>${r.aTag}</span></div>` +
        `<div class="track-line"><div class="track" aria-hidden="true"><div class="fill fill-ref" style="transform:scaleX(${bPct.toFixed(4)})"></div></div>` +
        `<span class="track-tag"><span class="sr-only">${legendB}: </span>${r.bTag}</span></div>` +
        `</div>`;
      barsEl.appendChild(row);
    }
  };

  wireTabGroup('[data-bench]', 'bench-panel', (btn) => {
    const key = btn.getAttribute('data-bench');
    if (key) renderBench(key);
  });

  const capTitle = document.getElementById('arch-cap-title');
  const capBody = document.getElementById('arch-cap-body');
  const archNodes = Array.from(document.querySelectorAll<HTMLElement>('.arch-node'));
  const selectArch = (node: HTMLElement) => {
    const key = node.getAttribute('data-node');
    if (!key) return;
    const info = data.archInfo[key];
    if (!info || !capTitle || !capBody) return;
    for (const n of archNodes) {
      const active = n.getAttribute('data-node') === key;
      n.setAttribute('data-active', active ? 'true' : 'false');
      n.setAttribute('aria-pressed', active ? 'true' : 'false');
    }
    capTitle.textContent = info[0];
    capBody.textContent = info[1];
  };
  for (const node of archNodes) {
    node.addEventListener('mouseenter', () => selectArch(node));
    node.addEventListener('click', () => selectArch(node));
    node.addEventListener('focus', () => selectArch(node));
    node.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        selectArch(node);
      }
    });
  }

  const simSummary = document.getElementById('sim-summary');
  const simMeter = document.getElementById('sim-meter-fill');
  const simRawSize = document.getElementById('sim-raw-size');
  const simOutSize = document.getElementById('sim-out-size');
  const simRawCode = document.getElementById('sim-raw-code');
  const simOutCode = document.getElementById('sim-out-code');

  wireTabGroup('[data-sim]', 'sim-panel', (btn) => {
    const key = btn.getAttribute('data-sim');
    const d = key ? data.sim[key] : undefined;
    if (!d || !simSummary || !simMeter || !simRawSize || !simOutSize || !simRawCode || !simOutCode) return;
    simSummary.textContent = d.summary;
    simMeter.style.transform = `scaleX(${d.ratio.toFixed(4)})`;
    simRawSize.textContent = d.rawSize;
    simOutSize.textContent = d.outSize;
    simRawCode.textContent = d.raw;
    simOutCode.textContent = d.out;
  });

  const codeEl = document.getElementById('install-code');
  const installNoteEl = document.getElementById('install-note');
  const copyBtn = document.getElementById('copy-btn');
  const copyStatus = document.getElementById('copy-status');
  let copyTimer: number | undefined;

  const announceCopy = (msg: string) => {
    if (!copyStatus) return;
    copyStatus.textContent = '';
    window.setTimeout(() => {
      copyStatus.textContent = msg;
    }, 20);
  };

  wireTabGroup('[data-client]', 'install-panel', (btn) => {
    const key = btn.getAttribute('data-client');
    const item = key ? data.install[key] : undefined;
    if (!item || !codeEl || !installNoteEl || !copyBtn) return;
    codeEl.textContent = item.code;
    installNoteEl.textContent = item.note;
    copyBtn.textContent = 'Copy snippet';
  });

  const fallbackCopy = (text: string): boolean => {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '-9999px';
    ta.style.left = '-9999px';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand('copy');
    } catch {
      ok = false;
    }
    document.body.removeChild(ta);
    return ok;
  };

  if (copyBtn && codeEl) {
    copyBtn.addEventListener('click', () => {
      const txt = codeEl.textContent ?? '';
      if (copyTimer !== undefined) window.clearTimeout(copyTimer);
      const onSuccess = () => {
        copyBtn.textContent = 'Copied';
        announceCopy('Snippet copied to clipboard.');
        copyTimer = window.setTimeout(() => {
          copyBtn.textContent = 'Copy snippet';
        }, 1800);
      };
      const onFail = () => {
        if (fallbackCopy(txt)) {
          onSuccess();
          return;
        }
        copyBtn.textContent = 'Copy failed';
        announceCopy('Unable to copy automatically. Select the snippet and press Ctrl+C.');
        try {
          const range = document.createRange();
          range.selectNodeContents(codeEl);
          const sel = window.getSelection();
          if (sel) {
            sel.removeAllRanges();
            sel.addRange(range);
          }
        } catch {
          // ignore selection fallback failures
        }
        copyTimer = window.setTimeout(() => {
          copyBtn.textContent = 'Copy snippet';
        }, 2400);
      };
      if (navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(txt).then(onSuccess).catch(onFail);
      } else {
        onFail();
      }
    });
  }
}

const canvas = document.getElementById('hero-canvas');
if (canvas instanceof HTMLCanvasElement) {
  const ctx = canvas.getContext('2d');
  if (ctx) {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)') ?? null;
    let reduce = mq?.matches ?? false;
    let w = 0;
    let h = 0;
    let rafId: number | null = null;
    const startTs = performance.now();
    const MAX_MS = 4500;
    const pulses = Array.from({ length: 6 }, (_, i) => ({
      t: i / 6,
      speed: 0.0028 + (i % 3) * 0.0007,
    }));

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = Math.max(1, Math.floor(w * dpr));
      canvas.height = Math.max(1, Math.floor(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const stopLoop = () => {
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
    };

    const drawFrame = (animate: boolean) => {
      ctx.clearRect(0, 0, w, h);
      const step = 56;
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.035)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = step / 2; x < w; x += step) {
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
      }
      for (let y = step / 2; y < h; y += step) {
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
      }
      ctx.stroke();

      const cx = w * 0.5;
      const cy = Math.min(h * 0.28, 240);
      const sources: ReadonlyArray<readonly [number, number]> = [
        [w * 0.08, cy - 120],
        [w * 0.14, cy + 40],
        [w * 0.24, cy + 160],
        [w * 0.92, cy - 120],
        [w * 0.86, cy + 40],
        [w * 0.76, cy + 160],
      ];

      sources.forEach(([sx, sy], k) => {
        ctx.strokeStyle = 'rgba(225, 29, 42, 0.11)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.quadraticCurveTo((sx + cx) * 0.5, sy * 0.75 + cy * 0.25, cx, cy);
        ctx.stroke();

        const p = pulses[k];
        if (animate && p) {
          p.t = (p.t + p.speed) % 1;
          const t = p.t;
          const mx = (sx + cx) * 0.5;
          const my = sy * 0.75 + cy * 0.25;
          const px = (1 - t) * (1 - t) * sx + 2 * (1 - t) * t * mx + t * t * cx;
          const py = (1 - t) * (1 - t) * sy + 2 * (1 - t) * t * my + t * t * cy;
          const alpha = Math.sin(t * Math.PI) * 0.72;
          const g = ctx.createRadialGradient(px, py, 0, px, py, 9);
          g.addColorStop(0, `rgba(255, 65, 78, ${alpha.toFixed(3)})`);
          g.addColorStop(1, 'rgba(225, 29, 42, 0)');
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(px, py, 9, 0, Math.PI * 2);
          ctx.fill();
        }
      });

      if (animate && !document.hidden && performance.now() - startTs < MAX_MS) {
        rafId = requestAnimationFrame(() => drawFrame(true));
      } else {
        rafId = null;
      }
    };

    resize();
    window.addEventListener('resize', () => {
      resize();
      if (reduce || rafId === null) drawFrame(false);
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) stopLoop();
      else if (!reduce && performance.now() - startTs < MAX_MS) drawFrame(true);
    });
    mq?.addEventListener?.('change', (e) => {
      reduce = e.matches;
      if (reduce) {
        stopLoop();
        drawFrame(false);
      }
    });
    drawFrame(!reduce);
  }
}
