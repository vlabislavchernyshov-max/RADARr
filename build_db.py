import json
import urllib.request
import urllib.parse
import os

DB_FILE = 'oblast_db.json'

# Выкачиваем ВСЕ реальные города, пгт, сёла и хутора Запорожской области и приграничья (Днепропетровская, Донецкая, Херсонская)
OVERPASS_QUERY = """
[out:json][timeout:60];
(
  node["place"~"city|town|village|hamlet"](46.3,33.8,48.8,37.8);
);
out body;
"""

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter"
]

def build_database():
    if os.path.exists(DB_FILE) and os.path.getsize(DB_FILE) > 15000:
        print(f"[✓] База {DB_FILE} вже завантажена.")
        return

    print("[*] Завантажуємо повну базу всіх сіл і міст області та прикордоння...")
    data = urllib.parse.urlencode({'data': OVERPASS_QUERY}).encode('utf-8')

    for url in ENDPOINTS:
        try:
            req = urllib.request.Request(url, data=data, headers={'User-Agent': 'PulseSkyZPRadar/4.0'})
            with urllib.request.urlopen(req, timeout=65) as resp:
                raw = json.loads(resp.read().decode('utf-8'))

            places = {}
            for el in raw.get('elements', []):
                tags = el.get('tags', {})
                lat = round(el['lat'], 5)
                lon = round(el['lon'], 5)
                place_type = tags.get('place', 'village')

                # Определяем красивое украинское название для отображения на карте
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

            if len(places) > 500:
                with open(DB_FILE, 'w', encoding='utf-8') as f:
                    json.dump(places, f, ensure_ascii=False)
                print(f"[✓] Готово! У базу збережено {len(places)} назв населених пунктів.")
                return
        except Exception as e:
            print(f"[!] Помилка дзеркала {url}: {e}")

    print("[!] Не вдалося завантажити базу Overpass.")

if __name__ == '__main__':
    build_database()
