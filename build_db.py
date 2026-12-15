import json
import urllib.request
import urllib.parse
import os

DB_FILE = 'oblast_db.json'

# Overpass API запрос: выкачивает ВСЕ реальные города, пгт, сёла и хутора в границах Запорожской области и соседних районов
OVERPASS_QUERY = """
[out:json][timeout:60];
(
  node["place"~"city|town|village|hamlet"](46.4,34.0,48.5,37.5);
);
out body;
"""

def build_database():
    if os.path.exists(DB_FILE) and os.path.getsize(DB_FILE) > 10000:
        print(f"[✓] База {DB_FILE} уже загружена.")
        return

    print("[*] Скачиваем полную базу всех сёл и городов Запорожской области...")
    url = "https://overpass-api.de/api/interpreter"
    data = urllib.parse.urlencode({'data': OVERPASS_QUERY}).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'User-Agent': 'PulseSkyZPRadar/3.0'})

    try:
        with urllib.request.urlopen(req, timeout=65) as resp:
            raw = json.loads(resp.read().decode('utf-8'))

        places = {}
        for el in raw.get('elements', []):
            tags = el.get('tags', {})
            lat = round(el['lat'], 5)
            lon = round(el['lon'], 5)
            place_type = tags.get('place', 'village')

            # Собираем все варианты названия (укр, рус, основное)
            names = set()
            for key in ('name', 'name:uk', 'name:ru', 'alt_name', 'old_name'):
                val = tags.get(key)
                if val:
                    for part in val.split(';'):
                        clean = part.strip().lower()
                        if len(clean) >= 3:
                            names.add(clean)

            for name in names:
                # Сохраняем списком, если в области есть 2 села с одинаковым названием (например, 2 Новониколаевки)
                places.setdefault(name, []).append({
                    'lat': lat,
                    'lon': lon,
                    'type': place_type
                })

        with open(DB_FILE, 'w', encoding='utf-8') as f:
            json.dump(places, f, ensure_ascii=False)

        print(f"[✓] Готово! В базу сохранено {len(places)} уникальных названий сёл и городов области.")
    except Exception as e:
        print(f"[!] Ошибка загрузки базы Overpass: {e}")

if __name__ == '__main__':
    build_database()