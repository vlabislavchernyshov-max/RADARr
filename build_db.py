import json
import urllib.request
import urllib.parse
import os

DB_FILE = 'oblast_db.json'

# Качаем ТОЛЬКО Запорожскую область (границы области + все сёла, хутора и посёлки внутри неё)
OVERPASS_QUERY = """
[out:json][timeout:60];
area["name:uk"="Запорізька область"]["admin_level"="4"]->.zp;
(
  nwr["place"~"city|town|village|hamlet|suburb|quarter|neighbourhood"](area.zp);
);
out center;
"""

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
]

def build_database():
    if os.path.exists(DB_FILE) and os.path.getsize(DB_FILE) > 15000:
        print(f"[✓] База Запорізької області ({DB_FILE}) вже завантажена.")
        return

    print("[*] Завантажуємо 100% сіл, селищ та мікрорайонів Запорізької області...")
    data = urllib.parse.urlencode({'data': OVERPASS_QUERY}).encode('utf-8')

    for url in ENDPOINTS:
        try:
            req = urllib.request.Request(url, data=data, headers={'User-Agent': 'PulseSkyZPRadar/6.0'})
            with urllib.request.urlopen(req, timeout=65) as resp:
                raw = json.loads(resp.read().decode('utf-8'))

            places = {}
            for el in raw.get('elements', []):
                tags = el.get('tags', {})
                center = el.get('center') or el
                if 'lat' not in center or 'lon' not in center:
                    continue

                lat = round(center['lat'], 5)
                lon = round(center['lon'], 5)
                place_type = tags.get('place', 'village')

                display_uk = tags.get('name:uk') or tags.get('name') or tags.get('name:ru') or ''
                display_uk = display_uk.split(';')[0].strip()

                names = set()
                for key in ('name:uk', 'name', 'name:ru', 'alt_name', 'old_name'):
                    val = tags.get(key)
                    if val:
                        for part in val.split(';'):
                            clean = part.strip().lower()
                            if len(clean) >= 3:
                                names.add(clean)

                for name in names:
                    places.setdefault(name, []).append({
                        'lat': lat,
                        'lon': lon,
                        'type': place_type,
                        'uk_name': display_uk or name.title()
                    })

            if len(places) > 400:
                with open(DB_FILE, 'w', encoding='utf-8') as f:
                    json.dump(places, f, ensure_ascii=False)
                print(f"[✓] Готово! У базу Запорізької області збережено {len(places)} назв.")
                return
        except Exception as e:
            print(f"[!] Помилка дзеркала {url}: {e}")

    print("[!] Не вдалося завантажити базу Overpass.")

if __name__ == '__main__':
    build_database()
