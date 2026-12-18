import argparse
import json
import os
import re
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.environ.get("OBLAST_DB_FILE", os.path.join(BASE_DIR, "oblast_db.json"))
FLAT_FILE = os.environ.get("LOCATIONS_ZP_FILE", os.path.join(BASE_DIR, "locations_zp.json"))

MANUAL_PRIORITY = {
    "дослідна": (47.765089, 35.207219, "landmark", "Дослідна"),
    "запоріжжя": (47.8388, 35.1396, "city", "Запоріжжя"),
    "центр": (47.8388, 35.1396, "district", "Центр"),
    "космос": (47.7755, 35.1920, "suburb", "Космос"),
    "піски": (47.7580, 35.1880, "suburb", "Піски"),
    "бабурка": (47.8480, 35.0480, "suburb", "Бабурка"),
    "мостозагін": (47.8015, 35.1620, "neighbourhood", "Мостозагін"),
    "канівське": (47.6980, 35.0850, "village", "Канівське"),
    "балабине": (47.7445, 35.2210, "village", "Балабине"),
    "кушугум": (47.6750, 35.2120, "town", "Кушугум"),
    "малокатеринівка": (47.6580, 35.2420, "village", "Малокатеринівка"),
    "приморське": (47.6190, 35.2910, "village", "Приморське"),
    "степногірськ": (47.5892, 35.3611, "town", "Степногірськ"),
    "комішуваха": (47.7194, 35.5247, "town", "Комишуваха"),
    "новотаврійське": (47.7580, 35.5120, "village", "Новотаврійське"),
    "тиражна": (47.8520, 35.0680, "neighbourhood", "Тиражна"),
    "полуторка": (47.7620, 35.2250, "locality", "Полуторка"),
    "веселе (василівський)": (47.4200, 35.2000, "village", "Веселе"),
    "дніпропетровщина": (48.1200, 35.4500, "region", "Дніпропетровщина"),
    "донеччина": (48.0500, 37.5500, "region", "Донеччина"),
    "херсонщина": (47.2500, 34.4500, "region", "Херсонщина"),
}

OVERPASS_QUERY = """
[out:json][timeout:180];
area["name:uk"="Запорізька область"]["admin_level"="4"]->.zp;
area["name:uk"="Запоріжжя"]["admin_level"="6"]->.city;
(
  nwr["place"~"city|town|village|hamlet|suburb|quarter|neighbourhood|isolated_dwelling|locality"](area.zp);
  nwr["place"](area.city);
  nwr["bridge"]["man_made"!~"pipeline"](area.city);
  nwr["tourism"~"attraction|museum|monument|viewpoint|artwork"](area.city);
  nwr["historic"](area.city);
);
out center tags;
"""

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


def norm_name(s: str) -> str:
    s = (
        str(s or "")
        .lower()
        .replace("ё", "е")
        .replace("ї", "і")
        .replace("ь", "")
        .replace("’", "'")
        .replace("'", "")
    )
    return re.sub(r"\s+", " ", s).strip()


def in_bounds(lat: float, lon: float) -> bool:
    return 45.2 <= lat <= 49.8 and 31.2 <= lon <= 39.8


def build_database(force: bool = False) -> None:
    env_force = os.environ.get("FORCE_REBUILD", "").strip() in ("1", "true", "yes")
    if (
        not (force or env_force)
        and os.path.exists(FLAT_FILE)
        and os.path.getsize(FLAT_FILE) > 1000
        and os.path.exists(DB_FILE)
        and os.path.getsize(DB_FILE) > 15000
    ):
        print(f"[✓] База {FLAT_FILE} и {DB_FILE} уже существует (используй --force для обновления).")
        return

    data = urllib.parse.urlencode({"data": OVERPASS_QUERY}).encode("utf-8")
    raw = None

    for url in ENDPOINTS:
        try:
            req = urllib.request.Request(
                url,
                data=data,
                headers={"User-Agent": "PulseSkyZPRadar/7.0"},
            )
            with urllib.request.urlopen(req, timeout=185) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            if raw.get("elements"):
                print(f"[✓] Получено элементов с {url}: {len(raw['elements'])}")
                break
        except Exception as e:
            print(f"[!] Ошибка зеркала {url}: {e}")

    places: dict[str, list[dict]] = {}
    seen_coords: dict[str, set[tuple[float, float]]] = {}

    def add_entry(key: str, lat: float, lon: float, ptype: str, uk_name: str) -> None:
        if not key or not in_bounds(lat, lon):
            return
        lat_r, lon_r = round(float(lat), 6), round(float(lon), 6)
        bucket = seen_coords.setdefault(key, set())
        sig = (round(lat_r, 3), round(lon_r, 3))
        if sig in bucket:
            return
        bucket.add(sig)
        places.setdefault(key, []).append({
            "lat": lat_r,
            "lon": lon_r,
            "type": ptype,
            "uk_name": uk_name,
        })

    for key, (lat, lon, ptype, uk) in MANUAL_PRIORITY.items():
        add_entry(norm_name(key), lat, lon, ptype, uk)

    if raw:
        for el in raw.get("elements", []):
            tags = el.get("tags") or {}
            center = el.get("center") or el
            if "lat" not in center or "lon" not in center:
                continue
            lat, lon = float(center["lat"]), float(center["lon"])
            ptype = tags.get("place") or ("bridge" if "bridge" in tags else "landmark")
            display_uk = (tags.get("name:uk") or tags.get("name") or tags.get("name:ru") or "").split(";")[0].strip()

            names = set()
            for tag_key in ("name:uk", "name", "name:ru", "alt_name", "old_name"):
                val = tags.get(tag_key)
                if not val:
                    continue
                for part in str(val).split(";"):
                    clean = norm_name(part)
                    if len(clean) >= 2:
                        names.add(clean)

            for clean in names:
                add_entry(clean, lat, lon, ptype, display_uk or clean.title())

    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(places, f, ensure_ascii=False, indent=2)

    flat_lookup = {
        key: [entries[0]["lat"], entries[0]["lon"]]
        for key, entries in places.items()
        if entries
    }
    with open(FLAT_FILE, "w", encoding="utf-8") as f:
        json.dump(flat_lookup, f, ensure_ascii=False, indent=2)

    print(f"[✓] Сохранено ключей: {len(places)} -> {DB_FILE} и {FLAT_FILE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Перезаписать существующую базу")
    args = parser.parse_args()
    build_database(force=args.force)
