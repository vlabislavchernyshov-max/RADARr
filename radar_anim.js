const radarAnimLayers = new Map();
let radarServerOffsetSec = 0;

function offsetLatLonKm(lat, lon, bearingDeg, distKm) {
  const br = (bearingDeg * Math.PI) / 180;
  const dLat = (distKm / 111.32) * Math.cos(br);
  const dLon = (distKm / (111.32 * Math.max(0.25, Math.cos((lat * Math.PI) / 180)))) * Math.sin(br);
  return [lat + dLat, lon + dLon];
}

function bearingDeg(a, b) {
  const toRad = (d) => (d * Math.PI) / 180;
  const dLon = toRad(b[1] - a[1]);
  const y = Math.sin(dLon) * Math.cos(toRad(b[0]));
  const x = Math.cos(toRad(a[0])) * Math.sin(toRad(b[1])) -
            Math.sin(toRad(a[0])) * Math.cos(toRad(b[1])) * Math.cos(dLon);
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

function computeAnimatedTarget(t, nowSec) {
  const dst = t.to_coords || [47.8388, 35.1396];
  const elapsed = Math.max(0, nowSec - (t.spawn_at || t.updated_at || nowSec));

  if (t.orbiting) {
    const rKm = t.orbit_radius_km || 6.5;
    const dir = t.orbit_direction || 1;
    const speedDeg = t.orbit_speed_deg_s || 34;
    const phase = t.orbit_phase_deg || 0;
    const ang = phase + dir * speedDeg * elapsed;
    const pos = offsetLatLonKm(dst[0], dst[1], ang, rKm);
    const nextPos = offsetLatLonKm(dst[0], dst[1], ang + dir * 6, rKm);
    const heading = bearingDeg(pos, nextPos);

    const arcPts = [];
    for (let i = 10; i >= 0; i--) {
      arcPts.push(offsetLatLonKm(dst[0], dst[1], ang - dir * i * 5.5, rKm));
    }
    return { pos, heading, arcPts, orbitCenter: dst, orbitRadiusM: rKm * 1000 };
  }

  const src = t.from_coords;
  if (!src) return { pos: dst, heading: t.heading || 0, arcPts: [dst] };

  const dx = dst[0] - src[0];
  const dy = dst[1] - src[1];
  const distKm = Math.hypot(dx * 111.32, dy * 111.32 * Math.cos((dst[0] * Math.PI) / 180));
  const speedKmS = Math.max(40, t.speed || 200) / 3600;
  const progress = distKm > 0.05 ? Math.min(1, (speedKmS * elapsed) / distKm) : 1;

  const wobbleKm = (t.wobble_amp_km || 0.35) * Math.sin(elapsed * 2.2 + (t.num || 1));
  const basePos = [src[0] + dx * progress, src[1] + dy * progress];
  const heading = bearingDeg(src, dst);
  const pos = progress < 1 ? offsetLatLonKm(basePos[0], basePos[1], heading + 90, wobbleKm * 0.25) : dst;

  const trail = Array.isArray(t.trail) ? t.trail.slice() : [src];
  trail.push(pos);
  return { pos, heading, arcPts: trail };
}

function computeClusterOffsets(targets, nowSec) {
  const positions = targets.map((t) => ({ id: t.id, pos: computeAnimatedTarget(t, nowSec).pos }));
  const offsets = new Map();
  const used = new Set();

  for (let i = 0; i < positions.length; i++) {
    if (used.has(i)) continue;
    const group = [i];
    used.add(i);
    for (let j = i + 1; j < positions.length; j++) {
      if (used.has(j)) continue;
      const dLat = (positions[i].pos[0] - positions[j].pos[0]) * 111.32;
      const dLon = (positions[i].pos[1] - positions[j].pos[1]) * 74.5;
      if (Math.hypot(dLat, dLon) < 5.5) {
        group.push(j);
        used.add(j);
      }
    }
    if (group.length === 1) {
      offsets.set(positions[group[0]].id, [0, 0]);
    } else {
      group.forEach((idx, k) => {
        const angle = (k / group.length) * Math.PI * 2;
        offsets.set(positions[idx].id, [Math.round(Math.cos(angle) * 58), Math.round(Math.sin(angle) * 34)]);
      });
    }
  }
  return offsets;
}

function renderRadarFrame(map, data) {
  if (!data || !Array.isArray(data.targets)) return;
  if (data.server_ts) radarServerOffsetSec = data.server_ts - Date.now() / 1000;
  const nowSec = Date.now() / 1000 + radarServerOffsetSec;
  const aliveIds = new Set();
  const clusterOffsets = computeClusterOffsets(data.targets, nowSec);

  for (const t of data.targets) {
    aliveIds.add(t.id);
    const anim = computeAnimatedTarget(t, nowSec);
    const [dx, dy] = clusterOffsets.get(t.id) || [0, 0];
    const cntLabel = (t.count && t.count > 1) ? ` x${t.count}` : "";
    const tagText = `${t.short}${cntLabel}${t.orbiting ? " ↻" : ` • Курс ${Math.round(anim.heading)}°`}`;
    let entry = radarAnimLayers.get(t.id);

    if (!entry) {
      const icon = L.divIcon({
        className: "radar-target-wrap",
        html: `<div class="radar-icon radar-${t.type}" style="transform:rotate(${anim.heading}deg)">➤</div>
               <div class="radar-tag" style="transform:translate(${dx}px, ${dy}px)">${tagText}</div>`,
        iconSize: [36, 36],
        iconAnchor: [18, 18],
      });
      const marker = L.marker(anim.pos, { icon }).addTo(map);
      const trailLine = L.polyline(anim.arcPts, {
        color: t.orbiting ? "#ff6b6b" : "#ff2e2e",
        weight: t.orbiting ? 2.5 : 3,
        opacity: 0.75,
        dashArray: t.orbiting ? "6 6" : null,
      }).addTo(map);
      const orbitCircle = t.orbiting
        ? L.circle(anim.orbitCenter, {
            radius: anim.orbitRadiusM,
            color: "#ff4d4d",
            weight: 1.5,
            opacity: 0.45,
            dashArray: "4 8",
            fillOpacity: 0.05,
          }).addTo(map)
        : null;
      entry = { marker, trailLine, orbitCircle };
      radarAnimLayers.set(t.id, entry);
    } else {
      entry.marker.setLatLng(anim.pos);
      entry.trailLine.setLatLngs(anim.arcPts);
      if (entry.orbitCircle && anim.orbitCenter) entry.orbitCircle.setLatLng(anim.orbitCenter);
      const el = entry.marker.getElement();
      if (el) {
        const iconEl = el.querySelector(".radar-icon");
        const tagEl = el.querySelector(".radar-tag");
        if (iconEl) iconEl.style.transform = `rotate(${anim.heading}deg)`;
        if (tagEl) {
          tagEl.textContent = tagText;
          tagEl.style.transform = `translate(${dx}px, ${dy}px)`;
        }
      }
    }
  }

  for (const [id, entry] of radarAnimLayers.entries()) {
    if (!aliveIds.has(id)) {
      map.removeLayer(entry.marker);
      map.removeLayer(entry.trailLine);
      if (entry.orbitCircle) map.removeLayer(entry.orbitCircle);
      radarAnimLayers.delete(id);
    }
  }
}
