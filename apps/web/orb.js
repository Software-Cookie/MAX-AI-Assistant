// The MAX orb: a canvas sphere with liquid light inside that moves with the voice.
// Colour says who is talking: cyan = you, violet = MAX, amber = working on it.
const PALETTES = {
  idle:      ["#5B6CF0", "#3CD6DC", "#22196E"],
  listening: ["#3CD6DC", "#8AF3EC", "#3B4FD8"],
  thinking:  ["#F2B33D", "#FFD98A", "#8A4FD8"],
  speaking:  ["#7468F2", "#C59BFF", "#2E2196"],
  off:       ["#4A5268", "#6B7490", "#232838"],
};

const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

export class Orb {
  constructor(canvas, { scale = 1 / 3, detail = 48 } = {}) {
    this.c = canvas;
    this.g = canvas.getContext("2d");
    this.scale = scale;            // sphere radius as a share of the canvas size
    this.detail = detail;
    this.state = "idle";
    this.colors = PALETTES.idle.map(hex);
    this.target = this.colors;
    this.level = 0;                // smoothed 0..1
    this.levelFn = () => 0;        // where the live loudness comes from
    this.t = Math.random() * 100;
    this.reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.running = false;
    this._last = 0;
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.resize();
  }

  resize() {
    const r = this.c.getBoundingClientRect();
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    this.w = Math.max(1, Math.round(r.width * dpr));
    this.h = Math.max(1, Math.round(r.height * dpr));
    if (this.c.width !== this.w || this.c.height !== this.h) { this.c.width = this.w; this.c.height = this.h; }
    if (!this.running) this.draw(0);
  }

  setState(s) {
    if (!PALETTES[s] || s === this.state) return;
    this.state = s;
    this.from = this.colors;
    this.target = PALETTES[s].map(hex);
    this.blend = 0;
  }

  start() {
    if (this.running) return;
    this.running = true;
    const loop = (now) => {
      if (!this.running) return;
      const dt = Math.min(0.05, (now - (this._last || now)) / 1000);
      this._last = now;
      this.draw(dt);
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }
  stop() { this.running = false; this._last = 0; }

  draw(dt) {
    const g = this.g, w = this.w, h = this.h;
    // colours ease toward the new state
    if (this.blend !== undefined && this.blend < 1) {
      this.blend = Math.min(1, this.blend + dt * 2.8);
      const e = 1 - (1 - this.blend) ** 3;
      this.colors = this.from.map((c, i) => mix(c, this.target[i], e));
    }
    // loudness: fast attack, slow release
    const raw = Math.max(0, Math.min(1, this.levelFn() || 0));
    const k = raw > this.level ? 0.45 : 0.08;
    this.level += (raw - this.level) * k;
    const lv = this.reduced ? this.level * 0.4 : this.level;

    const speed = this.state === "thinking" ? 1.9 : this.state === "idle" || this.state === "off" ? 0.35 : 0.9 + lv * 1.6;
    this.t += dt * (this.reduced ? 0.25 : speed);
    const t = this.t;

    const cx = w / 2, cy = h / 2;
    const breathe = this.state === "idle" ? Math.sin(t * 1.6) * 0.018 : 0;
    const R = Math.min(w, h) * this.scale * (1 + breathe + lv * 0.11);
    const [c0, c1, c2] = this.colors;
    g.clearRect(0, 0, w, h);

    // halo that swells with the voice
    const edge = Math.min(w, h) / 2;   // the halo must fade out before the canvas edge
    const halo = g.createRadialGradient(cx, cy, R * 0.7, cx, cy, edge);
    halo.addColorStop(0, rgba(c0, 0.3 + lv * 0.4));
    halo.addColorStop(0.55, rgba(c0, 0.08 + lv * 0.18));
    halo.addColorStop(1, rgba(c0, 0));
    g.fillStyle = halo;
    g.fillRect(0, 0, w, h);

    // the sphere's edge ripples a little when someone is talking
    const wob = this.reduced ? 0 : 0.012 + lv * 0.055;
    this.blob(cx, cy, R, wob, t, 3, 5);
    g.save();
    g.clip();
    const base = g.createRadialGradient(cx - R * 0.35, cy - R * 0.4, R * 0.1, cx, cy, R * 1.05);
    base.addColorStop(0, rgba(mix(c1, [255, 255, 255], 0.35), 1));
    base.addColorStop(0.45, rgba(c0, 1));
    base.addColorStop(1, rgba(c2, 1));
    g.fillStyle = base;
    g.fillRect(0, 0, w, h);

    // liquid light inside
    g.globalCompositeOperation = "screen";
    const swirl = this.state === "thinking" ? t * 1.3 : t * 0.5;
    const blobs = [
      [c1, 0.62, 0.34, swirl, 0.55],
      [c2, 0.55, 0.42, -swirl * 0.8 + 2.1, 0.5],
      [mix(c0, [255, 255, 255], 0.25), 0.42, 0.3, swirl * 1.4 + 4.2, 0.45],
    ];
    for (const [col, size, orbit, ang, alpha] of blobs) {
      const bx = cx + Math.cos(ang) * R * orbit * (0.7 + lv * 0.5);
      const by = cy + Math.sin(ang * 1.2) * R * orbit * (0.7 + lv * 0.5);
      const br = R * size * (1 + lv * 0.35);
      const grad = g.createRadialGradient(bx, by, 0, bx, by, br);
      grad.addColorStop(0, rgba(col, alpha + lv * 0.15));
      grad.addColorStop(1, rgba(col, 0));
      g.fillStyle = grad;
      this.blob(bx, by, br, this.reduced ? 0 : 0.08 + lv * 0.2, t * 1.3 + size * 7, 2, 4);
      g.fill();
    }
    g.globalCompositeOperation = "source-over";

    // a soft shine on top: makes it read as a sphere
    const shine = g.createRadialGradient(cx - R * 0.38, cy - R * 0.45, 0, cx - R * 0.38, cy - R * 0.45, R * 0.75);
    shine.addColorStop(0, "rgba(255,255,255,0.42)");
    shine.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = shine;
    g.fillRect(0, 0, w, h);
    const rim = g.createRadialGradient(cx, cy, R * 0.82, cx, cy, R * 1.08);
    rim.addColorStop(0, "rgba(0,0,0,0)");
    rim.addColorStop(1, rgba(c2, 0.55));
    g.fillStyle = rim;
    g.fillRect(0, 0, w, h);
    g.restore();
  }

  // a closed, smooth, slightly deformed circle path
  blob(cx, cy, r, amount, t, f1, f2) {
    const g = this.g, n = this.detail, pts = [];
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2;
      const d = 1 + amount * (Math.sin(a * f1 + t * 1.7) * 0.6 + Math.sin(a * f2 - t * 1.1) * 0.4);
      pts.push([cx + Math.cos(a) * r * d, cy + Math.sin(a) * r * d]);
    }
    g.beginPath();
    const mid = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
    let m = mid(pts[n - 1], pts[0]);
    g.moveTo(m[0], m[1]);
    for (let i = 0; i < n; i++) {
      const p = pts[i], q = pts[(i + 1) % n];
      m = mid(p, q);
      g.quadraticCurveTo(p[0], p[1], m[0], m[1]);
    }
    g.closePath();
  }
}
