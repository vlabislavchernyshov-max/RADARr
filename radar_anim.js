class RadarAnimator {
  constructor(canvas, worldToScreen) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.worldToScreen = worldToScreen;
    this.targets = [];
    this.serverOffsetSec = 0;
    this._rafId = null;
  }

  setState(payload) {
    this.targets = Array.isArray(payload?.targets) ? payload.targets : [];
    if (payload?.server_ts) {
      this.serverOffsetSec = Number(payload.server_ts) - (Date.now() / 1000);
    }
  }

  _lerpCoord(a, b, t) {
    if (!a || !b) return b || a;
    const cl = Math.max(0, Math.min(1, t));
    return [a[0] + (b[0] - a[0]) * cl, a[1] + (b[1] - a[1]) * cl];
  }

  _getCurrentLatLon(target, nowSec) {
    const from = target.from_coords;
    const to = target.to_coords;
    if (!from && !to) return null;
    if (!from || !to || target.lost_fix || target.orbiting) return to || from;

    const updatedAt = Number(target.updated_at || nowSec);
    const elapsed = Math.max(0, nowSec - updatedAt);

    const dLat = (to[0] - from[0]) * 111.0;
    const dLon = (to[1] - from[1]) * 111.0 * Math.cos((from[0] * Math.PI) / 180);
    const distKm = Math.max(0.5, Math.hypot(dLat, dLon));
    const speedKmh = Math.max(80, Number(target.speed || 200));
    const etaSec = Math.max(8, (distKm / speedKmh) * 3600);

    return this._lerpCoord(from, to, elapsed / etaSec);
  }

  _drawCone(ctx, x, y, headingDeg, lengthPx = 110, spreadDeg = 26) {
    const rad = ((headingDeg - 90) * Math.PI) / 180;
    const halfSpread = ((spreadDeg / 2) * Math.PI) / 180;

    const grad = ctx.createRadialGradient(x, y, 4, x, y, lengthPx);
    grad.addColorStop(0, 'rgba(255, 59, 92, 0.34)');
    grad.addColorStop(0.7, 'rgba(255, 59, 92, 0.12)');
    grad.addColorStop(1, 'rgba(255, 59, 92, 0.0)');

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.arc(x, y, lengthPx, rad - halfSpread, rad + halfSpread);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.restore();
  }

  _drawPulse(ctx, x, y, phase) {
    const radius = 10 + phase * 26;
    const alpha = Math.max(0, (1 - phase) * 0.55);
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(255, 70, 95, ${alpha.toFixed(3)})`;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.restore();
  }

  _drawTarget(ctx, t, nowSec, animPhase) {
    const latLon = this._getCurrentLatLon(t, nowSec);
    if (!latLon) return;
    const pos = this.worldToScreen(latLon[0], latLon[1]);
    if (!pos) return;

    const heading = Number(t.heading || 0);

    if (t.from_coords) {
      const pFrom = this.worldToScreen(t.from_coords[0], t.from_coords[1]);
      if (pFrom) {
        ctx.save();
        ctx.setLineDash([6, 6]);
        ctx.beginPath();
        ctx.moveTo(pFrom.x, pFrom.y);
        ctx.lineTo(pos.x, pos.y);
        ctx.strokeStyle = 'rgba(255, 90, 110, 0.65)';
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.restore();
      }
    }

    this._drawCone(ctx, pos.x, pos.y, heading);
    this._drawPulse(ctx, pos.x, pos.y, animPhase);
    this._drawPulse(ctx, pos.x, pos.y, (animPhase + 0.5) % 1);

    ctx.save();
    ctx.translate(pos.x, pos.y);
    ctx.rotate((heading * Math.PI) / 180);
    ctx.beginPath();
    ctx.moveTo(0, -14);
    ctx.lineTo(10, 10);
    ctx.lineTo(0, 5);
    ctx.lineTo(-10, 10);
    ctx.closePath();
    ctx.fillStyle = '#ff3b5c';
    ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();
    ctx.restore();

    const cnt = t.count && t.count > 1 ? ` (${t.count})` : '';
    const label = `${t.num ? `#${t.num} ` : ''}${t.short || t.name || 'Ціль'}${cnt} → ${t.to_name || ''}`;
    ctx.save();
    ctx.font = '600 12px sans-serif';
    const w = ctx.measureText(label).width + 16;
    const boxX = pos.x - w / 2;
    const boxY = pos.y + 16;

    ctx.fillStyle = 'rgba(18, 18, 22, 0.86)';
    ctx.fillRect(boxX, boxY, w, 22);
    ctx.strokeStyle = 'rgba(255, 70, 95, 0.7)';
    ctx.lineWidth = 1;
    ctx.strokeRect(boxX, boxY, w, 22);

    ctx.fillStyle = '#ffffff';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, pos.x, boxY + 11);
    ctx.restore();
  }

  start() {
    if (this._rafId) return;
    const loop = (ms) => {
      const ctx = this.ctx;
      ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
      const nowSec = (Date.now() / 1000) + this.serverOffsetSec;
      const phase = ((ms / 1000) % 1.6) / 1.6;
      for (const t of this.targets) {
        this._drawTarget(ctx, t, nowSec, phase);
      }
      this._rafId = requestAnimationFrame(loop);
    };
    this._rafId = requestAnimationFrame(loop);
  }

  stop() {
    if (this._rafId) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }
  }
}
