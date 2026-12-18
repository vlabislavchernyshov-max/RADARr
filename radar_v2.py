import asyncio
import hashlib
import json
import math
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import requests
from telethon import TelegramClient, events
from telethon.sessions import StringSession

try:
    from zoneinfo import ZoneInfo
    KYIV_TZ = ZoneInfo("Europe/Kyiv")
except Exception:
    KYIV_TZ = timezone(timedelta(hours=2))


def now_kyiv() -> datetime:
    return datetime.now(KYIV_TZ)


def ts_to_kyiv_str(ts_val: float, fmt: str = "%H:%M:%S") -> str:
    return datetime.fromtimestamp(float(ts_val), tz=KYIV_TZ).strftime(fmt)


def fmt_loc_name(name: str) -> str:
    n = str(name).strip()
    low = n.lower()
    if low in ("вх", "нх", "дд", "зп"):
        return low.upper()
    return n.capitalize()


API_ID = int(os.environ.get("API_ID", "0") or "0")
API_HASH = os.environ.get("API_HASH", "").strip()
SESSION_STRING = os.environ.get("SESSION_STRING", "").strip()
FIREBASE_CRED_JSON = os.environ.get("FIREBASE_CRED_JSON", "").strip()
FIREBASE_URL = os.environ.get(
    "FIREBASE_URL",
    "https://pulse-of-the-sky-zaporizhzhia-default-rtdb.europe-west1.firebasedatabase.app",
).rstrip("/")

CHANNELS = [c.strip() for c in os.environ.get("TG_CHANNELS", "eyes_everywhere_ua").split(",") if c.strip()]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCATIONS_FILE = os.environ.get("LOCATIONS_ZP_FILE", os.path.join(BASE_DIR, "locations_zp.json"))
OBLAST_DB_FILE = os.environ.get("OBLAST_DB_FILE", os.path.join(BASE_DIR, "oblast_db.json"))
STATE_FILE = os.path.join(BASE_DIR, "radar_state.json")
WEB_PORT = int(os.environ.get("PORT", "8000"))

ZP_CENTER = [47.8388, 35.1396]
MAX_ACTIVE_TARGETS = 40
MAX_FEED_ITEMS = 60
FEED_MAX_AGE_SEC = 3600
CLEANUP_INTERVAL_SEC = 4
POLL_INTERVAL_SEC = 3
VISUAL_SPEED_FACTOR = 1.0

SEED_LOCATIONS = {
    "запоріжжя": [47.8388, 35.1396], "зп": [47.8388, 35.1396], "центр": [47.8388, 35.1396],
    "вознесенівський": [47.8388, 35.1396], "фестивальна": [47.8385, 35.1380], "соборний": [47.8388, 35.1396],
    "маяковського": [47.8442, 35.1255], "райдуга": [47.8458, 35.1172], "троянди": [47.8260, 35.1180],
    "пушкіна": [47.8265, 35.1575], "парк перемоги": [47.8328, 35.1565], "славутич арена": [47.8575, 35.0985],
    "соцмісто": [47.8572, 35.1025], "металургів": [47.8585, 35.1055],
    "лівий берег": [47.8360, 35.1780], "ліве": [47.8825, 35.2050], "дд": [47.8825, 35.2050],
    "скворцова": [47.8870, 35.1580], "правий берег": [47.8680, 35.0580], "праве": [47.8680, 35.0580],
    "дніпрельстан": [47.8735, 35.0760], "зтз": [47.8885, 35.0725], "водосховище": [47.7650, 35.1350],
    "річпорт": [47.8655, 35.0920], "олександрівський": [47.8165, 35.1740], "малий ринок": [47.8140, 35.1680],
    "старе місто": [47.8130, 35.1740], "анголенко": [47.8065, 35.1815], "дубовка": [47.8085, 35.1580],
    "бомбей": [47.8260, 35.1620], "заводи": [47.8760, 35.1720], "набережна": [47.8240, 35.1280],
    "автовокзал": [47.7955, 35.1820], "запоріжжя-1": [47.7915, 35.1840],
    "мостозагін": [47.8015, 35.1620], "мостозагон": [47.8015, 35.1620],
    "жданівський": [47.8280, 35.1050], "острів": [47.8180, 35.0820],
    "шевчік": [47.8445, 35.2140], "шевчик": [47.8445, 35.2140], "шевченківський": [47.8445, 35.2140],
    "1-й шевчік": [47.8410, 35.2050], "2-й шевчік": [47.8470, 35.2210], "3-й шевчік": [47.8540, 35.2360],
    "зелений яр": [47.8360, 35.2320], "дімітрова": [47.8560, 35.2220], "військбуд": [47.8380, 35.2680],
    "леваневського": [47.8320, 35.2450], "мотор січ": [47.8250, 35.2050],
    "космос": [47.7755, 35.1920], "комунарський": [47.7755, 35.1920],
    "дослідна": [47.765089, 35.207219], "дослідна станція": [47.7680, 35.2250],
    "піски": [47.7580, 35.1880], "південний": [47.7580, 35.1880], "гребний канал": [47.7620, 35.1680],
    "бабурка": [47.8480, 35.0480], "хортицький": [47.8480, 35.0480], "село бабурка": [47.8260, 34.9920],
    "кічкас": [47.8825, 35.1610], "заводський": [47.8825, 35.1610], "запоріжсталь": [47.8720, 35.1680],
    "бородінський": [47.8920, 35.0580], "бородок": [47.8920, 35.0580],
    "осипенківський": [47.8780, 35.0420], "осипок": [47.8780, 35.0420], "дніпровський": [47.8780, 35.0580],
    "великий луг": [47.9080, 35.0550], "дніпрогес": [47.8692, 35.0875], "гребля": [47.8692, 35.0875],
    "арочний": [47.8468, 35.0685], "арковий": [47.8468, 35.0685], "вантовий": [47.8315, 35.0985],
    "мости": [47.8315, 35.0985], "тиражна": [47.8520, 35.0680], "полуторка": [47.7620, 35.2250],
    "верхня хортиця": [47.8320, 35.0520], "вх": [47.8320, 35.0520],
    "нижня хортиця": [47.7680, 35.0720], "нх": [47.7680, 35.0720], "хортиця": [47.8180, 35.0820],
    "аеропорт": [47.8669, 35.3156], "балабине": [47.7445, 35.2210], "кушугум": [47.6750, 35.2120],
    "малокатеринівка": [47.6580, 35.2420], "приморське": [47.6190, 35.2910],
    "степногірськ": [47.5892, 35.3611], "комішуваха": [47.7194, 35.5247], "комишуваха": [47.7194, 35.5247],
    "новоіванівка": [47.7967, 35.6417], "новоіванівка_схід": [47.7750, 36.4450],
    "новотаврійське": [47.7580, 35.5120], "степне": [47.7950, 35.3080], "розумівка": [47.7520, 35.1340],
    "біленьке": [47.6210, 35.0420], "канівське": [47.6980, 35.0850], "яковлеве": [47.6280, 35.3150],
    "василівка": [47.4367, 35.2800], "веселе (василівський)": [47.4200, 35.2000], "веселе": [47.0150, 34.9150],
    "оріхів": [47.5667, 35.7833], "гуляйполе": [47.6610, 36.2650], "пологи": [47.4760, 36.2540],
    "дніпропетровщина": [48.1200, 35.4500], "донеччина": [48.0500, 37.5500], "херсонщина": [47.2500, 34.4500],
}

BRIDGES_DB = {
    "dniproges": {"name": "Гребля ДніпроГЕС", "coords": [47.8692, 35.0875], "keywords": ["дніпрогес", "гребл", "плотин", "гес"]},
    "preobrazhensky": {"name": "Міст Преображенського", "coords": [47.8152, 35.1068], "keywords": ["преображенськ", "міст на космос", "міст на хортиц"]},
    "arochny": {"name": "Арочний міст", "coords": [47.8468, 35.0685], "keywords": ["арочн", "арков", "старий дніпро", "міст на бабурк"]},
    "vantovy": {"name": "Вантовий міст", "coords": [47.8315, 35.0985], "keywords": ["вантов", "новий міст", "нові мости"]},
}

BRIDGE_CLOSE_WORDS = ["перекрит", "закрит", "рух зупинено", "немає проїзду", "обмежено рух", "перекрили", "закрили"]
BRIDGE_OPEN_WORDS = ["відкрит", "відкрили", "відновлено", "відновили", "проїзд вільний", "знято перекриття"]

THREATS_DICT = {
    "jet_uav": {"name": "Реактивний БпЛА", "short": "Реактив", "speed": 650, "ttl": 240, "keywords": ["реактив", "герань-3", "швидкісний бпла"]},
    "shahed": {"name": "Шахед", "short": "Шахед", "speed": 195, "ttl": 360, "keywords": ["шахед", "герань", "мопед", "shahed"]},
    "unknown_uav": {"name": "Невідомий БпЛА", "short": "БпЛА", "speed": 175, "ttl": 300, "keywords": ["невідомий бпла", "бпла", "дрон"]},
    "banderol": {"name": "Бандероль", "short": "Бандероль", "speed": 260, "ttl": 240, "keywords": ["бандерол"]},
    "recon_uav": {"name": "Розвідувальний БпЛА", "short": "Розвідник", "speed": 125, "ttl": 420, "keywords": ["розвід", "орлан", "зала", "zala", "supercam"]},
    "molniya": {"name": "БпЛА Молнія", "short": "Молнія", "speed": 135, "ttl": 240, "keywords": ["молні", "блискавк"]},
    "lancet": {"name": "Ланцет", "short": "Ланцет", "speed": 125, "ttl": 210, "keywords": ["ланцет", "lancet"]},
    "fpv": {"name": "FPV-дрон", "short": "FPV", "speed": 110, "ttl": 180, "keywords": ["fpv", "фпв", "камікадзе"]},
    "su34": {"name": "Су-34", "short": "Су-34", "speed": 1150, "ttl": 240, "keywords": ["су-34", "su-34"]},
    "su35": {"name": "Су-35", "short": "Су-35", "speed": 1350, "ttl": 240, "keywords": ["су-35", "su-35"]},
    "su30": {"name": "Су-30", "short": "Су-30", "speed": 1250, "ttl": 240, "keywords": ["су-30", "su-30"]},
    "su57": {"name": "Су-57", "short": "Су-57", "speed": 1450, "ttl": 240, "keywords": ["су-57", "su-57"]},
    "aviation": {"name": "Авіація", "short": "Авіація", "speed": 1150, "ttl": 240, "keywords": ["борт", "тактична авіація", "авіаці"]},
    "kab": {"name": "КАБ", "short": "КАБ", "speed": 850, "ttl": 600, "keywords": ["каб", "уаб", "фаб"]},
    "cruise_missile": {"name": "Ракета", "short": "Ракета", "speed": 850, "ttl": 150, "keywords": ["крилата", "х-59", "х-69", "калібр", "ракет"]},
    "ballistic": {"name": "Балістика", "short": "Балістика", "speed": 3200, "ttl": 120, "keywords": ["балістик", "іскандер", "кинджал"]},
    "mlrs": {"name": "РСЗВ", "short": "РСЗВ", "speed": 1500, "ttl": 120, "keywords": ["рсзв", "град", "ураган", "смерч"]},
    "artillery": {"name": "Артилерія", "short": "Арта", "speed": 1200, "ttl": 120, "keywords": ["арта", "артилері", "обстріл"]},
}

DISMISS_WORDS = ["впало", "впали", "впав", "приліт", "прильоти", "вибух", "мінус", "збито", "збили", "ліквідовано", "відбій"]
LOST_FIX_WORDS = ["без фіксац", "не фіксац", "не фіксу", "втрата фіксац", "зник з радар", "локаційно"]
NEWS_STOP_RE = re.compile(r"\b(втратило\s+ще\s+одну\s+частинку|пригоди|історії|руен\w*)\b", re.IGNORECASE)


def safe_print(msg: str) -> None:
    print(str(msg), flush=True)


def _norm_match(s: str) -> str:
    return (
        str(s or "")
        .lower()
        .replace("ь", "")
        .replace("’", "'")
        .replace("ё", "е")
    )


def load_locations() -> dict[str, list[float]]:
    merged = {k.lower(): [float(v[0]), float(v[1])] for k, v in SEED_LOCATIONS.items()}
    for path in (OBLAST_DB_FILE, LOCATIONS_FILE):
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                continue
            loaded_cnt = 0
            for k, v in data.items():
                key = str(k).strip().lower()
                if len(key) < 2:
                    continue
                if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
                    merged[key] = [float(v[0]), float(v[1])]
                    loaded_cnt += 1
                elif isinstance(v, dict) and "lat" in v and "lon" in v:
                    merged[key] = [float(v["lat"]), float(v["lon"])]
                    loaded_cnt += 1
                elif isinstance(v, list) and v and isinstance(v[0], dict):
                    lat, lon = v[0].get("lat"), v[0].get("lon")
                    if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                        merged[key] = [float(lat), float(lon)]
                        loaded_cnt += 1
            safe_print(f"[LOC] Завантажено {loaded_cnt} точок з {os.path.basename(path)}")
        except Exception as e:
            safe_print(f"[LOC] Помилка {path}: {e}")
    return merged


LOCATIONS = load_locations()
active_targets: dict[str, dict] = {}
active_bridges: dict[str, dict] = {}
recent_messages: list[dict] = []
_state_lock = threading.Lock()
_http_session = requests.Session()
_last_pushed_hash = ""
_tot_cache = {"ts": 0.0, "geojson": None}
_fb_db_ref = None

if FIREBASE_CRED_JSON and FIREBASE_URL:
    try:
        import firebase_admin
        from firebase_admin import credentials, db
        cred = credentials.Certificate(json.loads(FIREBASE_CRED_JSON))
        if not firebase_admin._apps:
            firebase_admin.initialize_app(cred, {"databaseURL": FIREBASE_URL})
        _fb_db_ref = db.reference("/radar")
        safe_print("[FIREBASE] Admin SDK підключено")
    except Exception as e:
        safe_print(f"[FIREBASE] Admin SDK помилка: {e}")


def haversine_km(c1, c2) -> float:
    if not c1 or not c2:
        return 9999.0
    lat1, lon1, lat2, lon2 = map(math.radians, [c1[0], c1[1], c2[0], c2[1]])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def calc_bearing(c1, c2) -> int:
    if not c1 or not c2:
        return 0
    lat1, lon1, lat2, lon2 = map(math.radians, [c1[0], c1[1], c2[0], c2[1]])
    dlon = lon2 - lon1
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return int(round((math.degrees(math.atan2(y, x)) + 360) % 360))


def detect_threat(text: str) -> str | None:
    low = text.lower()
    for t_key in (
        "jet_uav", "shahed", "banderol", "recon_uav", "molniya", "lancet", "fpv",
        "su34", "su35", "su30", "su57", "aviation", "kab", "ballistic",
        "cruise_missile", "mlrs", "artillery", "unknown_uav",
    ):
        if any(kw in low for kw in THREATS_DICT[t_key]["keywords"]):
            return t_key
    return None


def extract_locations(text: str) -> list[tuple[str, list[float]]]:
    low = _norm_match(text)
    if "тдт веселе" in low and "василів" in low and "веселе (василівський)" in LOCATIONS:
        low = low.replace("веселе", "веселе (василівський)")
    found = []
    for name, coords in LOCATIONS.items():
        if len(name) < 2:
            continue
        nm = _norm_match(name)
        stem = nm[:-1] if len(nm) >= 5 and nm[-1] in "аяеоіуй" else nm
        pat = re.compile(r"(?<!\w)" + re.escape(stem) + r"\w*(?!\w)")
        for m in pat.finditer(low):
            found.append((m.start(), m.end() - m.start(), name, coords))
    found.sort(key=lambda x: (x[0], -x[1]))
    out = []
    last_end = -1
    for pos, length, name, coords in found:
        if pos < last_end:
            continue
        out.append((name, coords))
        last_end = pos + length
    return out


def check_bridge_alerts(text_low: str, now_ts: float) -> None:
    for clause in re.split(r"[,.;!\n]+", text_low):
        is_closed = any(w in clause for w in BRIDGE_CLOSE_WORDS)
        is_opened = any(w in clause for w in BRIDGE_OPEN_WORDS)
        if not (is_closed or is_opened):
            continue
        for b_id, b_info in BRIDGES_DB.items():
            if any(kw in clause for kw in b_info["keywords"]):
                if is_closed:
                    active_bridges[b_id] = {
                        "id": b_id,
                        "name": b_info["name"],
                        "coords": b_info["coords"],
                        "status": "ПЕРЕКРИТО",
                        "updated_at": now_ts,
                        "updated_str": now_kyiv().strftime("%H:%M"),
                    }
                elif is_opened:
                    active_bridges.pop(b_id, None)


def build_payload() -> dict:
    with _state_lock:
        now = time.time()
        expired = [tid for tid, t in active_targets.items() if now - t["updated_at"] > t.get("ttl", 360)]
        for tid in expired:
            del active_targets[tid]
        visible = [t for t in active_targets.values() if not t.get("lost_fix")]
        visible = sorted(visible, key=lambda x: x["updated_at"])[-MAX_ACTIVE_TARGETS:]
        msgs = [m for m in recent_messages if now - m["timestamp"] <= FEED_MAX_AGE_SEC]
        return {
            "updated": now_kyiv().strftime("%H:%M:%S"),
            "server_ts": now,
            "targets": visible,
            "bridges": list(active_bridges.values()),
            "messages": list(reversed(msgs))[-MAX_FEED_ITEMS:],
        }


def sync_firebase(payload: dict, force: bool = False) -> None:
    global _last_pushed_hash
    if not FIREBASE_URL:
        return
    sig = hashlib.md5(json.dumps({
        "targets": payload.get("targets"),
        "bridges": payload.get("bridges"),
        "msgs": len(payload.get("messages", [])),
    }, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    if not force and sig == _last_pushed_hash:
        return
    _last_pushed_hash = sig
    try:
        if _fb_db_ref is not None:
            _fb_db_ref.set(payload)
        else:
            _http_session.put(f"{FIREBASE_URL}/radar.json", json=payload, timeout=5)
    except Exception as e:
        safe_print(f"[FIREBASE] Sync помилка: {e}")


def process_text_event(text: str, msg_ts: float | None = None) -> None:
    clean = (text or "").strip()
    if not clean:
        return
    now_ts = float(msg_ts or time.time())
    low = clean.lower()

    with _state_lock:
        recent_messages.append({
            "id": f"m_{int(now_ts * 1000)}",
            "channel": "Очі Всюди",
            "channel_slug": "eyes_everywhere_ua",
            "text": clean[:600],
            "timestamp": int(now_ts),
            "time_str": ts_to_kyiv_str(now_ts, "%H:%M:%S"),
        })
        check_bridge_alerts(low, now_ts)

        if NEWS_STOP_RE.search(low):
            payload = build_payload()
            sync_firebase(payload)
            return

        locs = extract_locations(clean)
        t_key = detect_threat(clean)
        is_dismiss = any(w in low for w in DISMISS_WORDS)
        is_lost_fix = (not is_dismiss) and any(w in low for w in LOST_FIX_WORDS)

        if is_dismiss:
            if locs:
                dst_name = locs[-1][0]
                for tid in [k for k, v in active_targets.items() if v.get("to_key") == dst_name]:
                    del active_targets[tid]
            elif t_key:
                for tid in [k for k, v in active_targets.items() if v.get("type") == t_key]:
                    del active_targets[tid]
            payload = build_payload()
            sync_firebase(payload, force=True)
            return

        if is_lost_fix:
            if active_targets:
                latest_id = max(active_targets.keys(), key=lambda k: active_targets[k]["updated_at"])
                active_targets[latest_id]["lost_fix"] = True
                active_targets[latest_id]["updated_at"] = now_ts
            payload = build_payload()
            sync_firebase(payload, force=True)
            return

        if not locs:
            payload = build_payload()
            sync_firebase(payload)
            return

        if t_key is None and re.search(r"\b(заверта\w*|курс|на\s+.+\s+курс|пройшл\w*|проход\w*)\b", low) and active_targets:
            latest_id = max(active_targets.keys(), key=lambda k: active_targets[k]["updated_at"])
            t = active_targets[latest_id]
            dst_name, dst_coords = locs[-1]
            prev_to = t.get("to_coords") or dst_coords
            t["from_coords"] = list(prev_to)
            t["to_coords"] = list(dst_coords)
            t["to_key"] = dst_name
            t["to_name"] = fmt_loc_name(dst_name)
            t["heading"] = calc_bearing(t["from_coords"], t["to_coords"])
            t["anchor_start"] = haversine_km(t["from_coords"], t["to_coords"]) > 1.0
            t["lost_fix"] = False
            t["updated_at"] = now_ts
            payload = build_payload()
            sync_firebase(payload)
            return

        t_key = t_key or "unknown_uav"
        t_cfg = THREATS_DICT[t_key]
        from_coords = locs[0][1] if len(locs) >= 2 else None
        dst_name, dst_coords = locs[-1]
        tid = f"t_{t_key}_{re.sub(r'[^a-zа-яіїєґ0-9_]+', '_', dst_name)}"
        num = len(active_targets) + 1

        active_targets[tid] = {
            "id": tid,
            "num": num,
            "type": t_key,
            "name": t_cfg["name"],
            "short": t_cfg["short"],
            "speed": t_cfg["speed"] * VISUAL_SPEED_FACTOR,
            "ttl": t_cfg["ttl"],
            "from_coords": from_coords,
            "to_coords": list(dst_coords),
            "to_key": dst_name,
            "to_name": fmt_loc_name(dst_name),
            "heading": calc_bearing(from_coords, dst_coords) if from_coords else 0,
            "anchor_start": bool(from_coords and haversine_km(from_coords, dst_coords) > 1.0),
            "spawn_at": now_ts,
            "updated_at": now_ts,
            "lost_fix": False,
        }
        payload = build_payload()
        sync_firebase(payload)


def fetch_deepstate_tot() -> dict:
    now = time.time()
    if _tot_cache["geojson"] and (now - _tot_cache["ts"]) < 1800:
        return _tot_cache["geojson"]
    try:
        r = _http_session.get("https://deepstatemap.live/api/history/last", headers={"User-Agent": "Mozilla/5.0"}, timeout=4)
        if r.status_code == 200:
            data = r.json()
            raw_map = data.get("map") if isinstance(data, dict) else None
            if raw_map and raw_map.get("features"):
                res = {"type": "FeatureCollection", "features": raw_map["features"]}
                _tot_cache["ts"] = now
                _tot_cache["geojson"] = res
                return res
    except Exception:
        pass
    return {"type": "FeatureCollection", "features": []}


def start_http_server() -> None:
    class RadarHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=BASE_DIR, **kwargs)

        def _cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/api/state":
                body = json.dumps(build_payload(), ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/tot":
                body = json.dumps(fetch_deepstate_tot(), ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

        def do_POST(self) -> None:
            if self.path.split("?", 1)[0] != "/api/ingest":
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length).decode("utf-8", errors="ignore")
            data = json.loads(raw) if raw else {}
            process_text_event(str(data.get("text", "")))
            body = json.dumps({"ok": True, "targets": len(active_targets)}).encode("utf-8")
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            return

    server = ThreadingHTTPServer(("0.0.0.0", WEB_PORT), RadarHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    safe_print(f"[HTTP] Сервер запущено на :{WEB_PORT}")


async def run_telethon() -> None:
    if not API_ID or not API_HASH or not SESSION_STRING:
        safe_print("[TG] Не задані API_ID / API_HASH / SESSION_STRING — працює лише HTTP/Firebase режим")
        while True:
            await asyncio.sleep(3600)
    client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)

    @client.on(events.NewMessage(chats=CHANNELS))
    async def handler(event):
        txt = event.raw_text or ""
        ts = event.date.timestamp() if event.date else time.time()
        process_text_event(txt, ts)

    await client.start()
    safe_print(f"[TG] Слухаємо канали: {CHANNELS}")
    await client.run_until_disconnected()


def main() -> None:
    start_http_server()
    asyncio.run(run_telethon())


if __name__ == "__main__":
    main()
