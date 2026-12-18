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
    this._orbitAngle = new Map();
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
    for (const key of this._orbitAngle.keys()) {
      if (!activeIds.has(key)) this._orbitAngle.delete(key);
    }
  }

  setOptions({ showLabels, markerScale } = {}) {
    if (typeof showLabels === 'boolean') this.showLabels = showLabels;
    if (typeof markerScale === 'number') this.markerScale = markerScale;
  }

  _offsetLatLon(lat, lon, distKm, bearingDeg) {
    const R = 6371.0;
    const brng = (bearingDeg * Math.PI) / 180;
    const lat1 = (lat * Math.PI) / 180;
    const lon1 = (lon * Math.PI) / 180;
    const d = distKm / R;

    const lat2 = Math.asin(
      Math.sin(lat1) * Math.cos(d) + Math.cos(lat1) * Math.sin(d) * Math.cos(brng)
    );
    const lon2 = lon1 + Math.atan2(
      Math.sin(brng) * Math.sin(d) * Math.cos(lat1),
      Math.cos(d) - Math.sin(lat1) * Math.sin(lat2)
    );
    return [(lat2 * 180) / Math.PI, (lon2 * 180) / Math.PI];
  }

  _getTargetLatLon(target, nowSec, dtSec) {
    const to = target.to_coords;
    if (!Array.isArray(to) || to.length !== 2) return null;

    if (target.orbiting) {
      const prevAngle = this._orbitAngle.get(target.id) ?? 0;
      const nextAngle = prevAngle + dtSec * 1.45;
      this._orbitAngle.set(target.id, nextAngle);
      const deg = (nextAngle * 180) / Math.PI;
      return this._offsetLatLon(to[0], to[1], 1.4, deg);
    }

    if (target.lost_fix) return to;

    const from = target.from_coords;
    if (!Array.isArray(from) || from.length !== 2) return to;

    const baseTs = Number(target.spawn_at || target.updated_at || nowSec);
    const elapsed = Math.max(0, nowSec - baseTs);

    const dLat = (to[0] - from[0]) * 111.0;
    const dLon = (to[1] - from[1]) * 111.0 * Math.cos((from[0] * Math.PI) / 180);
    const distKm = Math.hypot(dLat, dLon);
    if (distKm < 0.6) return to;

    const speedKmh = Math.max(60, Number(target.speed || 195));
    const etaSec = Math.max(15, (distKm / speedKmh) * 3600);
    const frac = Math.min(1.0, elapsed / etaSec);

    return [
      from[0] + (to[0] - from[0]) * frac,
      from[1] + (to[1] - from[1]) * frac
    ];
  }

  _getSmoothedLatLon(target, nowSec, dtSec) {
    const desired = this._getTargetLatLon(target, nowSec, dtSec);
    if (!desired) return null;

    if (target.orbiting) {
      this._smoothPos.set(target.id, desired);
      return desired;
    }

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
    if (type === 'jet_uav' || type === 'cruise_missile' || type === 'ballistic') {
      return { rgb: '239, 35, 60', hex: '#ef233c' };
    }
    if (type === 'kab') {
      return { rgb: '249, 115, 22', hex: '#f97316' };
    }
    if (type === 'fpv' || type === 'molniya' || type === 'lancet') {
      return { rgb: '74, 222, 128', hex: '#22c55e' };
    }
    return { rgb: '244, 63, 94', hex: '#f43f5e' };
  }

  _drawShape(ctx, type, hex) {
    ctx.beginPath();
    if (type === 'jet_uav') {
      ctx.moveTo(0, -16); ctx.lineTo(10, 2); ctx.lineTo(3.5, 2);
      ctx.lineTo(6.5, 14); ctx.lineTo(0, 9.5); ctx.lineTo(-6.5, 14);
      ctx.lineTo(-3.5, 2); ctx.lineTo(-10, 2); ctx.closePath();
    } else if (type === 'kab') {
      ctx.arc(0, -2, 7.5, Math.PI, 0);
      ctx.lineTo(5.5, 12); ctx.lineTo(-5.5, 12); ctx.closePath();
    } else if (type === 'cruise_missile' || type === 'ballistic') {
      ctx.moveTo(0, -16); ctx.lineTo(5, -4); ctx.lineTo(5, 10);
      ctx.lineTo(10, 14); ctx.lineTo(0, 11); ctx.lineTo(-10, 14);
      ctx.lineTo(-5, 10); ctx.lineTo(-5, -4); ctx.closePath();
    } else if (type === 'fpv' || type === 'molniya' || type === 'lancet') {
      ctx.moveTo(0, -12); ctx.lineTo(12, 0); ctx.lineTo(0, 12); ctx.lineTo(-12, 0); ctx.closePath();
    } else {
      ctx.moveTo(0, -15); ctx.lineTo(10.5, 10.5); ctx.lineTo(0, 5.5); ctx.lineTo(-10.5, 10.5); ctx.closePath();
    }
    ctx.fillStyle = hex;
    ctx.fill();
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();
  }

  _drawSpawnFlash(ctx, x, y, ageSec, rgb) {
    if (ageSec < 0 || ageSec > 2.2) return;
    const p = ageSec / 2.2;
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, 14 + p * 54, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${rgb}, ${Math.max(0, (1 - p) * 0.65).toFixed(3)})`;
    ctx.lineWidth = 2.5 * (1 - p * 0.6);
    ctx.stroke();
    ctx.restore();
  }

  _drawOrbitRing(ctx, target, rgb) {
    if (!target.orbiting || !Array.isArray(target.to_coords)) return;
    const center = this.worldToScreen(target.to_coords[0], target.to_coords[1]);
    const edge = this._offsetLatLon(target.to_coords[0], target.to_coords[1], 1.4, 0);
    const pEdge = this.worldToScreen(edge[0], edge[1]);
    if (!center || !pEdge) return;
    const r = Math.max(14, Math.hypot(pEdge.x - center.x, pEdge.y - center.y));
    ctx.save();
    ctx.setLineDash([5, 5]);
    ctx.beginPath();
    ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${rgb}, 0.55)`;
    ctx.lineWidth = 1.6;
    ctx.stroke();
    ctx.restore();
  }

  _drawRadarSweep(ctx, x, y, headingDeg, timeSec, rgb, scale) {
    const sweepAngle = ((headingDeg - 90) * Math.PI) / 180 + Math.sin(timeSec * 2.4) * 0.35;
    const len = 54 * scale;
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.arc(x, y, len, sweepAngle - 0.42, sweepAngle + 0.42);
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
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, (9 + phase * 24) * scale, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${rgb}, ${Math.max(0, (1 - phase) * 0.55).toFixed(3)})`;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.restore();
  }

  _drawWakeTrail(ctx, x, y, headingDeg, tailLenPx, rgb, timeSec) {
    const backRad = ((headingDeg + 180 - 90) * Math.PI) / 180;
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

    for (let i = 0; i < 3; i++) {
      const f = (timeSec * 1.4 + i * 0.33) % 1;
      const px = x + (tx - x) * f;
      const py = y + (ty - y) * f;
      ctx.beginPath();
      ctx.arc(px, py, (1 - f) * 2.8 + 0.8, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(255, 255, 255, ${(1 - f) * 0.75})`;
      ctx.fill();
    }
    ctx.restore();
  }

  _drawAnchorVector(ctx, t, pos, rgb, timeSec) {
    if (!t.anchor_start || !Array.isArray(t.from_coords)) return;
    const pFrom = this.worldToScreen(t.from_coords[0], t.from_coords[1]);
    if (!pFrom || Math.hypot(pos.x - pFrom.x, pos.y - pFrom.y) < 8) return;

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
    const theme = this._getThemeColor(t.type);
    const spawnAge = t.spawn_at ? (nowSec - Number(t.spawn_at)) : 999;

    let heading = Number(t.heading || 0);
    if (t.orbiting) {
      const ang = this._orbitAngle.get(t.id) ?? 0;
      heading = ((ang * 180) / Math.PI + 90) % 360;
    } else if (Array.isArray(t.from_coords) && Array.isArray(t.to_coords)) {
      const pFrom = this.worldToScreen(t.from_coords[0], t.from_coords[1]);
      const pTo = this.worldToScreen(t.to_coords[0], t.to_coords[1]);
      if (pFrom && pTo && Math.hypot(pTo.x - pFrom.x, pTo.y - pFrom.y) > 6) {
        heading = ((Math.atan2(pTo.y - pFrom.y, pTo.x - pFrom.x) * 180) / Math.PI + 90 + 360) % 360;
      }
    }

    ctx.save();
    if (t.lost_fix) ctx.globalAlpha = 0.48;

    this._drawSpawnFlash(ctx, pos.x, pos.y, spawnAge, theme.rgb);
    this._drawOrbitRing(ctx, t, theme.rgb);
    this._drawAnchorVector(ctx, t, pos, theme.rgb, nowSec);

    if (!t.lost_fix) {
      const tailLen = (t.type === 'jet_uav' || t.type === 'cruise_missile' || t.type === 'ballistic')
        ? 68 * scale : 42 * scale;
      this._drawWakeTrail(ctx, pos.x, pos.y, heading, tailLen, theme.rgb, nowSec);
      this._drawRadarSweep(ctx, pos.x, pos.y, heading, nowSec, theme.rgb, scale);
      this._drawCone(ctx, pos.x, pos.y, heading, 105 * scale, 26, theme.rgb);
      this._drawPulse(ctx, pos.x, pos.y, animPhase, theme.rgb, scale);
      this._drawPulse(ctx, pos.x, pos.y, (animPhase + 0.5) % 1, theme.rgb, scale);
    }

    ctx.save();
    ctx.translate(pos.x, pos.y);
    ctx.scale(scale, scale);
    ctx.rotate((heading * Math.PI) / 180);
    this._drawShape(ctx, t.type, theme.hex);
    ctx.restore();

    if (this.showLabels) {
      const cnt = t.count && t.count > 1 ? ` (${t.count}х)` : '';
      const suffix = t.orbiting ? 'кружляє' : (t.to_name || '');
      const label = `${t.num ? `#${t.num} ` : ''}${t.short || t.name || 'Ціль'}${cnt} → ${suffix}`;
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
    }
    ctx.restore();
  }

  start() {
    if (this._rafId) return;
    const loop = (ms) => {
      const dtSec = this._lastFrameMs ? Math.min(0.1, (ms - this._lastFrameMs) / 1000) : 0.016;
      this._lastFrameMs = ms;

      const ctx = this.ctx;
      const w = this.canvas.clientWidth || window.innerWidth;
      const h = this.canvas.clientHeight || window.innerHeight;
      ctx.clearRect(0, 0, w, h);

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
