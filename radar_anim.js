class RadarAnimator {
  constructor(canvas, worldToScreen) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.worldToScreen = worldToScreen;
    this.targets = [];
    this.serverOffsetSec = 0;
    this.showLabels = true;
    this.markerScale = 1.0;
    this._rafId = null;
    this._smoothPos = new Map();
    this._lastFrameMs = null;
  }

  setState(payload) {
    this.targets = Array.isArray(payload?.targets) ? payload.targets : [];
    if (payload?.server_ts) {
      this.serverOffsetSec = Number(payload.server_ts) - (Date.now() / 1000);
    }
    const activeIds = new Set(this.targets.map(t => t.id));
    for (const key of this._smoothPos.keys()) {
      if (!activeIds.has(key)) this._smoothPos.delete(key);
    }
  }

  setOptions({ showLabels, markerScale } = {}) {
    if (typeof showLabels === 'boolean') this.showLabels = showLabels;
    if (typeof markerScale === 'number') this.markerScale = markerScale;
  }

  _lerpCoord(a, b, t) {
    if (!a || !b) return b || a;
    const cl = Math.max(0, Math.min(1, t));
    return [a[0] + (b[0] - a[0]) * cl, a[1] + (b[1] - a[1]) * cl];
  }

  _getTargetLatLon(target, nowSec) {
    const from = target.from_coords;
    const to = target.to_coords;
    if (!from && !to) return null;
    if (!from || !to || target.lost_fix || target.orbiting) return to || from;

    const updatedAt = Number(target.updated_at || nowSec);
    const elapsed = Math.max(0, nowSec - updatedAt);

    const dLat = (to[0] - from[0]) * 111.0;
    const dLon = (to[1] - from[1]) * 111.0 * Math.cos((from[0] * Math.PI) / 180);
    const distKm = Math.max(0.8, Math.hypot(dLat, dLon));
    const speedKmh = Math.max(90, Number(target.speed || 200));
    const etaSec = Math.max(10, (distKm / speedKmh) * 3600);

    // Плавное продвижение по вектору с небольшим выходом за конечную точку при долгом полёте
    const rawFrac = elapsed / etaSec;
    const frac = Math.min(1.18, rawFrac);
    return [
      from[0] + (to[0] - from[0]) * frac,
      from[1] + (to[1] - from[1]) * frac
    ];
  }

  _getSmoothedLatLon(target, nowSec, dtSec) {
    const desired = this._getTargetLatLon(target, nowSec);
    if (!desired) return null;

    const prev = this._smoothPos.get(target.id);
    if (!prev) {
      this._smoothPos.set(target.id, [desired[0], desired[1]]);
      return desired;
    }

    const blend = Math.min(1, dtSec * 8.5);
    const next = [
      prev[0] + (desired[0] - prev[0]) * blend,
      prev[1] + (desired[1] - prev[1]) * blend
    ];
    this._smoothPos.set(target.id, next);
    return next;
  }

  _getThemeColor(type) {
    if (type === 'jet_uav' || type === 'cruise_missile' || type === 'ballistic' || type === 'kab') {
      return { rgb: '239, 35, 60', hex: '#ef233c' };
    }
    if (type === 'fpv' || type === 'molniya' || type === 'lancet') {
      return { rgb: '244, 63, 94', hex: '#f43f5e' };
    }
    return { rgb: '249, 115, 22', hex: '#f97316' };
  }

  _drawSpawnFlash(ctx, x, y, ageSec, rgb) {
    if (ageSec < 0 || ageSec > 2.2) return;
    const p = ageSec / 2.2;
    const radius = 14 + p * 54;
    const alpha = Math.max(0, (1 - p) * 0.65);

    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${rgb}, ${alpha.toFixed(3)})`;
    ctx.lineWidth = 2.5 * (1 - p * 0.6);
    ctx.stroke();
    ctx.restore();
  }

  _drawRadarSweep(ctx, x, y, headingDeg, timeSec, rgb, scale) {
    const sweepAngle = ((headingDeg - 90) * Math.PI) / 180 + Math.sin(timeSec * 2.4) * 0.35;
    const spread = 0.42;
    const len = 54 * scale;

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.arc(x, y, len, sweepAngle - spread, sweepAngle + spread);
    ctx.closePath();
    const grad = ctx.createRadialGradient(x, y, 2, x, y, len);
    grad.addColorStop(0, `rgba(${rgb}, 0.28)`);
    grad.addColorStop(1, `rgba(${rgb}, 0.0)`);
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.restore();
  }

  _drawCone(ctx, x, y, headingDeg, lengthPx, spreadDeg, rgb) {
    const rad = ((headingDeg - 90) * Math.PI) / 180;
    const halfSpread = ((spreadDeg / 2) * Math.PI) / 180;

    const grad = ctx.createRadialGradient(x, y, 4, x, y, lengthPx);
    grad.addColorStop(0, `rgba(${rgb}, 0.36)`);
    grad.addColorStop(0.65, `rgba(${rgb}, 0.13)`);
    grad.addColorStop(1, `rgba(${rgb}, 0.0)`);

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.arc(x, y, lengthPx, rad - halfSpread, rad + halfSpread);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.restore();
  }

  _drawPulse(ctx, x, y, phase, rgb, scale) {
    const radius = (9 + phase * 24) * scale;
    const alpha = Math.max(0, (1 - phase) * 0.55);
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${rgb}, ${alpha.toFixed(3)})`;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.restore();
  }

  _drawWakeTrail(ctx, x, y, headingDeg, tailLenPx, rgb, timeSec) {
    const backRad = ((headingDeg + 90) * Math.PI) / 180;
    const tx = x + Math.cos(backRad) * tailLenPx;
    const ty = y + Math.sin(backRad) * tailLenPx;

    const grad = ctx.createLinearGradient(x, y, tx, ty);
    grad.addColorStop(0, `rgba(${rgb}, 0.72)`);
    grad.addColorStop(1, `rgba(${rgb}, 0.0)`);

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(tx, ty);
    ctx.strokeStyle = grad;
    ctx.lineWidth = 3;
    ctx.stroke();

    // Бегущие искры/импульсы вдоль шлейфа
    for (let i = 0; i < 3; i++) {
      const f = ((timeSec * 1.4 + i * 0.33) % 1);
      const px = x + (tx - x) * f;
      const py = y + (ty - y) * f;
      const r = (1 - f) * 2.8 + 0.8;
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(255, 255, 255, ${(1 - f) * 0.75})`;
      ctx.fill();
    }
    ctx.restore();
  }

  _drawAnchorVector(ctx, t, pos, headingDeg, rgb, timeSec) {
    if (!t.anchor_start || !t.from_coords) return;
    const pFrom = this.worldToScreen(t.from_coords[0], t.from_coords[1]);
    if (!pFrom) return;

    const distPx = Math.hypot(pos.x - pFrom.x, pos.y - pFrom.y);
    if (distPx < 8) return;

    // Точка старта рисуется только при реальном векторе между двумя точками
    ctx.save();
    ctx.beginPath();
    ctx.arc(pFrom.x, pFrom.y, 4, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(${rgb}, 0.85)`;
    ctx.fill();

    ctx.setLineDash([7, 7]);
    ctx.lineDashOffset = -(timeSec * 28) % 14;
    ctx.beginPath();
    ctx.moveTo(pFrom.x, pFrom.y);
    ctx.lineTo(pos.x, pos.y);
    ctx.strokeStyle = `rgba(${rgb}, 0.65)`;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.restore();
  }

  _drawTarget(ctx, t, nowSec, animPhase, dtSec) {
    const latLon = this._getSmoothedLatLon(t, nowSec, dtSec);
    if (!latLon) return;
    const pos = this.worldToScreen(latLon[0], latLon[1]);
    if (!pos) return;

    const scale = this.markerScale || 1.0;
    const heading = Number(t.heading || 0);
    const theme = this._getThemeColor(t.type);
    const spawnAge = t.spawn_at ? (nowSec - Number(t.spawn_at)) : 999;

    this._drawSpawnFlash(ctx, pos.x, pos.y, spawnAge, theme.rgb);
    this._drawAnchorVector(ctx, t, pos, heading, theme.rgb, nowSec);

    const tailLen = (t.type === 'jet_uav' || t.type === 'cruise_missile' || t.type === 'ballistic')
      ? 68 * scale
      : 42 * scale;
    this._drawWakeTrail(ctx, pos.x, pos.y, heading, tailLen, theme.rgb, nowSec);
    this._drawRadarSweep(ctx, pos.x, pos.y, heading, nowSec, theme.rgb, scale);
    this._drawCone(ctx, pos.x, pos.y, heading, 105 * scale, 26, theme.rgb);
    this._drawPulse(ctx, pos.x, pos.y, animPhase, theme.rgb, scale);
    this._drawPulse(ctx, pos.x, pos.y, (animPhase + 0.5) % 1, theme.rgb, scale);

    ctx.save();
    ctx.translate(pos.x, pos.y);
    ctx.scale(scale, scale);
    ctx.rotate((heading * Math.PI) / 180);
    ctx.beginPath();
    ctx.moveTo(0, -15);
    ctx.lineTo(10.5, 10.5);
    ctx.lineTo(0, 5.5);
    ctx.lineTo(-10.5, 10.5);
    ctx.closePath();
    ctx.fillStyle = theme.hex;
    ctx.fill();
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();
    ctx.restore();

    if (this.showLabels) {
      const cnt = t.count && t.count > 1 ? ` (${t.count}х)` : '';
      const label = `${t.num ? `#${t.num} ` : ''}${t.short || t.name || 'Ціль'}${cnt} → ${t.to_name || ''}`;
      ctx.save();
      ctx.font = `700 ${Math.round(12 * Math.max(0.85, Math.min(1.25, scale)))}px sans-serif`;
      const w = ctx.measureText(label).width + 16;
      const boxX = pos.x - w / 2;
      const boxY = pos.y + 17 * scale;

      ctx.fillStyle = 'rgba(12, 12, 16, 0.88)';
      ctx.fillRect(boxX, boxY, w, 22);
      ctx.strokeStyle = `rgba(${theme.rgb}, 0.75)`;
      ctx.lineWidth = 1;
      ctx.strokeRect(boxX, boxY, w, 22);

      ctx.fillStyle = '#ffffff';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(label, pos.x, boxY + 11);
      ctx.restore();
    }
  }

  start() {
    if (this._rafId) return;
    const loop = (ms) => {
      const dtSec = this._lastFrameMs ? Math.min(0.1, (ms - this._lastFrameMs) / 1000) : 0.016;
      this._lastFrameMs = ms;

      const ctx = this.ctx;
      ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
      const nowSec = (Date.now() / 1000) + this.serverOffsetSec;
      const phase = ((ms / 1000) % 1.4) / 1.4;

      for (const t of this.targets) {
        this._drawTarget(ctx, t, nowSec, phase, dtSec);
      }
      this._rafId = requestAnimationFrame(loop);
    };
    this._rafId = requestAnimationFrame(loop);
  }

  stop() {
    if (this._rafId) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
      this._lastFrameMs = null;
    }
  }
}
