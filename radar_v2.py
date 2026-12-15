import asyncio
import json
import math
import os
import re
import time
from aiohttp import web
from telethon import TelegramClient, events
from telethon.sessions import StringSession
import firebase_admin
from firebase_admin import credentials, db
from build_db import build_database

build_database()

API_ID = int(os.environ.get('API_ID', 36990318))
API_HASH = os.environ.get('API_HASH', '')
SESSION_STRING = os.environ.get('SESSION_STRING', '')
FIREBASE_CRED_JSON = os.environ.get('FIREBASE_CRED_JSON', '')
FIREBASE_URL = 'https://pulse-of-the-sky-zaporizhzhia-default-rtdb.europe-west1.firebasedatabase.app/'

CHANNELS = [
    'eyes_everywhere_ua',
    'gnilayachereha'
]

STOP_WORDS = ['пво', 'ппо', 'сбили', 'збили', 'прилет', 'приліт', 'попадание', 'влучання', 'дым', 'дим', 'отбой', 'відбій', 'чисто', 'разведка чистая', 'розвідка чиста']

THREAT_CATALOG = [
    {'type': 'shahed', 'name': 'Шахед', 'speed': 170, 'ttl': 900, 'color': '#f59e0b',
     'keys': ['шахед', 'shahed', 'герань', 'мопед']},
    {'type': 'banderol', 'name': 'Бандероль', 'speed': 450, 'ttl': 420, 'color': '#fb923c',
     'keys': ['бандероль']},
    {'type': 'molniya', 'name': 'БпЛА Молнія', 'speed': 85, 'ttl': 480, 'color': '#a3e635',
     'keys': ['молния', 'молнія', 'блискавка']},
    {'type': 'lancet', 'name': 'Ланцет', 'speed': 110, 'ttl': 420, 'color': '#eab308',
     'keys': ['ланцет', 'lancet']},
    {'type': 'fpv', 'name': 'FPV-дрон', 'speed': 90, 'ttl': 360, 'color': '#94a3b8',
     'keys': ['fpv', 'фпв', 'камикадзе', 'камікадзе']},
    {'type': 'jet_uav', 'name': 'Реактивний БпЛА', 'speed': 480, 'ttl': 420, 'color': '#ff1c38',
     'keys': ['реактив', 'реактивний', 'реактивный']},
    {'type': 'recon', 'name': 'Розвідувальний БпЛА', 'speed': 110, 'ttl': 1500, 'color': '#38bdf8',
     'keys': ['развед', 'розвід', 'орлан', 'supercam', 'zala', 'зала', 'суперкам']},
    {'type': 'unknown_uav', 'name': 'Невідомий БпЛА', 'speed': 140, 'ttl': 720, 'color': '#9ca3af',
     'keys': ['бпла', 'бплa', 'дрон', 'беспилотник', 'безпілотник', 'неустановленный', 'невстановлений']},
    {'type': 'su34', 'name': 'Су-34', 'speed': 950, 'ttl': 300, 'color': '#94a3b8', 'keys': ['су-34', 'су34']},
    {'type': 'su35', 'name': 'Су-35', 'speed': 1000, 'ttl': 300, 'color': '#94a3b8', 'keys': ['су-35', 'су35']},
    {'type': 'su30', 'name': 'Су-30', 'speed': 950, 'ttl': 300, 'color': '#94a3b8', 'keys': ['су-30', 'су30']},
    {'type': 'su57', 'name': 'Су-57', 'speed': 1100, 'ttl': 300, 'color': '#cbd5e1', 'keys': ['су-57', 'су57']},
    {'type': 'aviation', 'name': 'Авіація', 'speed': 900, 'ttl': 300, 'color': '#ff1c38',
     'keys': ['авиация', 'авіація', 'борт', 'тактическая', 'тактична']},
    {'type': 'kab', 'name': 'КАБ', 'speed': 550, 'ttl': 240, 'color': '#f43f5e',
     'keys': ['каб', 'умпк', 'авиабомб', 'авіабомб']},
    {'type': 'ballistic', 'name': 'Балістика', 'speed': 2500, 'ttl': 180, 'color': '#f59e0b',
     'keys': ['баллистик', 'балістик', 'искандер', 'іскандер', 'кн-23', 'kn-23', 'с-300', 'с-400']},
    {'type': 'missile', 'name': 'Ракета', 'speed': 850, 'ttl': 300, 'color': '#ff1c38',
     'keys': ['ракет', 'х-59', 'х-69', 'х-101', 'калибр', 'калібр', 'циркон', 'оникс', 'онікс']},
    {'type': 'mlrs', 'name': 'РСЗВ', 'speed': 1500, 'ttl': 180, 'color': '#f97316',
     'keys': ['рсзо', 'рсзв', 'град', 'ураган', 'смерч', 'торнадо']},
    {'type': 'artillery', 'name': 'Артилерія', 'speed': 1200, 'ttl': 180, 'color': '#ef4444',
     'keys': ['артиллерия', 'артилерія', 'артобстрел', 'артобстріл', 'ствольная', 'ствольна']}
]

COMPASS_VECTORS = [
    (['северо-запад', 'північний захід', 'сз'], (0.12, -0.15)),
    (['северо-восток', 'північний схід', 'св'], (0.12, 0.15)),
    (['юго-запад', 'південний захід', 'юз'], (-0.12, -0.15)),
    (['юго-восток', 'південний схід', 'юв'], (-0.12, 0.15)),
    (['север', 'північ', 'північного'], (0.14, 0.0)),
    (['юг', 'південь', 'південного'], (-0.14, 0.0)),
    (['запад', 'захід', 'західного'], (0.0, -0.18)),
    (['восток', 'схід', 'східного'], (0.0, 0.18))
]

cred_dict = json.loads(FIREBASE_CRED_JSON)
cred = credentials.Certificate(cred_dict)
firebase_admin.initialize_app(cred, {'databaseURL': FIREBASE_URL})

with open('locations.json', 'r', encoding='utf-8') as f:
    SLANG_LOCATIONS = json.load(f)

OBLAST_DB = {}
if os.path.exists('oblast_db.json'):
    with open('oblast_db.json', 'r', encoding='utf-8') as f:
        OBLAST_DB = json.load(f)

STEM_INDEX = {}

def make_stem(word: str) -> str:
    w = word.lower().strip()
    if len(w) >= 8:
        return w[:-2]
    if len(w) >= 5:
        return w[:-1]
    return w

for place_name, entries in OBLAST_DB.items():
    if len(place_name) < 4:
        continue
    stem = make_stem(place_name)
    STEM_INDEX.setdefault(stem, []).append((place_name, entries))

client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)


def detect_threat_type(text: str):
    t = text.lower()
    for item in THREAT_CATALOG:
        if any(k in t for k in item['keys']):
            return item
    return None


def pick_best_coords(entries, prev_point=None):
    if len(entries) == 1:
        e = entries[0]
        return e['lat'], e['lon'], e.get('uk_name', '')

    ref_lat = prev_point['lat'] if prev_point else 47.75
    ref_lon = prev_point['lon'] if prev_point else 35.65
    best = min(entries, key=lambda e: math.hypot(e['lat'] - ref_lat, e['lon'] - ref_lon))
    return best['lat'], best['lon'], best.get('uk_name', '')


def extract_route(text: str):
    t_lower = text.lower()
    found = []

    # 1. Ищем сленг и базовые ориентиры из locations.json
    sorted_slang = sorted(SLANG_LOCATIONS.items(), key=lambda x: len(x[0]), reverse=True)
    for name, info in sorted_slang:
        stem = make_stem(name)
        match = re.search(r'(?:^|[^а-яіїєґa-z0-9])' + re.escape(stem), t_lower)
        if match:
            if isinstance(info, dict):
                lat, lon, uk_name = info['lat'], info['lon'], info.get('uk', name.capitalize())
            else:
                lat, lon, uk_name = info[0], info[1], name.capitalize()
            found.append((match.start(), uk_name, [{'lat': lat, 'lon': lon, 'uk_name': uk_name}]))

    # 2. Ищем по базе всех сёл области (покрывает падежи: Софіївки -> софіївк, Новоіванівки -> новоіванівк)
    words = list(re.finditer(r'[а-яіїєґ\'-]{4,}', t_lower))
    for i, m in enumerate(words):
        if i + 1 < len(words):
            pair = f"{m.group(0)} {words[i+1].group(0)}"
            pair_stem = make_stem(pair)
            if pair_stem in STEM_INDEX:
                orig_name, entries = STEM_INDEX[pair_stem][0]
                uk_label = entries[0].get('uk_name', orig_name.title())
                if not any(abs(m.start() - pos) < 4 for pos, _, _ in found):
                    found.append((m.start(), uk_label, entries))
                    continue

        w = m.group(0)
        w_stem = make_stem(w)
        if w_stem in STEM_INDEX:
            best_match = min(STEM_INDEX[w_stem], key=lambda item: abs(len(item[0]) - len(w)))
            if abs(len(best_match[0]) - len(w)) <= 3:
                uk_label = best_match[1][0].get('uk_name', best_match[0].title())
                if not any(abs(m.start() - pos) < 4 for pos, _, _ in found):
                    found.append((m.start(), uk_label, best_match[1]))

    found.sort(key=lambda x: x[0])

    route = []
    seen_coords = set()
    for _, name, entries in found:
        prev_pt = route[-1] if route else None
        lat, lon, resolved_uk = pick_best_coords(entries, prev_pt)
        key = (round(lat, 2), round(lon, 2))
        if key not in seen_coords:
            route.append({'name': resolved_uk or name, 'lat': lat, 'lon': lon})
            seen_coords.add(key)

    return route


def calc_bearing(p1, p2):
    if not p1 or not p2:
        return 0
    d_lon = math.radians(p2['lon'] - p1['lon'])
    lat1 = math.radians(p1['lat'])
    lat2 = math.radians(p2['lat'])
    y = math.sin(d_lon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(d_lon)
    return round((math.degrees(math.atan2(y, x)) + 360) % 360, 1)


def predict_next_point(p1, p2, text: str):
    if p1 and p2:
        d_lat = p2['lat'] - p1['lat']
        d_lon = p2['lon'] - p1['lon']
        if math.hypot(d_lat, d_lon) > 0:
            return {
                'lat': round(p2['lat'] + d_lat * 0.55, 5),
                'lon': round(p2['lon'] + d_lon * 0.55, 5)
            }

    t = text.lower()
    for keys, (d_lat, d_lon) in COMPASS_VECTORS:
        if any(k in t for k in keys):
            return {
                'lat': round(p2['lat'] + d_lat, 5),
                'lon': round(p2['lon'] + d_lon, 5)
            }

    if any(w in t for w in ['город', 'місто', 'запорож', 'запоріж']):
        zp_lat, zp_lon = 47.838, 35.139
        d_lat = zp_lat - p2['lat']
        d_lon = zp_lon - p2['lon']
        dist = math.hypot(d_lat, d_lon)
        if dist > 0.04:
            step = min(0.15, dist * 0.5) / dist
            return {
                'lat': round(p2['lat'] + d_lat * step, 5),
                'lon': round(p2['lon'] + d_lon * step, 5)
            }
    return None


@client.on(events.NewMessage(chats=CHANNELS))
async def handler(event):
    text = event.raw_text
    if not text:
        return

    print(f"[MSG] {text[:120].replace(chr(10), ' ')}")

    if any(bad in text.lower() for bad in STOP_WORDS):
        return

    threat = detect_threat_type(text)
    if not threat:
        print("   -> Тип цілі не розпізнано")
        return

    route = extract_route(text)
    if not route:
        print(f"   -> Ціль '{threat['name']}', але населений пункт не знайдено")
        return

    t_low = text.lower()

    if len(route) >= 2:
        last_name = route[-1]['name'].lower()
        is_threat_warning = any(w in t_low for w in ['угроза', 'загроза', 'в сторону', 'в бік', 'курс на', 'курсом на'])
        if is_threat_warning and ('запорож' in last_name or 'запоріж' in last_name):
            prev_pos = route[-3] if len(route) >= 3 else None
            current_pos = route[-2]
            predicted = {'lat': route[-1]['lat'], 'lon': route[-1]['lon']}
            loc_label = f"{current_pos['name']} → Запоріжжя"
        else:
            prev_pos = route[-2]
            current_pos = route[-1]
            predicted = predict_next_point(prev_pos, current_pos, text)
            loc_label = f"{prev_pos['name']} → {current_pos['name']}"
    else:
        prev_pos = None
        current_pos = route[0]
        predicted = predict_next_point(None, current_pos, text)
        loc_label = current_pos['name']

    bearing = calc_bearing(prev_pos, current_pos) if prev_pos else (calc_bearing(current_pos, predicted) if predicted else 0)

    now = int(time.time())
    target_id = f"{threat['type']}_{int(current_pos['lat']*12)}_{int(current_pos['lon']*12)}"

    payload = {
        'id': target_id,
        'type': threat['type'],
        'name': threat['name'],
        'color': threat['color'],
        'bearing': bearing,
        'location': loc_label,
        'lat': current_pos['lat'],
        'lon': current_pos['lon'],
        'prev': {'lat': prev_pos['lat'], 'lon': prev_pos['lon']} if prev_pos else None,
        'predicted': predicted,
        'timestamp': now,
        'expires_at': now + threat['ttl'],
        'raw': text[:160]
    }

    db.reference(f'targets/{target_id}').set(payload)
    db.reference('feed').push({
        'time': time.strftime('%H:%M'),
        'title': f"{threat['name']} • {loc_label}",
        'text': text[:160],
        'color': threat['color'],
        'ts': now
    })
    print(f"[+] ДОДАНО: {threat['name']} | {loc_label} ({current_pos['lat']}, {current_pos['lon']}) | Курс: {bearing}°")


async def cleanup_loop():
    while True:
        try:
            now = int(time.time())
            targets = db.reference('targets').get() or {}
            for tid, data in targets.items():
                if data.get('expires_at', 0) < now:
                    db.reference(f'targets/{tid}').delete()
        except Exception as e:
            print(f"[!] Помилка очищення: {e}")
        await asyncio.sleep(15)


async def health_check(request):
    return web.Response(text="Pulse of the Sky Radar is ONLINE 24/7")


async def start_web_server():
    app = web.Application()
    app.router.add_get('/', health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get('PORT', 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()


async def main():
    await start_web_server()
    await client.start()
    print(f"Хмарний радар Запоріжжя 24/7 запущено! У базі {len(OBLAST_DB)} сіл і міст.")
    await asyncio.gather(client.run_until_disconnected(), cleanup_loop())


if __name__ == '__main__':
    asyncio.run(main())
