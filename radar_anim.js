class RadarAnimator {
  constructor(canvas, worldToScreen) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.worldToScreen = worldToScreen;
    this.targets = [];
    this.serverOffsetSec = 0;
    this.showLabels = true;
    this.markerScale = 0.88;
    this._rafId = null;
    this._smoothPos = new Map();
    this._smoothHeading = new Map();
    this._lastFrameMs = null;
    this._orbitAngle = new Map();
    this._maxProgress = new Map();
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
    for (const key of this._smoothHeading.keys()) {
      if (!activeIds.has(key)) this._smoothHeading.delete(key);
    }
    for (const key of this._orbitAngle.keys()) {
      if (!activeIds.has(key)) this._orbitAngle.delete(key);
    }
    for (const key of this._maxProgress.keys()) {
      const id = key.split(':')[0];
      if (!activeIds.has(id)) this._maxProgress.delete(key);
    }
  }

  setOptions() {
    this.showLabels = true;
    this.markerScale = 0.88;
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

  _lerpAngle(prev, next, alpha) {
    let diff = ((next - prev + 540) % 360) - 180;
    return (prev + diff * alpha + 360) % 360;
  }

  _getThemeColor(type) {
    if (
      type === 'kab' || type === 'jet_uav' || type === 'cruise_missile' ||
      type === 'ballistic' || type === 'su34' || type === 'su35' ||
      type === 'su30' || type === 'su57' || type === 'aviation'
    ) {
      return { rgb: '239, 35, 60', hex: '#ef233c' };
    }
    if (type === 'fpv' || type === 'molniya' || type === 'lancet') {
      return { rgb: '34, 197, 94', hex: '#22c55e' };
    }
    if (type === 'recon_uav') {
      return { rgb: '56, 189, 248', hex: '#38bdf8' };
    }
    if (type === 'mlrs' || type === 'artillery') {
      return { rgb: '245, 158, 11', hex: '#f59e0b' };
    }
    return { rgb: '244, 63, 94', hex: '#f43f5e' };
  }

  _drawShape(ctx, type, hex) {
    ctx.beginPath();
    if (type === 'jet_uav') {
      ctx.moveTo(0, -15); ctx.lineTo(11, 4); ctx.lineTo(4, 4);
      ctx.lineTo(6, 13); ctx.lineTo(0, 9); ctx.lineTo(-6, 13);
      ctx.lineTo(-4, 4); ctx.lineTo(-11, 4); ctx.closePath();
    } else if (type === 'kab') {
      ctx.moveTo(0, -14); ctx.lineTo(3.2, -7); ctx.lineTo(11, 0); ctx.lineTo(11, 3);
      ctx.lineTo(3.2, 2); ctx.lineTo(3.2, 10); ctx.lineTo(6, 13); ctx.lineTo(0, 11.5);
      ctx.lineTo(-6, 13); ctx.lineTo(-3.2, 10); ctx.lineTo(-3.2, 2); ctx.lineTo(-11, 3);
      ctx.lineTo(-11, 0); ctx.lineTo(-3.2, -7); ctx.closePath();
    } else if (type === 'su34' || type === 'su35' || type === 'su30' || type === 'su57' || type === 'aviation') {
      ctx.moveTo(0, -16); ctx.lineTo(3.5, -5); ctx.lineTo(13, 3); ctx.lineTo(13, 6);
      ctx.lineTo(3.5, 4); ctx.lineTo(6, 13); ctx.lineTo(2, 13); ctx.lineTo(0, 10);
      ctx.lineTo(-2, 13); ctx.lineTo(-6, 13); ctx.lineTo(-3.5, 4); ctx.lineTo(-13, 6);
      ctx.lineTo(-13, 3); ctx.lineTo(-3.5, -5); ctx.closePath();
    } else if (type === 'cruise_missile' || type === 'ballistic') {
      ctx.moveTo(0, -16); ctx.lineTo(3.5, -7); ctx.lineTo(3.5, 8);
      ctx.lineTo(8, 13); ctx.lineTo(0, 10); ctx.lineTo(-8, 13);
      ctx.lineTo(-3.5, 8); ctx.lineTo(-3.5, -7); ctx.closePath();
    } else if (type === 'fpv' || type === 'molniya' || type === 'lancet') {
      ctx.moveTo(0, -10); ctx.lineTo(10, 0); ctx.lineTo(0, 10); ctx.lineTo(-10, 0); ctx.closePath();
    } else if (type === 'mlrs' || type === 'artillery') {
      ctx.moveTo(0, -11); ctx.lineTo(8, 9); ctx.lineTo(0, 4); ctx.lineTo(-8, 9); ctx.closePath();
    } else {
      ctx.moveTo(0, -14); ctx.lineTo(10.5, 10); ctx.lineTo(0, 5.5); ctx.lineTo(-10.5, 10); ctx.closePath();
    }
    ctx.fillStyle = hex;
    ctx.fill();
    ctx.lineWidth = 1.4;
    ctx.strokeStyle = '#ffffff';
    ctx.stroke();
  }

  _drawHeadingBeam(ctx, x, y, headingDeg, lenPx, rgb) {
    const rad = ((headingDeg - 90) * Math.PI) / 180;
    const tx = x + Math.cos(rad) * lenPx;
    const ty = y + Math.sin(rad) * lenPx;
    const grad = ctx.createLinearGradient(x, y, tx, ty);
    grad.addColorStop(0, `rgba(${rgb}, 0.85)`);
    grad.addColorStop(1, `rgba(${rgb}, 0.0)`);
    ctx.save();
    ctx.beginPath();
    ctx.setLineDash([6, 4]);
    ctx.moveTo(x, y);
    ctx.lineTo(tx, ty);
    ctx.strokeStyle = grad;
    ctx.lineWidth = 2.2;
    ctx.stroke();
    ctx.restore();
  }

  _drawWakeTrail(ctx, x, y, headingDeg, tailLenPx, rgb) {
    const backRad = ((headingDeg + 180 - 90) * Math.PI) / 180;
    const tx = x + Math.cos(backRad) * tailLenPx;
    const ty = y + Math.sin(backRad) * tailLenPx;
    const grad = ctx.createLinearGradient(x, y, tx, ty);
    grad.addColorStop(0, `rgba(${rgb}, 0.65)`);
    grad.addColorStop(1, `rgba(${rgb}, 0.0)`);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(tx, ty);
    ctx.strokeStyle = grad;
    ctx.lineWidth = 2.4;
    ctx.stroke();
    ctx.restore();
  }

  _drawPulse(ctx, x, y, phase, rgb, scale) {
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, (8 + phase * 18) * scale, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${rgb}, ${Math.max(0, (1 - phase) * 0.45).toFixed(3)})`;
    ctx.lineWidth = 1.6;
    ctx.stroke();
    ctx.restore();
  }

  _drawOrbitRing(ctx, toCoords, rgb) {
    const center = this.worldToScreen(toCoords[0], toCoords[1]);
    const edge = this._offsetLatLon(toCoords[0], toCoords[1], 1.35, 0);
    const pEdge = this.worldToScreen(edge[0], edge[1]);
    if (!center || !pEdge) return;
    const r = Math.max(14, Math.hypot(pEdge.x - center.x, pEdge.y - center.y));
    ctx.save();
    ctx.setLineDash([5, 5]);
    ctx.beginPath();
    ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${rgb}, 0.55)`;
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.restore();
  }

  _drawOneIcon(ctx, pos, heading, t, theme, scale, animPhase, labelSuffix = '') {
    if (!t.lost_fix) {
      this._drawHeadingBeam(ctx, pos.x, pos.y, heading, 78 * scale, theme.rgb);
      const tailLen = (t.type === 'jet_uav' || t.type === 'kab' || t.type === 'cruise_missile' || t.type === 'su34')
        ? 44 * scale : 30 * scale;
      this._drawWakeTrail(ctx, pos.x, pos.y, heading, tailLen, theme.rgb);
      this._drawPulse(ctx, pos.x, pos.y, animPhase, theme.rgb, scale);
    }

    ctx.save();
    ctx.translate(pos.x, pos.y);
    ctx.scale(scale, scale);
    ctx.rotate((heading * Math.PI) / 180);
    this._drawShape(ctx, t.type, theme.hex);
    ctx.restore();

    if (this.showLabels) {
      const altTxt = t.alt ? ` · ${t.alt}м` : '';
      const suffix = labelSuffix || (t.orbiting ? 'кружляє' : (t.to_name || ''));
      const label = `${t.num ? `#${t.num} ` : ''}${t.short || t.name || 'Ціль'}${altTxt} → ${suffix}`;
      ctx.font = '700 11px sans-serif';
      const w = ctx.measureText(label).width + 14;
      const boxX = pos.x - w / 2;
      const boxY = pos.y + 15 * scale;

      ctx.fillStyle = 'rgba(10, 10, 14, 0.88)';
      ctx.fillRect(boxX, boxY, w, 20);
      ctx.strokeStyle = `rgba(${theme.rgb}, 0.72)`;
      ctx.lineWidth = 1;
      ctx.strokeRect(boxX, boxY, w, 20);

      ctx.fillStyle = '#ffffff';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(label, pos.x, boxY + 10);
    }
  }

  _drawTarget(ctx, t, nowSec, animPhase, dtSec) {
    const to = t.to_coords;
    if (!Array.isArray(to) || to.length !== 2) return;

    const scale = this.markerScale;
    const theme = this._getThemeColor(t.type);

    if (t.orbiting) {
      const prevAngle = this._orbitAngle.get(t.id) ?? 0;
      const nextAngle = prevAngle + dtSec * 1.45;
      this._orbitAngle.set(t.id, nextAngle);
      this._drawOrbitRing(ctx, to, theme.rgb);

      const count = Math.max(1, Number(t.count || 1));
      for (let i = 0; i < count; i++) {
        const ang = nextAngle + (i * Math.PI * 2) / count;
        const deg = (ang * 180) / Math.PI;
        const ll = this._offsetLatLon(to[0], to[1], 1.35, deg);
        const pos = this.worldToScreen(ll[0], ll[1]);
        if (!pos) continue;
        const heading = (deg + 90) % 360;
        this._drawOneIcon(ctx, pos, heading, t, theme, scale, animPhase, i === 0 ? 'кружляє' : '');
      }
      return;
    }

    let desired = to;
    let arrived = true;
    const from = t.from_coords;
    if (Array.isArray(from) && from.length === 2 && !t.lost_fix) {
      const baseTs = Number(t.spawn_at || t.updated_at || nowSec);
      const elapsed = Math.max(0, nowSec - baseTs);
      const dLat = (to[0] - from[0]) * 111.0;
      const dLon = (to[1] - from[1]) * 111.0 * Math.cos((from[0] * Math.PI) / 180);
      const distKm = Math.hypot(dLat, dLon);
      if (distKm >= 0.6) {
        const speedKmh = Math.max(60, Number(t.speed || 195));
        const etaSec = Math.max(12, (distKm / speedKmh) * 3600);
        const progKey = `${t.id}:${to[0].toFixed(3)},${to[1].toFixed(3)}`;
        const prevFrac = this._maxProgress.get(progKey) || 0;
        const frac = Math.max(prevFrac, Math.min(1.0, elapsed / etaSec));
        this._maxProgress.set(progKey, frac);
        arrived = frac >= 0.99;
        desired = [
          from[0] + (to[0] - from[0]) * frac,
          from[1] + (to[1] - from[1]) * frac
        ];
      }
    }

    const prev = this._smoothPos.get(t.id);
    const blend = Math.min(1, dtSec * 6.5);
    const cur = prev
      ? [prev[0] + (desired[0] - prev[0]) * blend, prev[1] + (desired[1] - prev[1]) * blend]
      : desired;
    this._smoothPos.set(t.id, cur);

    const pos = this.worldToScreen(cur[0], cur[1]);
    if (!pos) return;

    let targetHeading = Number(t.heading || 0);
    if (!arrived && Array.isArray(from) && Array.isArray(to)) {
      const pFrom = this.worldToScreen(from[0], from[1]);
      const pTo = this.worldToScreen(to[0], to[1]);
      if (pFrom && pTo && Math.hypot(pTo.x - pFrom.x, pTo.y - pFrom.y) > 6) {
        targetHeading = ((Math.atan2(pTo.y - pFrom.y, pTo.x - pFrom.x) * 180) / Math.PI + 90 + 360) % 360;
      }
    }

    const prevH = this._smoothHeading.get(t.id);
    const smoothH = prevH === undefined ? targetHeading : this._lerpAngle(prevH, targetHeading, Math.min(1, dtSec * 5.0));
    this._smoothHeading.set(t.id, smoothH);

    if (!arrived && t.anchor_start && Array.isArray(from)) {
      const pFrom = this.worldToScreen(from[0], from[1]);
      if (pFrom && Math.hypot(pos.x - pFrom.x, pos.y - pFrom.y) > 8) {
        ctx.save();
        ctx.setLineDash([6, 6]);
        ctx.lineDashOffset = -(nowSec * 24) % 12;
        ctx.beginPath();
        ctx.moveTo(pFrom.x, pFrom.y);
        ctx.lineTo(pos.x, pos.y);
        ctx.strokeStyle = `rgba(${theme.rgb}, 0.55)`;
        ctx.lineWidth = 1.8;
        ctx.stroke();
        ctx.restore();
      }
    }

    this._drawOneIcon(ctx, pos, smoothH, t, theme, scale, animPhase);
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
