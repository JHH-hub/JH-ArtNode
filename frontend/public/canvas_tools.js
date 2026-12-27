/**
 * canvas_tools.js — Pure HTML5 Canvas 9:16 Safe-Zone & Static/Dynamic Anchor Annotator,
 * plus Image Inspector helpers (Palette bar, Value stats bar, Overlays).
 */
(function (global) {
  'use strict';

  class SafeZoneCanvas {
    constructor(canvasEl, options = {}) {
      this.canvas = canvasEl;
      this.ctx = canvasEl.getContext('2d');
      this.ratio = options.ratio || '9:16';
      this.mode = 'static'; // 'static' | 'dynamic'
      this.showSafeZone = true;
      this.showThirds = true;
      this.bgImage = null;
      this.boxes = [];
      this.drawing = null;
      this.onChange = options.onChange || (() => {});

      this._resizeCanvas();
      this._bindEvents();
      this.render();
    }

    setRatio(ratio) {
      this.ratio = ratio === '16:9' ? '16:9' : '9:16';
      this._resizeCanvas();
      this.render();
      this.onChange();
    }

    setMode(mode) {
      this.mode = mode === 'dynamic' ? 'dynamic' : 'static';
    }

    setOverlays({ safeZone, thirds }) {
      if (typeof safeZone === 'boolean') this.showSafeZone = safeZone;
      if (typeof thirds === 'boolean') this.showThirds = thirds;
      this.render();
    }

    setBackgroundFile(file) {
      if (!file) return;
      const reader = new FileReader();
      reader.onload = (ev) => {
        const img = new Image();
        img.onload = () => {
          this.bgImage = img;
          this.render();
        };
        img.src = ev.target.result;
      };
      reader.readAsDataURL(file);
    }

    clearBackground() {
      this.bgImage = null;
      this.render();
    }

    clearBoxes() {
      this.boxes = [];
      this.render();
      this.onChange();
    }

    removeBox(id) {
      this.boxes = this.boxes.filter((b) => b.id !== id);
      this.render();
      this.onChange();
    }

    renameBox(id, label) {
      const box = this.boxes.find((b) => b.id === id);
      if (box) {
        box.label = label;
        this.render();
      }
    }

    _resizeCanvas() {
      if (this.ratio === '9:16') {
        this.canvas.width = 270;
        this.canvas.height = 480;
      } else {
        this.canvas.width = 440;
        this.canvas.height = 248;
      }
    }

    _getNormPos(e) {
      const rect = this.canvas.getBoundingClientRect();
      const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
      return { x, y };
    }

    _bindEvents() {
      this.canvas.addEventListener('pointerdown', (e) => {
        const pos = this._getNormPos(e);
        this.drawing = { x0: pos.x, y0: pos.y, x1: pos.x, y1: pos.y };
        this.canvas.setPointerCapture(e.pointerId);
      });

      this.canvas.addEventListener('pointermove', (e) => {
        if (!this.drawing) return;
        const pos = this._getNormPos(e);
        this.drawing.x1 = pos.x;
        this.drawing.y1 = pos.y;
        this.render();
      });

      const finishDraw = () => {
        if (!this.drawing) return;
        const x1 = Math.min(this.drawing.x0, this.drawing.x1);
        const y1 = Math.min(this.drawing.y0, this.drawing.y1);
        const x2 = Math.max(this.drawing.x0, this.drawing.x1);
        const y2 = Math.max(this.drawing.y0, this.drawing.y1);
        this.drawing = null;

        if (x2 - x1 >= 0.04 && y2 - y1 >= 0.04) {
          const count = this.boxes.filter((b) => b.type === this.mode).length + 1;
          const prefix = this.mode === 'static' ? '静态元素' : 'Spine动态';
          this.boxes.push({
            id: Date.now() + Math.random(),
            type: this.mode,
            label: `${prefix}#${count}`,
            x1,
            y1,
            x2,
            y2,
          });
          this.onChange();
        }
        this.render();
      };

      this.canvas.addEventListener('pointerup', finishDraw);
      this.canvas.addEventListener('pointercancel', finishDraw);
    }

    isOutOfSafeZone(box) {
      if (this.ratio === '9:16') {
        return box.y1 < 0.12 || box.y2 > 0.88;
      }
      return box.x1 < 0.1 || box.x2 > 0.9 || box.y1 < 0.1 || box.y2 > 0.9;
    }

    hasOutOfBounds() {
      return this.boxes.some((b) => this.isOutOfSafeZone(b));
    }

    render() {
      const ctx = this.ctx;
      const w = this.canvas.width;
      const h = this.canvas.height;
      ctx.clearRect(0, 0, w, h);

      // Background
      ctx.fillStyle = '#13151d';
      ctx.fillRect(0, 0, w, h);

      if (this.bgImage) {
        const img = this.bgImage;
        const scale = Math.min(w / img.width, h / img.height);
        const dw = img.width * scale;
        const dh = img.height * scale;
        ctx.drawImage(img, (w - dw) / 2, (h - dh) / 2, dw, dh);
      } else {
        // Subtle grid
        ctx.strokeStyle = 'rgba(255,255,255,0.04)';
        ctx.lineWidth = 1;
        for (let x = 30; x < w; x += 30) {
          ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
        }
        for (let y = 30; y < h; y += 30) {
          ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
        }
      }

      // Safe-zone overlay
      if (this.showSafeZone) {
        if (this.ratio === '9:16') {
          ctx.fillStyle = 'rgba(248, 113, 113, 0.22)';
          ctx.fillRect(0, 0, w, h * 0.12);
          ctx.fillRect(0, h * 0.88, w, h * 0.12);

          ctx.strokeStyle = 'rgba(248, 113, 113, 0.75)';
          ctx.setLineDash([4, 4]);
          ctx.beginPath();
          ctx.moveTo(0, h * 0.12); ctx.lineTo(w, h * 0.12);
          ctx.moveTo(0, h * 0.88); ctx.lineTo(w, h * 0.88);
          ctx.stroke();

          ctx.strokeStyle = 'rgba(74, 222, 128, 0.75)';
          ctx.strokeRect(w * 0.05, h * 0.15, w * 0.9, h * 0.7);
          ctx.setLineDash([]);

          ctx.fillStyle = 'rgba(255,255,255,0.55)';
          ctx.font = '10px sans-serif';
          ctx.fillText('顶部 12% UI 死区', 8, h * 0.07);
          ctx.fillText('底部 12% UI 死区', 8, h * 0.95);
        } else {
          ctx.strokeStyle = 'rgba(74, 222, 128, 0.75)';
          ctx.setLineDash([4, 4]);
          ctx.strokeRect(w * 0.1, h * 0.1, w * 0.8, h * 0.8);
          ctx.setLineDash([]);
        }
      }

      // Rule of thirds
      if (this.showThirds) {
        ctx.strokeStyle = 'rgba(255,255,255,0.18)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(w / 3, 0); ctx.lineTo(w / 3, h);
        ctx.moveTo((w * 2) / 3, 0); ctx.lineTo((w * 2) / 3, h);
        ctx.moveTo(0, h / 3); ctx.lineTo(w, h / 3);
        ctx.moveTo(0, (h * 2) / 3); ctx.lineTo(w, (h * 2) / 3);
        ctx.stroke();
      }

      // Existing boxes
      for (const b of this.boxes) {
        this._drawBox(b, false);
      }

      // Active drawing box
      if (this.drawing) {
        const x1 = Math.min(this.drawing.x0, this.drawing.x1);
        const y1 = Math.min(this.drawing.y0, this.drawing.y1);
        const x2 = Math.max(this.drawing.x0, this.drawing.x1);
        const y2 = Math.max(this.drawing.y0, this.drawing.y1);
        this._drawBox({ type: this.mode, label: '...', x1, y1, x2, y2 }, true);
      }
    }

    _drawBox(b, isPreview) {
      const ctx = this.ctx;
      const w = this.canvas.width;
      const h = this.canvas.height;
      const x = b.x1 * w;
      const y = b.y1 * h;
      const bw = (b.x2 - b.x1) * w;
      const bh = (b.y2 - b.y1) * h;

      const oob = !isPreview && this.isOutOfSafeZone(b);
      const stroke = oob ? '#f87171' : (b.type === 'static' ? '#60a5fa' : '#c084fc');
      const fill = oob
        ? 'rgba(248,113,113,0.18)'
        : (b.type === 'static' ? 'rgba(37,99,235,0.18)' : 'rgba(147,51,234,0.20)');

      ctx.fillStyle = fill;
      ctx.fillRect(x, y, bw, bh);
      ctx.strokeStyle = stroke;
      ctx.lineWidth = 2;
      ctx.strokeRect(x, y, bw, bh);

      if (b.label) {
        ctx.fillStyle = stroke;
        ctx.font = 'bold 10px sans-serif';
        const tag = oob ? `⚠ ${b.label}` : b.label;
        ctx.fillText(tag, x + 4, Math.max(12, y + 12));
      }
    }

    exportAnnotations(lang = 'zh') {
      if (!this.boxes.length) return '';
      return this.boxes
        .map((b) => {
          const x1 = Math.round(b.x1 * 100);
          const x2 = Math.round(b.x2 * 100);
          const y1 = Math.round(b.y1 * 100);
          const y2 = Math.round(b.y2 * 100);
          const kind = lang === 'zh'
            ? (b.type === 'static' ? '静态底图' : 'Spine动态锚点')
            : (b.type === 'static' ? 'Static Base' : 'Dynamic Spine Anchor');
          return `[${kind}] ${b.label} (X:${x1}%-${x2}%, Y:${y1}%-${y2}%)`;
        })
        .join('; ');
    }
  }

  function renderPaletteBar(containerEl, palette, onCopy) {
    if (!containerEl) return;
    containerEl.innerHTML = '';
    if (!palette || !palette.length) return;

    const bar = document.createElement('div');
    bar.className = 'palette-bar';
    const legend = document.createElement('div');
    legend.className = 'palette-legend';

    palette.forEach((item) => {
      const pct = Math.max(4, Math.round((item.ratio || 0) * 100));
      const sw = document.createElement('div');
      sw.className = 'palette-swatch';
      sw.style.background = item.hex;
      sw.style.flex = String(pct);
      sw.title = `${item.hex} (${pct}%) - 点击复制`;
      sw.onclick = () => onCopy && onCopy(item.hex);
      bar.appendChild(sw);

      const tag = document.createElement('span');
      tag.className = 'swatch-tag';
      tag.title = '点击复制 Hex';
      tag.onclick = () => onCopy && onCopy(item.hex);

      const dot = document.createElement('span');
      dot.className = 'swatch-dot';
      dot.style.background = item.hex;
      const txt = document.createElement('span');
      txt.textContent = `${item.hex} ${Math.round((item.ratio || 0) * 100)}%`;
      tag.appendChild(dot);
      tag.appendChild(txt);
      legend.appendChild(tag);
    });

    containerEl.appendChild(bar);
    containerEl.appendChild(legend);
  }

  function renderValueBar(containerEl, stats) {
    if (!containerEl) return;
    containerEl.innerHTML = '';
    if (!stats || !stats.key_label) return;

    const sPct = Math.round((stats.shadow_ratio || 0) * 100);
    const mPct = Math.round((stats.midtone_ratio || 0) * 100);
    const hPct = Math.max(0, 100 - sPct - mPct);

    const head = document.createElement('div');
    head.textContent = `黑白灰明度：${stats.key_label} · 暗${sPct}% / 灰${mPct}% / 亮${hPct}% (均值 ${stats.mean})`;

    const bar = document.createElement('div');
    bar.className = 'value-bar';

    const d1 = document.createElement('div'); d1.className = 'vb-shadow'; d1.style.width = `${sPct}%`;
    const d2 = document.createElement('div'); d2.className = 'vb-mid'; d2.style.width = `${mPct}%`;
    const d3 = document.createElement('div'); d3.className = 'vb-high'; d3.style.width = `${hPct}%`;
    bar.appendChild(d1); bar.appendChild(d2); bar.appendChild(d3);

    containerEl.appendChild(head);
    containerEl.appendChild(bar);
  }

  global.ArtNodeCanvas = {
    SafeZoneCanvas,
    renderPaletteBar,
    renderValueBar,
  };
})(window);
