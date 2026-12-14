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

# Берем секреты из закрытых переменных окружения Render
API_ID = int(os.environ.get('API_ID', 36990318))
API_HASH = os.environ.get('API_HASH', '')
SESSION_STRING = os.environ.get('SESSION_STRING', '')
FIREBASE_CRED_JSON = os.environ.get('FIREBASE_CRED_JSON', '')
FIREBASE_URL = 'https://pulse-of-the-sky-zaporizhzhia-default-rtdb.europe-west1.firebasedatabase.app/'

# Каналы-доноры по Запорожью
CHANNELS = [
    'eyes_everywhere_ua',
    'gnilayachereha'
]

# Фильтр безопасности (блокируем инфу о работе ПВО и последствиях прилетов)
STOP_WORDS = ['пво', 'ппо', 'сбили', 'збили', 'прилет', 'приліт', 'попадание', 'влучання', 'дым', 'дим']

THREAT_CATALOG = [
    {'type': 'shahed', 'name': 'Шахед', 'speed': 170, 'ttl': 900, 'color': '#d4af37',
     'keys': ['шахед', 'shahed', 'герань', 'мопед']},
    {'type': 'banderol', 'name': 'Бандероль', 'speed': 450, 'ttl': 420, 'color': '#cfd8dc',
     'keys': ['бандероль']},
    {'type': 'molniya', 'name': 'БпЛА Молния', 'speed': 85, 'ttl': 480, 'color': '#ff9500',
     'keys': ['молния', 'молнія', 'блискавка']},
    {'type': 'lancet', 'name': 'Ланцет', 'speed': 110, 'ttl': 420, 'color': '#eceff1',
     'keys': ['ланцет', 'lancet']},
    {'type': 'fpv', 'name': 'FPV-дрон', 'speed': 90, 'ttl': 360, 'color': '#ff9500',
     'keys': ['fpv', 'фпв', 'камикадзе', 'камікадзе']},
    {'type': 'jet_uav', 'name': 'Реактивный БпЛА', 'speed': 480, 'ttl': 420, 'color': '#ff2a55',
     'keys': ['реактивный бпла', 'реактивний бпла', 'реактивный дрон', 'реактивний дрон']},
    {'type': 'recon', 'name': 'Разведывательный БпЛА', 'speed': 110, 'ttl': 1500, 'color': '#00d2ff',
     'keys': ['развед', 'розвід', 'орлан', 'supercam', 'zala', 'зала', 'суперкам']},
    {'type': 'unknown_uav', 'name': 'Неизвестный БпЛА', 'speed': 140, 'ttl': 720, 'color': '#8b9bb4',
     'keys': ['бпла', 'бплa', 'дрон', 'беспилотник', 'безпілотник', 'неустановленный', 'невстановлений']},

    {'type': 'su34', 'name': 'Су-34', 'speed': 950, 'ttl': 300, 'color': '#607d8b', 'keys': ['су-34', 'су34']},
    {'type': 'su35', 'name': 'Су-35', 'speed': 1000, 'ttl': 300, 'color': '#78909c', 'keys': ['су-35', 'су35']},
    {'type': 'su30', 'name': 'Су-30', 'speed': 950, 'ttl': 300, 'color': '#546e7a', 'keys': ['су-30', 'су30']},
    {'type': 'su57', 'name': 'Су-57', 'speed': 1100, 'ttl': 300, 'color': '#90a4ae', 'keys': ['су-57', 'су57']},
    {'type': 'aviation', 'name': 'Авиация', 'speed': 900, 'ttl': 300, 'color': '#ff3b3b',
     'keys': ['авиация', 'авіація', 'борт', 'тактическая', 'тактична']},

    {'type': 'kab', 'name': 'КАБ', 'speed': 550, 'ttl': 240, 'color': '#827717',
     'keys': ['каб', 'умпк', 'авиабомб', 'авіабомб']},
    {'type': 'ballistic', 'name': 'Баллистика', 'speed': 2500, 'ttl': 180, 'color': '#d500f9',
     'keys': ['баллистик', 'балістик', 'искандер', 'іскандер', 'кн-23', 'kn-23', 'с-300', 'с-400']},
    {'type': 'missile', 'name': 'Ракета', 'speed': 850, 'ttl': 300, 'color': '#ff1744',
     'keys': ['ракет', 'х-59', 'х-69', 'х-101', 'калибр', 'калібр', 'циркон', 'оникс']},
    {'type': 'mlrs', 'name': 'РСЗО', 'speed': 1500, 'ttl': 180, 'color': '#ff6d00',
     'keys': ['рсзо', 'рсзв', 'град', 'ураган', 'смерч', 'торнадо']},
    {'type': 'artillery', 'name': 'Артиллерия', 'speed': 1200, 'ttl': 180, 'color': '#ffab00',
     'keys': ['артиллерия', 'артилерія', 'артобстрел', 'артобстріл', 'ствольная', 'ствольна']}
]

# Инициализация Firebase из переменной окружения FIREBASE_CRED_JSON
cred_dict = json.loads(FIREBASE_CRED_JSON)
cred = credentials.Certificate(cred_dict)
firebase_admin.initialize_app(cred, {'databaseURL': FIREBASE_URL})

with open('locations.json', 'r', encoding='utf-8') as f:
    LOCATIONS = json.load(f)

client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)


def detect_threat_type(text: str):
    t = text.lower()
    for item in THREAT_CATALOG:
        if any(k in t for k in item['keys']):
            return item
    return None


def extract_route(text: str):
    t = text.lower()
    found = []
    for name, coords in LOCATIONS.items():
        prefix = name[:5] if len(name) >= 5 else name
        match = re.search(r'\b' + re.escape(prefix), t)
        if match:
            found.append((match.start(), name, coords))
    found.sort(key=lambda x: x[0])

    unique = []
    seen = set()
    for _, name, coords in found:
        key = (round(coords[0], 3), round(coords[1], 3))
        if key not in seen:
            unique.append({'name': name.capitalize(), 'lat': coords[0], 'lon': coords[1]})
            seen.add(key)
    return unique


def calc_bearing(p1, p2):
    if not p1 or not p2:
        return 0
    d_lon = math.radians(p2['lon'] - p1['lon'])
    lat1 = math.radians(p1['lat'])
    lat2 = math.radians(p2['lat'])
    y = math.sin(d_lon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(d_lon)
    return round((math.degrees(math.atan2(y, x)) + 360) % 360, 1)


def predict_next_point(p1, p2):
    if not p1 or not p2:
        return None
    d_lat = p2['lat'] - p1['lat']
    d_lon = p2['lon'] - p1['lon']
    if math.hypot(d_lat, d_lon) == 0:
        return None
    factor = 0.65
    return {
        'lat': round(p2['lat'] + d_lat * factor, 5),
        'lon': round(p2['lon'] + d_lon * factor, 5)
    }


@client.on(events.NewMessage(chats=CHANNELS))
async def handler(event):
    text = event.raw_text
    if not text or any(bad in text.lower() for bad in STOP_WORDS):
        return

    threat = detect_threat_type(text)
    if not threat:
        return

    route = extract_route(text)
    if not route:
        return

    current_pos = route[-1]
    prev_pos = route[-2] if len(route) >= 2 else None
    predicted = predict_next_point(prev_pos, current_pos)
    bearing = calc_bearing(prev_pos, current_pos)

    now = int(time.time())
    target_id = f"{threat['type']}_{int(current_pos['lat']*100)}_{int(current_pos['lon']*100)}"

    payload = {
        'id': target_id,
        'type': threat['type'],
        'name': threat['name'],
        'color': threat['color'],
        'bearing': bearing,
        'location': current_pos['name'],
        'lat': current_pos['lat'],
        'lon': current_pos['lon'],
        'prev': prev_pos,
        'predicted': predicted,
        'timestamp': now,
        'expires_at': now + threat['ttl'],
        'raw': text[:150]
    }

    db.reference(f'targets/{target_id}').set(payload)
    db.reference('feed').push({
        'time': time.strftime('%H:%M'),
        'title': f"{threat['name']} → {current_pos['name']}",
        'text': text[:160],
        'color': threat['color'],
        'ts': now
    })
    print(f"[+] {threat['name']} | {current_pos['name']} | Курс: {bearing}°")


async def cleanup_loop():
    while True:
        try:
            now = int(time.time())
            targets = db.reference('targets').get() or {}
            for tid, data in targets.items():
                if data.get('expires_at', 0) < now:
                    db.reference(f'targets/{tid}').delete()
        except Exception as e:
            print(f"[!] Ошибка очистки: {e}")
        await asyncio.sleep(15)


# Мини-вебсервер для Render, чтобы сервис не падал по таймауту порта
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
    print("Облачный радар Запорожья 24/7 запущен!")
    await asyncio.gather(client.run_until_disconnected(), cleanup_loop())


if __name__ == '__main__':
    asyncio.run(main())
