import asyncio
import hashlib
import json
import math
import os
import re
import threading
import time
from collections import deque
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
    if low in ("вх", "нх", "дд", "зп", "гес", "заз", "пк", "дсс", "зтз"):
        return low.upper()
    if low.startswith("с."):
        return "с. " + low[2:].strip().capitalize()
    return n.capitalize()


# ================= НАСТРОЙКИ ИЗ ENV =================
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
WEB_PORT = int(os.environ.get("PORT", "10000"))

ZP_CENTER = [47.8388, 35.1396]
ZP_LAT_RANGE = (46.50, 48.25)
ZP_LON_RANGE = (34.30, 36.95)

MAX_ACTIVE_TARGETS = 60
MAX_JET_UAV_TARGETS = 8
MAX_FEED_ITEMS = 60
FEED_MAX_AGE_SEC = 3600
CLEANUP_INTERVAL_SEC = 1
SYNC_HEARTBEAT_SEC = 1
VISUAL_SPEED_FACTOR = 1.0
TOT_CACHE_TTL_SEC = 1800

AIRCRAFT_KEYS = {"su34", "su35", "su30", "su57", "aviation"}
MELITOPOL_BASE_COORDS = [46.8489, 35.3653]
PRIMORSK_TOT_COORDS = [46.7347, 36.3442]
DNIPRO_BORDER_COORDS = [48.1450, 35.3400]

ALLOWED_TOT_KEYS = {
    "мелітополь", "приморськ", "приазов'я", "приазовье", "бердянськ", "маріуполь",
    "чернігівка", "пологи", "полог", "пологах", "молочанськ", "токмак", "пришиб",
    "михайлівка (пришиб)", "михайлівка", "бурчак", "василівка", "малі щербаки",
    "гуляйпільське", "гуляйполе", "дніпрорудне", "плавні", "кам'янське", "верхня криниця",
    "мирне", "мирное", "луганщина", "луганщині", "луганська область",
    "донеччина", "донеччини", "донеччині", "донеччиною", "донецька область",
}

AMBIGUOUS_EXACT_PREFIXES = ("зелен", "нов", "михайл", "примор", "кар'єр", "карьер", "карєр")


def is_south_of_front(lat: float, lon: float) -> bool:
    if lon < 35.0:
        return lat < 47.46
    if lon < 35.4:
        return lat < 47.48
    if lon < 35.8:
        return lat < 47.52
    if lon < 36.2:
        return lat < 47.62
    return lat < 47.68


# ================= БАЗА ЛОКАЦІЙ =================
SEED_LOCATIONS = {
    # Области / границы / новые точки
    "дніпропетровщина": DNIPRO_BORDER_COORDS,
    "дніпропетровщини": DNIPRO_BORDER_COORDS,
    "дніпропетровська область": DNIPRO_BORDER_COORDS,
    "дніпропетровськ": DNIPRO_BORDER_COORDS,
    "луганщина": [48.1000, 36.8500],
    "луганщині": [48.1000, 36.8500],
    "луганська область": [48.1000, 36.8500],
    "донеччина": [47.9000, 36.8500],
    "донеччини": [47.9000, 36.8500],
    "донеччині": [47.9000, 36.8500],
    "донеччиною": [47.9000, 36.8500],
    "донецька область": [47.9000, 36.8500],
    "лісогірка": [47.6658, 35.1072],
    "лисогірка": [47.6658, 35.1072],
    "лісогирівка": [47.6658, 35.1072],
    "лысогорка": [47.6658, 35.1072],
    "лесогорка": [47.6658, 35.1072],
    "русло": [47.6200, 35.1400],
    "русла": [47.6200, 35.1400],
    "покровське": [47.9817, 36.2358],
    "покровское": [47.9817, 36.2358],
    "таврійське": [47.6690, 35.6980],
    "таварійське": [47.6690, 35.6980],
    "таврийское": [47.6690, 35.6980],
    "новослобідка": [47.7689, 35.1117],
    "новослободка": [47.7689, 35.1117],
    "бекарівка": [47.9214, 35.3311],
    "бекаровка": [47.9214, 35.3311],
    "відвали": [47.8840, 35.1880],
    "отвалы": [47.8840, 35.1880],
    "підпорожнянка": [47.8980, 35.2420],
    "подпорожнянка": [47.8980, 35.2420],

    # ================= РАЙОНЫ ЗАПОРОЖЬЯ (УКР / РУС / СОКР.) =================
    "запоріжжя": [47.8388, 35.1396], "запорожье": [47.8388, 35.1396], "зп": [47.8388, 35.1396],

    # Вознесеновский (Центр)
    "вознесенівський": [47.8388, 35.1396], "вознесеновский": [47.8388, 35.1396],
    "вознесенский": [47.8388, 35.1396], "вознесенський": [47.8388, 35.1396],
    "вознес": [47.8388, 35.1396], "орджонікідзевський": [47.8388, 35.1396],
    "орджоникидзевский": [47.8388, 35.1396], "центр": [47.8388, 35.1396],
    "фестивальна": [47.8385, 35.1380], "фестивальная": [47.8385, 35.1380],
    "фестик": [47.8385, 35.1380], "соборний": [47.8388, 35.1396],
    "соборный": [47.8388, 35.1396], "маяковського": [47.8442, 35.1255],
    "маяковского": [47.8442, 35.1255], "райдуга": [47.8458, 35.1172],
    "радуга": [47.8458, 35.1172], "україна": [47.8425, 35.1325],
    "украина": [47.8425, 35.1325], "троянди": [47.8260, 35.1180],
    "пушкіна": [47.8265, 35.1575], "парк перемоги": [47.8328, 35.1565],
    "славутич арена": [47.8575, 35.0985],

    # Александровский (Старый город / Малый)
    "олександрівський": [47.8165, 35.1740], "александровский": [47.8165, 35.1740],
    "жовтневий": [47.8165, 35.1740], "олександрівка": [47.8165, 35.1740],
    "малий": [47.8140, 35.1680], "малый": [47.8140, 35.1680],
    "малий ринок": [47.8140, 35.1680], "малый рынок": [47.8140, 35.1680],
    "старе місто": [47.8130, 35.1740], "старый город": [47.8130, 35.1740],
    "анголенко": [47.8065, 35.1815], "анголенка": [47.8065, 35.1815],
    "базарна": [47.8065, 35.1815], "базарная": [47.8065, 35.1815],
    "дубовка": [47.8085, 35.1580], "дубовий гай": [47.8085, 35.1580],
    "дубовая роща": [47.8085, 35.1580], "бомбей": [47.8260, 35.1620],
    "набережна": [47.8240, 35.1280], "набережная": [47.8240, 35.1280],
    "набка": [47.8240, 35.1280],

    # Коммунарский (Космос / Пески / Южный)
    "комунарський": [47.7755, 35.1920], "коммунарский": [47.7755, 35.1920],
    "комунар": [47.7755, 35.1920], "коммунар": [47.7755, 35.1920],
    "космос": [47.7755, 35.1920], "космічний": [47.7755, 35.1920],
    "космический": [47.7755, 35.1920], "піски": [47.7580, 35.1880],
    "пески": [47.7580, 35.1880], "південний": [47.7580, 35.1880],
    "южный": [47.7580, 35.1880], "южний": [47.7580, 35.1880],
    "південь": [47.7580, 35.1880], "юг": [47.7580, 35.1880],
    "дослідна": [47.765089, 35.207219], "опытная": [47.765089, 35.207219],
    "опытная станция": [47.7680, 35.2250], "дослідна станція": [47.7680, 35.2250],
    "гребний канал": [47.7620, 35.1680], "гребной канал": [47.7620, 35.1680],
    "гребной": [47.7620, 35.1680], "автовокзал": [47.7955, 35.1820],
    "вокзал": [47.7915, 35.1840], "запоріжжя-1": [47.7915, 35.1840],
    "запорожье-1": [47.7915, 35.1840], "зп-1": [47.7915, 35.1840],
    "обласна": [47.7865, 35.1940], "областная": [47.7865, 35.1940],
    "обласна лікарня": [47.7865, 35.1940], "обллікарня": [47.7865, 35.1940],
    "облбольница": [47.7865, 35.1940], "заз": [47.7860, 35.1920],
    "автозаз": [47.7860, 35.1920], "полуторка": [47.7620, 35.2250],
    "ромакс": [47.7620, 35.2250],

    # Шевченковский (Шевчик)
    "шевченківський": [47.8445, 35.2140], "шевченковский": [47.8445, 35.2140],
    "шевчік": [47.8445, 35.2140], "шевчик": [47.8445, 35.2140],
    "шева": [47.8445, 35.2140], "1-й шевчік": [47.8410, 35.2050],
    "1-й шевчик": [47.8410, 35.2050], "1 шевчик": [47.8410, 35.2050],
    "2-й шевчік": [47.8470, 35.2210], "2-й шевчик": [47.8470, 35.2210],
    "2 шевчик": [47.8470, 35.2210], "3-й шевчік": [47.8540, 35.2360],
    "3-й шевчик": [47.8540, 35.2360], "3 шевчик": [47.8540, 35.2360],
    "зелений яр": [47.8360, 35.2320], "зеленый яр": [47.8360, 35.2320],
    "зеленка": [47.8360, 35.2320], "дімітрова": [47.8560, 35.2220],
    "димитрова": [47.8560, 35.2220], "військбуд": [47.8380, 35.2680],
    "военстрой": [47.8380, 35.2680], "леваневського": [47.8320, 35.2450],
    "леваневского": [47.8320, 35.2450], "левани": [47.8320, 35.2450],
    "мотор січ": [47.8250, 35.2050], "мотор сич": [47.8250, 35.2050],
    "мотор": [47.8250, 35.2050], "іванова": [47.8445, 35.2140],
    "иванова": [47.8445, 35.2140], "чарівна": [47.8475, 35.2310],
    "чаривная": [47.8475, 35.2310], "мокрянка": [47.8620, 35.2580],
    "карантинка": [47.8210, 35.2150],

    # Заводский (Кичкас / Заводы)
    "заводський": [47.8825, 35.1610], "заводской": [47.8825, 35.1610],
    "кічкас": [47.8825, 35.1610], "кичкас": [47.8825, 35.1610],
    "павло-кічкас": [47.8825, 35.1610], "павло-кичкас": [47.8825, 35.1610],
    "пк": [47.8825, 35.1610], "заводи": [47.8760, 35.1720],
    "заводы": [47.8760, 35.1720], "завод": [47.8760, 35.1720],
    "запоріжсталь": [47.8720, 35.1680], "запорожсталь": [47.8720, 35.1680],
    "дніпроспецсталь": [47.8750, 35.1740], "днепроспецсталь": [47.8750, 35.1740],
    "дсс": [47.8750, 35.1740], "скворцова": [47.8870, 35.1580],
    "дд": [47.8825, 35.2050], "депо": [47.8825, 35.2050],
    "ліве": [47.8825, 35.2050], "левое": [47.8825, 35.2050],
    "запоріжжя-ліве": [47.8825, 35.2050], "запорожье-левое": [47.8825, 35.2050],
    "лівий берег": [47.8360, 35.1780], "левый берег": [47.8360, 35.1780],

    # Днепровский (Осипок / Бородок / Правый / ВХ)
    "дніпровський": [47.8780, 35.0580], "днепровский": [47.8780, 35.0580],
    "ленінський": [47.8780, 35.0580], "ленинский": [47.8780, 35.0580],
    "осипенківський": [47.8780, 35.0420], "осипенковский": [47.8780, 35.0420],
    "осипок": [47.8780, 35.0420], "бородінський": [47.8920, 35.0580],
    "бородинский": [47.8920, 35.0580], "бородок": [47.8920, 35.0580],
    "правий берег": [47.8680, 35.0580], "правый берег": [47.8680, 35.0580],
    "праве": [47.8680, 35.0580], "правое": [47.8680, 35.0580],
    "правий": [47.8680, 35.0580], "правый": [47.8680, 35.0580],
    "великий луг": [47.9080, 35.0550], "великий": [47.9080, 35.0550],
    "луг": [47.9080, 35.0550], "верхня хортиця": [47.8320, 35.0520],
    "верхняя хортица": [47.8320, 35.0520], "вх": [47.8320, 35.0520],
    "соцмісто": [47.8572, 35.1025], "соцгород": [47.8572, 35.1025],
    "соц": [47.8572, 35.1025], "металургів": [47.8585, 35.1055],
    "металлургов": [47.8585, 35.1055], "мет": [47.8585, 35.1055],
    "портова": [47.8655, 35.0920], "портовая": [47.8655, 35.0920],
    "річпорт": [47.8655, 35.0920], "речпорт": [47.8655, 35.0920],
    "порт": [47.8655, 35.0920], "гес": [47.8685, 35.0860],
    "дніпрогес": [47.8685, 35.0860], "днепрогэс": [47.8685, 35.0860],
    "гэс": [47.8685, 35.0860], "зтз": [47.8885, 35.0725],
    "дніпрельстан": [47.8735, 35.0760], "днепрельстан": [47.8735, 35.0760],
    "тиражна": [47.8520, 35.0680], "тиражная": [47.8520, 35.0680],

    # Хортицкий (Бабурка / НХ / Остров)
    "хортицький": [47.8480, 35.0480], "хортицкий": [47.8480, 35.0480],
    "бабурка": [47.8480, 35.0480], "бабур": [47.8480, 35.0480],
    "бабурочка": [47.8480, 35.0480], "хортиця": [47.8180, 35.0820],
    "хортица": [47.8180, 35.0820], "острів": [47.8180, 35.0820],
    "остров": [47.8180, 35.0820], "мости": [47.8320, 35.0860],
    "мосты": [47.8320, 35.0860], "острів/мости": [47.8320, 35.0860],
    "нижня хортиця": [47.7680, 35.0720], "нижняя хортица": [47.7680, 35.0720],
    "нх": [47.7680, 35.0720], "село бабурка": [47.8240, 34.9850],
    "с.бабурка": [47.8240, 34.9850], "с. бабурка": [47.8240, 34.9850],

    # Прочие пригороды и область
    "жданівський": [47.8280, 35.1050], "придніпровське": [47.8260, 35.1050], "приднепровское": [47.8260, 35.1050],
    "кар'єри": [47.8260, 35.3650], "карьеры": [47.8260, 35.3650], "карєри": [47.8260, 35.3650],
    "ростуще": [47.8210, 35.3780], "наталівка": [47.8330, 35.3520], "мокра московка": [47.8240, 35.3400],
    "долинське": [47.8125, 34.9380], "долинское": [47.8125, 34.9380],
    "кущове": [47.7810, 35.3340], "кущевое": [47.7810, 35.3340],
    "веселянка": [47.7050, 35.3440], "новоіванівка": [47.8540, 35.6120], "новоивановка": [47.8540, 35.6120],
    "водосховище": [47.7650, 35.1350], "аеропорт": [47.8669, 35.3156], "аэропорт": [47.8669, 35.3156],
    "балабине": [47.7445, 35.2210], "кушугум": [47.6750, 35.2120],
    "малокатеринівка": [47.6580, 35.2420], "приморське": [47.6190, 35.2910],
    "степногірськ": [47.5892, 35.3611], "комишуваха": [47.7194, 35.5247], "комішуваха": [47.7194, 35.5247],
    "новотаврійське": [47.7580, 35.5120], "степне": [47.7950, 35.3080], "розумівка": [47.7520, 35.1340],
    "біленьке": [47.6210, 35.0420], "канівське": [47.6980, 35.0850], "яковлеве": [47.8950, 35.4250],
    "сонячне": [47.9210, 35.1250], "люцерна": [47.8120, 35.3150],
    "любімівка": [47.9050, 35.3950], "любимівка": [47.9050, 35.3950], "любимовка": [47.9050, 35.3950],
    "вербове": [47.5520, 35.8980], "вербовое": [47.5520, 35.8980],
    "богатирівка": [47.9250, 35.2350], "богатыревка": [47.9250, 35.2350],
    "георгіївське": [47.9680, 35.2980], "георгиевское": [47.9680, 35.2980],
    "новосергіївка": [47.7600, 35.6500], "новосергиевка": [47.7600, 35.6500],
    "великодубове": [47.7200, 35.7200], "великодубово": [47.7200, 35.7200],
    "берестове": [48.0350, 35.6950], "берестовое": [48.0350, 35.6950],
    "мирне": [47.2550, 35.4150], "мирное": [47.2550, 35.4150],
    "семенівка": [47.8980, 35.3450], "семеновка": [47.8980, 35.3450],
    "матвіївка": [47.9430, 35.2580], "купріянівка": [47.9580, 35.3980], "смоляне": [47.9120, 35.0180],
    "привітне": [47.9255, 35.0394], "лукашеве": [47.9597, 34.9742],
    "володимирівське": [47.9102, 35.0764], "андріївка": [47.9912, 35.1924],
    "шевченкове": [47.7520, 35.6120], "вільнянськ": [47.9445, 35.4328], "солоне": [47.9720, 35.3750],
    "новогупалівка": [48.0350, 35.4210], "максимівка": [48.0120, 35.5520], "кам'яне": [47.9120, 35.3880],
    "камяне": [47.9120, 35.3880], "мануйлівка": [47.8820, 35.5250], "новопавлівка": [47.6420, 35.7220],
    "зарічне": [47.7420, 35.6120], "оленівка": [47.6950, 35.6180], "оріхів": [47.5667, 35.7833],
    "орехов": [47.5667, 35.7833], "нове": [47.6620, 35.8050],
    "новомиколаївка": [47.9781, 35.9089], "новониколаевка": [47.9781, 35.9089],
    "тернувате": [47.8286, 36.1269], "приморське (тернувате)": [47.8100, 36.1100],
    "зелений гай": [47.8820, 35.5850], "зеленый гай": [47.8820, 35.5850],
    "зелений": [47.8360, 35.2320], "зелене": [47.8360, 35.2320],
    "михайло-лукашеве": [47.9589, 35.5892], "михайло-лукашово": [47.9589, 35.5892],
    "михайлівське": [47.9120, 35.5120], "михайловское": [47.9120, 35.5120],
    "новодмитрівка": [47.9420, 35.6120], "ново-дмитрівське": [47.9420, 35.6120],
    "тепличне": [47.8685, 35.2980], "тепличный": [47.8685, 35.2980],
    "мелітополь": MELITOPOL_BASE_COORDS, "мелитополь": MELITOPOL_BASE_COORDS,
    "приморськ": PRIMORSK_TOT_COORDS, "приморск": PRIMORSK_TOT_COORDS,
    "приазов'я": [46.7420, 36.0200], "приазовье": [46.7420, 36.0200],
    "бердянськ": [46.7597, 36.7986], "бердянск": [46.7597, 36.7986],
    "маріуполь": [47.0971, 37.5434], "мариуполь": [47.0971, 37.5434],
    "чернігівка": [47.1917, 36.2042],
    "пологи": [47.4760, 36.2540], "полог": [47.4760, 36.2540], "пологах": [47.4760, 36.2540],
    "молочанськ": [47.2067, 35.5956], "токмак": [47.2514, 35.7061], "пришиб": [47.2611, 35.3208],
    "михайлівка (пришиб)": [47.2747, 35.2225], "бурчак": [47.3736, 35.3186], "василівка": [47.4367, 35.2800],
    "малі щербаки": [47.5667, 35.6000], "гуляйпільське": [47.6472, 36.1222], "гуляйполе": [47.6610, 36.2650],
    "дніпрорудне": [47.3814, 34.9869], "плавні": [47.5431, 35.3292], "кам'янське": [47.5347, 35.3611],
    "верхня криниця": [47.4847, 35.3028], "енергодар": [47.4989, 34.6561],
}

# ================= 18 КАТЕГОРІЙ ЦІЛЕЙ =================
THREATS_DICT = {
    "shahed": {"name": "Шахед", "short": "Шахед", "speed": 185, "ttl": 900, "keywords": ["звичайний шахет", "звичайний шах", "шахет", "шахед", "шах", "герань", "мопед", "shahed"]},
    "jet_uav": {"name": "Реактивний БпЛА", "short": "Реактив", "speed": 450, "ttl": 600, "keywords": ["реактив", "герань-3", "швидкісний бпла"]},
    "kab": {"name": "КАБ", "short": "КАБ", "speed": 750, "ttl": 900, "keywords": ["пуск каб", "пуска каб", "каби", "каб", "уаб", "фаб"]},
    "su34": {"name": "Су-34", "short": "Су-34", "speed": 1650, "ttl": 7200, "keywords": ["су-34", "su-34", "сушок", "сушка", "сушки", "сучк", "активність сушок", "на пускові", "на пусковые"]},
    "su35": {"name": "Су-35", "short": "Су-35", "speed": 2450, "ttl": 7200, "keywords": ["су-35", "su-35"]},
    "su30": {"name": "Су-30", "short": "Су-30", "speed": 2285, "ttl": 7200, "keywords": ["су-30", "su-30"]},
    "su57": {"name": "Су-57", "short": "Су-57", "speed": 2600, "ttl": 7200, "keywords": ["су-57", "su-57"]},
    "aviation": {"name": "Авіація", "short": "Авіація", "speed": 1150, "ttl": 7200, "keywords": ["борт", "тактична авіація", "авіаці", "літак"]},
    "unknown_uav": {"name": "Невідомий БпЛА", "short": "БпЛА", "speed": 175, "ttl": 900, "keywords": ["невідомий бпла"]},
    "banderol": {"name": "Бандероль", "short": "Бандероль", "speed": 625, "ttl": 900, "keywords": ["бандерол"]},
    "recon_uav": {"name": "Розвідувальний БпЛА", "short": "Розвідник", "speed": 125, "ttl": 900, "keywords": ["розвід", "орлан", "зала", "zala", "supercam"]},
    "molniya": {"name": "БпЛА Молнія", "short": "Молнія", "speed": 120, "ttl": 900, "keywords": ["молні", "блискавк"]},
    "lancet": {"name": "Ланцет", "short": "Ланцет", "speed": 110, "ttl": 900, "keywords": ["ланцет", "lancet"]},
    "fpv": {"name": "FPV-дрон", "short": "FPV", "speed": 110, "ttl": 900, "keywords": ["fpv", "фпв", "камікадзе"]},
    "cruise_missile": {"name": "Ракета", "short": "Ракета", "speed": 950, "ttl": 900, "keywords": ["крилата", "х-59", "х-69", "калібр", "ракет"]},
    "ballistic": {"name": "Балістика", "short": "Балістика", "speed": 2750, "ttl": 900, "keywords": ["балістик", "іскандер", "кинджал"]},
    "mlrs": {"name": "РСЗВ", "short": "РСЗВ", "speed": 85, "ttl": 900, "keywords": ["рсзв", "град", "ураган", "смерч"]},
    "artillery": {"name": "Артилерія", "short": "Арта", "speed": 60, "ttl": 900, "keywords": ["арта", "артилері", "обстріл"]},
}

# ================= РЕГУЛЯРКИ =================
INTERCEPTOR_SKIP_RE = re.compile(
    r"\b(перехоплювач\w*|перехватчик\w*|перехоплює\w*|наш\w*\s+дрон\w*|наш\w*\s+ппо)\b",
    re.IGNORECASE,
)
SUMMARY_RE = re.compile(r"\b(загальна\s+по|загалом\s+по|підсумок\s+по)\b", re.IGNORECASE)
DISMISS_LINE_RE = re.compile(
    r"\b(впал\w*|прилит\w*|прильот\w*|прилет\w*|вибух\w*|взрыв\w*|минус|мінус|"
    r"збит\w*|сбит\w*|ликвидован\w*|ліквідован\w*|видбий|відбій|отбой|"
    r"зник\w*|исчез\w*|втрач\w*|потер\w*|"
    r"поган\w*\s+фикс\w*|не\s+фикс\w*|без\s+фикс\w*|"
    r"локацийно|локаційно|локационно|почул\w*)\b",
    re.IGNORECASE,
)
AIRCRAFT_CLEAR_RE = re.compile(
    r"(без\s+нових\s+літак\w*|без\s+новых\s+самолет\w*|літак\w*\s+пішл\w*|літак\w*\s+відлет\w*|"
    r"пускові\s+порожні|чисто\s+по\s+авіаці|відбій\s+авіаці|відбій\s+по\s+су)",
    re.IGNORECASE,
)
EXIT_REGION_RE = re.compile(
    r"\b(вилет\w*|піш\w*|вийш\w*)\s+(?:на\s+)?(дніпропетровщин\w*|дніпр\w*|донеччин\w*|херсонщин\w*|луганщин\w*)",
    re.IGNORECASE,
)
NEWS_STOP_RE = re.compile(r"\b(втратило\s+ще\s+одну\s+частинку|пригоди|історії|руен\w*)\b", re.IGNORECASE)
ORBIT_RE = re.compile(r"\b(кружля\w*|колом|над|в\s+районі|в\s+районе|під\s+захист\w*|под\s+защит\w*)\b", re.IGNORECASE)
PATROL_RE = re.compile(r"\b(патрул\w*)\b", re.IGNORECASE)
LAUNCH_POINT_RE = re.compile(r"\b(на\s+пусков\w*|пусков\w*\s+під|пусковые\s+под)\b", re.IGNORECASE)
TURN_UPDATE_RE = re.compile(
    r"\b(повернув\w*|розвернув\w*|далі\s+на|змінив\s+курс|курс\s+на|курс\s+)\b",
    re.IGNORECASE,
)
ALT_RE = re.compile(r"висот[аи]?\s*[:\-]?\s*(\d{2,5})(?:\s*м)?", re.IGNORECASE)
COUNT_SEGMENT_RE = re.compile(r"(?:^|\s)(\d{1,2})\s*[xх×\-–—.)]?\s+([^0-9]+?)(?=(?:\s+\d{1,2}\s*[xх×\-–—.)]?\s+)|$)", re.IGNORECASE)
FROM_TO_RE = re.compile(
    r"\b(?:з|с|зі|зи|від|вид|повз|через|біля|биля|возле|коло|около)\s+(.+?)\s+"
    r"(?:на|в|до|курс\s+на|у\s+бік|у\s+бик|в\s+бік|в\s+бик|в\s+сторону|напрям\w*)\s+(.+)$",
    re.IGNORECASE,
)

DIR_OFFSETS = {
    "півноч": (0.18, 0.0),
    "пивноч": (0.18, 0.0),
    "півдн": (-0.18, 0.0),
    "пивдн": (-0.18, 0.0),
    "заход": (0.0, -0.24),
    "сход": (0.0, 0.24),
}


def safe_print(msg: str) -> None:
    print(f"[{now_kyiv().strftime('%H:%M:%S')}] {msg}", flush=True)


def _norm_match(s: str) -> str:
    return (
        str(s or "")
        .lower()
        .replace("їі", "ії")
        .replace("ь", "")
        .replace("’", "'")
        .replace("ё", "е")
        .replace("і", "и")
        .replace("ї", "и")
        .replace("є", "е")
    )


def is_valid_zp_coords(coords) -> bool:
    if not coords or len(coords) != 2:
        return False
    lat, lon = float(coords[0]), float(coords[1])
    return (ZP_LAT_RANGE[0] <= lat <= ZP_LAT_RANGE[1]) and (ZP_LON_RANGE[0] <= lon <= ZP_LON_RANGE[1])


def is_allowed_location(name: str, coords: list[float]) -> bool:
    if not is_valid_zp_coords(coords):
        return False
    low = name.lower().strip()
    if low in SEED_LOCATIONS:
        return True
    if is_south_of_front(coords[0], coords[1]):
        return low in ALLOWED_TOT_KEYS
    return True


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
            for k, v in data.items():
                key = str(k).strip().lower()
                if len(key) < 3 or key in SEED_LOCATIONS:
                    continue
                nm = _norm_match(key)
                if any(nm.startswith(p) for p in AMBIGUOUS_EXACT_PREFIXES) and " " not in key and "-" not in key:
                    continue
                coords = None
                if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
                    coords = [float(v[0]), float(v[1])]
                elif isinstance(v, dict) and "lat" in v and "lon" in v:
                    coords = [float(v["lat"]), float(v["lon"])]
                elif isinstance(v, list) and v and isinstance(v[0], dict):
                    lat, lon = v[0].get("lat"), v[0].get("lon")
                    if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                        coords = [float(lat), float(lon)]
                if coords and is_allowed_location(key, coords):
                    merged[key] = coords
        except Exception as e:
            safe_print(f"[LOC] Помилка {path}: {e}")
    return merged


LOCATIONS = load_locations()
LOCATION_PATTERNS: list[tuple[str, list[float], re.Pattern]] = []
for _name, _coords in sorted(LOCATIONS.items(), key=lambda x: -len(x[0])):
    if len(_name) < 2:
        continue
    _nm = _norm_match(_name)
    if any(_nm.startswith(p) for p in AMBIGUOUS_EXACT_PREFIXES):
        _pat = re.compile(r"(?<!\w)" + re.escape(_nm) + r"(?!\w)")
    else:
        _stem = _nm[:-1] if len(_nm) >= 6 and _nm[-1] in "аяеоиуй" else _nm
        _pat = re.compile(r"(?<!\w)" + re.escape(_stem) + r"\w*(?!\w)")
    LOCATION_PATTERNS.append((_name, _coords, _pat))


active_targets: dict[str, dict] = {}
recent_messages: list[dict] = []
_msg_to_target: dict[int, str] = {}
_msg_to_targets: dict[int, list[str]] = {}
_seen_msg_ids: set[int] = set()
_seen_msg_order: deque[int] = deque(maxlen=1000)
_seen_msg_texts: dict[str, float] = {}
_last_launch_coords: list[float] | None = None
_next_target_num = 1
_state_lock = threading.Lock()
_http_session = requests.Session()
_last_pushed_hash = ""
_tot_cache = {"ts": 0.0, "geojson": {"type": "FeatureCollection", "features": []}}
_fb_db_ref = None
_sync_lock = threading.Lock()
_sync_event = threading.Event()
_sync_dirty = False
_sync_force = False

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


def offset_coords_km(coords: list[float], bearing_deg: float, dist_km: float) -> list[float]:
    lat, lon = float(coords[0]), float(coords[1])
    br = math.radians(bearing_deg)
    dlat = (dist_km / 111.32) * math.cos(br)
    dlon = (dist_km / (111.32 * max(0.25, math.cos(math.radians(lat))))) * math.sin(br)
    return [round(lat + dlat, 6), round(lon + dlon, 6)]


def compute_current_pos(target: dict, now_ts: float) -> list[float]:
    dst = target.get("to_coords") or ZP_CENTER
    if target.get("orbiting"):
        radius = float(target.get("orbit_radius_km") or 6.5)
        speed_deg = float(target.get("orbit_speed_deg_s") or 34.0)
        direction = float(target.get("orbit_direction") or 1.0)
        phase = float(target.get("orbit_phase_deg") or 0.0)
        elapsed = max(0.0, now_ts - float(target.get("spawn_at") or target.get("updated_at") or now_ts))
        ang = phase + direction * speed_deg * elapsed
        return offset_coords_km(dst, ang, radius)

    src = target.get("from_coords")
    if not src:
        return list(dst)
    dist = haversine_km(src, dst)
    if dist < 0.05:
        return list(dst)
    speed_km_s = max(40.0, float(target.get("speed") or 200.0)) / 3600.0
    elapsed = max(0.0, now_ts - float(target.get("spawn_at") or target.get("updated_at") or now_ts))
    progress = min(1.0, (speed_km_s * elapsed) / dist)
    lat = src[0] + (dst[0] - src[0]) * progress
    lon = src[1] + (dst[1] - src[1]) * progress
    return [round(lat, 6), round(lon, 6)]


def is_duplicate_tg_message(msg_id: int | None, text: str, is_edit: bool) -> bool:
    now = time.time()
    norm = " ".join((text or "").lower().split())

    if not is_edit and msg_id is not None and msg_id in _seen_msg_ids:
        return True

    if norm:
        prev_ts = _seen_msg_texts.get(norm, 0.0)
        if (now - prev_ts) < (1.5 if is_edit else 45.0):
            return True
        _seen_msg_texts[norm] = now

    if msg_id is not None and msg_id not in _seen_msg_ids:
        _seen_msg_ids.add(msg_id)
        if len(_seen_msg_order) == _seen_msg_order.maxlen:
            old_id = _seen_msg_order.popleft()
            _seen_msg_ids.discard(old_id)
        _seen_msg_order.append(msg_id)

    if len(_seen_msg_texts) > 1000:
        cutoff = now - 600
        for k in [k for k, v in _seen_msg_texts.items() if v < cutoff]:
            del _seen_msg_texts[k]

    return False


def load_state_from_disk() -> None:
    global _next_target_num
    if not os.path.exists(STATE_FILE):
        return
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)
        if not isinstance(st, dict):
            return
        now = time.time()
        max_num = 0
        with _state_lock:
            for t in st.get("targets", []):
                ttl = float(t.get("ttl") or (600 if t.get("type") == "jet_uav" else 900))
                if now - float(t.get("updated_at", 0)) <= ttl:
                    active_targets[t["id"]] = t
                    max_num = max(max_num, int(t.get("num", 0) or 0))
            for m in st.get("messages", []):
                if now - float(m.get("timestamp", 0)) <= FEED_MAX_AGE_SEC:
                    recent_messages.append(m)
            for mid in st.get("seen_ids", []):
                if isinstance(mid, int):
                    _seen_msg_ids.add(mid)
                    _seen_msg_order.append(mid)
            for k, v in (st.get("msg_to_target") or {}).items():
                if v in active_targets:
                    _msg_to_target[int(k)] = v
            for k, v_list in (st.get("msg_to_targets") or {}).items():
                valid = [tid for tid in (v_list or []) if tid in active_targets]
                if valid:
                    _msg_to_targets[int(k)] = valid
            _next_target_num = max_num + 1
        safe_print(f"[STATE] Завантажено з диска: цілей={len(active_targets)}, reply_map={len(_msg_to_target)}")
    except Exception as e:
        safe_print(f"[STATE] Помилка читання: {e}")


def save_state_to_disk(payload: dict) -> None:
    try:
        to_save = dict(payload)
        to_save["seen_ids"] = list(_seen_msg_order)[-500:]
        to_save["msg_to_target"] = {
            str(k): v for k, v in list(_msg_to_target.items())[-500:]
        }
        to_save["msg_to_targets"] = {
            str(k): v for k, v in list(_msg_to_targets.items())[-300:]
        }
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(to_save, f, ensure_ascii=False)
    except Exception:
        pass


def detect_threat(text: str) -> str:
    low = _norm_match(text)
    if "пуск каб" in low or "пуска каб" in low or ("каб" in low and "напрям" in low):
        return "kab"
    for t_key in (
        "su34", "su35", "su30", "su57", "aviation", "kab",
        "banderol", "recon_uav", "molniya", "lancet", "fpv",
        "ballistic", "cruise_missile", "mlrs", "artillery",
        "jet_uav", "shahed",
    ):
        if any(_norm_match(kw) in low for kw in THREATS_DICT[t_key]["keywords"]):
            return t_key
    if re.search(r"\b(бпла|дрон\w*)\b", low):
        return "unknown_uav"
    return "jet_uav"


def has_explicit_threat_word(text: str) -> bool:
    low = _norm_match(text)
    if re.search(r"\b(бпла|дрон\w*)\b", low):
        return True
    return any(_norm_match(kw) in low for k in THREATS_DICT for kw in THREATS_DICT[k]["keywords"])


def extract_altitude(text: str) -> int | None:
    m = ALT_RE.search(text.replace(".", "").replace(",", ""))
    if m:
        try:
            val = int(m.group(1))
            if 20 <= val <= 20000:
                return val
        except ValueError:
            pass
    return None


def extract_start_from_direction(text: str, dst_coords: list[float]) -> list[float] | None:
    low = _norm_match(text)
    if "підвн" in low or "пивдн" in low:
        return [dst_coords[0] - 0.16, dst_coords[1]]
    for kw, (dlat, dlon) in DIR_OFFSETS.items():
        if re.search(rf"\b(з|с|зі|зи|від|вид)\s+{kw}\w*", low):
            return [dst_coords[0] + dlat, dst_coords[1] + dlon]
    return None


def resolve_location_name(name: str) -> tuple[str, list[float]] | None:
    if not name:
        return None
    low = name.strip().lower()
    if low in LOCATIONS:
        return fmt_loc_name(low), list(LOCATIONS[low])
    nm = _norm_match(low)
    for k, coords in LOCATIONS.items():
        if _norm_match(k) == nm or nm in _norm_match(k):
            return fmt_loc_name(k), list(coords)
    return None


def extract_locations(text: str, threat_key: str) -> list[tuple[str, list[float]]]:
    low = _norm_match(text)
    found = []
    for name, coords, pat in LOCATION_PATTERNS:
        for m in pat.finditer(low):
            c = list(coords)
            if threat_key in AIRCRAFT_KEYS and "примор" in name:
                name = "приморськ"
                c = list(PRIMORSK_TOT_COORDS)
            found.append((m.start(), -(m.end() - m.start()), m.end(), name, c))
    found.sort(key=lambda x: (x[0], x[1]))
    out = []
    last_end = -1
    for pos, _neg_len, end_pos, name, coords in found:
        if pos < last_end:
            continue
        out.append((name, coords))
        last_end = end_pos
    return out


def extract_counted_items(text: str, global_threat: str) -> list[tuple[int, str]]:
    items: list[tuple[int, str]] = []
    for ln in [l.strip() for l in (text or "").splitlines() if l.strip()]:
        low_ln = _norm_match(ln)
        if "почул" in low_ln or "без фиксац" in low_ln or EXIT_REGION_RE.search(ln):
            continue
        segs = list(COUNT_SEGMENT_RE.finditer(ln))
        if segs:
            for m in segs:
                cnt = int(m.group(1))
                body = m.group(2).strip()
                low_body = _norm_match(body)
                if "почул" in low_body or "без фиксац" in low_body or EXIT_REGION_RE.search(body):
                    continue
                locs = extract_locations(body, global_threat)
                if len(locs) >= 2 and not re.search(r"\b(на|в|у|до|курс|з|зі|зи|від|вид|повз|через|біля|биля|бік|бик|сторон|напрям)\b", low_body):
                    for loc_name, _ in locs:
                        items.append((cnt, loc_name))
                elif locs:
                    items.append((cnt, body))
        elif extract_locations(ln, global_threat):
            items.append((1, ln))
    return items


def _find_parent_target_by_reply(reply_to_id: int | None, reply_quote: str | None = None) -> str | None:
    if not reply_to_id:
        return None
    if reply_to_id in _msg_to_target:
        tid = _msg_to_target[reply_to_id]
        if tid in active_targets:
            return tid
    if reply_to_id in _msg_to_targets:
        tids = [tid for tid in _msg_to_targets[reply_to_id] if tid in active_targets]
        if not tids:
            return None
        if reply_quote:
            q_locs = extract_locations(reply_quote, "jet_uav")
            if q_locs:
                q_key = q_locs[-1][0]
                for tid in tids:
                    if active_targets[tid].get("to_key") == q_key:
                        return tid
        return tids[-1]
    return None


def _dedup_same_type_nearby(targets: list[dict], radius_km: float = 2.5) -> list[dict]:
    kept: list[dict] = []
    for t in sorted(targets, key=lambda x: float(x.get("updated_at", 0)), reverse=True):
        if t.get("manual") or t.get("type") in AIRCRAFT_KEYS:
            kept.append(t)
            continue
        if any(
            k.get("type") == t.get("type")
            and haversine_km(k.get("to_coords"), t.get("to_coords")) < radius_km
            for k in kept
        ):
            continue
        kept.append(t)
    return sorted(kept, key=lambda x: float(x.get("updated_at", 0)))


def _dedup_jet_targets(targets: list[dict]) -> list[dict]:
    jets = sorted([t for t in targets if t.get("type") == "jet_uav"], key=lambda x: float(x.get("updated_at", 0)), reverse=True)
    others = [t for t in targets if t.get("type") != "jet_uav"]
    kept_jets: list[dict] = []
    for jt in jets:
        if jt.get("manual"):
            kept_jets.append(jt)
            continue
        if any(haversine_km(jt.get("to_coords"), k.get("to_coords")) < 2.5 for k in kept_jets):
            continue
        kept_jets.append(jt)
        if len(kept_jets) >= MAX_JET_UAV_TARGETS:
            break
    return sorted(others + kept_jets, key=lambda x: float(x.get("updated_at", 0)))[-MAX_ACTIVE_TARGETS:]


def build_payload() -> dict:
    with _state_lock:
        now = time.time()
        expired = []
        for tid, t in active_targets.items():
            ttl = float(t.get("ttl") or (600 if t.get("type") == "jet_uav" else 900))
            if now - float(t.get("updated_at", 0)) > ttl:
                expired.append(tid)
                continue
            if t.get("returning_to_base"):
                curr = compute_current_pos(t, now)
                if haversine_km(curr, MELITOPOL_BASE_COORDS) <= 2.5:
                    expired.append(tid)
        for tid in expired:
            del active_targets[tid]

        visible = [t for t in active_targets.values() if not t.get("lost_fix")]
        visible = _dedup_jet_targets(visible)
        visible = _dedup_same_type_nearby(visible, radius_km=2.5)

        msgs = [m for m in recent_messages if now - m["timestamp"] <= FEED_MAX_AGE_SEC]
        recent_messages[:] = msgs[-MAX_FEED_ITEMS:]
        return {
            "updated": now_kyiv().strftime("%H:%M:%S"),
            "server_ts": now,
            "targets": visible,
            "messages": list(reversed(recent_messages))[-MAX_FEED_ITEMS:],
        }


def _firebase_worker() -> None:
    """Один быстрый поток: сразу шлёт самое свежее состояние без очереди из старых PUT."""
    global _sync_dirty, _sync_force, _last_pushed_hash
    while True:
        _sync_event.wait()
        _sync_event.clear()
        with _sync_lock:
            force = _sync_force
            _sync_force = False
            _sync_dirty = False
        payload = build_payload()
        save_state_to_disk(payload)
        if not FIREBASE_URL:
            continue
        sig = hashlib.md5(json.dumps({
            "targets": payload.get("targets"),
            "msgs_top": (payload.get("messages") or [{}])[0].get("id"),
            "msgs_len": len(payload.get("messages", [])),
        }, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        if not force and sig == _last_pushed_hash:
            continue
        _last_pushed_hash = sig
        try:
            if _fb_db_ref is not None:
                _fb_db_ref.set(payload)
            else:
                _http_session.put(f"{FIREBASE_URL}/radar.json", json=payload, timeout=2.5)
        except Exception as e:
            safe_print(f"[FIREBASE] Sync помилка: {e}")


def sync_firebase_async(force: bool = False) -> None:
    global _sync_dirty, _sync_force
    with _sync_lock:
        _sync_dirty = True
        if force:
            _sync_force = True
    _sync_event.set()


def fetch_tot_geojson() -> dict:
    now = time.time()
    if now - _tot_cache["ts"] < TOT_CACHE_TTL_SEC and _tot_cache["geojson"]["features"]:
        return _tot_cache["geojson"]
    try:
        r = _http_session.get("https://deepstatemap.live/api/history/last", timeout=6)
        if r.ok:
            data = r.json()
            gj = data.get("map") if isinstance(data, dict) else None
            if isinstance(gj, dict) and gj.get("features"):
                _tot_cache["ts"] = now
                _tot_cache["geojson"] = gj
                return gj
    except Exception:
        pass
    return _tot_cache["geojson"]


def create_manual_target(data: dict) -> dict | None:
    global _next_target_num
    t_type = str(data.get("type", "jet_uav")).strip().lower()
    if t_type not in THREATS_DICT:
        t_type = "jet_uav"
    to_res = resolve_location_name(str(data.get("to", "")))
    if not to_res:
        return None
    to_name, dst_coords = to_res
    from_res = resolve_location_name(str(data.get("from", "")))
    from_coords = from_res[1] if from_res else None

    t_cfg = THREATS_DICT[t_type]
    speed = max(40.0, float(data.get("speed") or t_cfg["speed"])) * VISUAL_SPEED_FACTOR
    alt = int(data["alt"]) if data.get("alt") not in (None, "", 0, "0") else None

    now_ts = time.time()
    orbiting = bool(data.get("orbiting")) or (t_type == "su35" and not from_coords)
    if not orbiting and not from_coords and t_type in AIRCRAFT_KEYS:
        from_coords = list(MELITOPOL_BASE_COORDS)

    with _state_lock:
        num = _next_target_num
        _next_target_num += 1
        tid = f"manual_{num}_{t_type}_{int(now_ts)}"
        direction = -1.0 if (num % 2 == 0) else 1.0
        target = {
            "id": tid,
            "num": num,
            "manual": True,
            "type": t_type,
            "name": t_cfg["name"],
            "short": t_cfg["short"],
            "speed": speed,
            "ttl": t_cfg["ttl"],
            "from_coords": None if orbiting else from_coords,
            "to_coords": dst_coords,
            "to_key": to_name.lower(),
            "to_name": to_name,
            "heading": calc_bearing(from_coords, dst_coords) if (from_coords and not orbiting) else 0,
            "anchor_start": bool(from_coords and not orbiting),
            "orbiting": orbiting,
            "orbit_radius_km": 6.5 if orbiting else 0.0,
            "orbit_speed_deg_s": 34.0 if orbiting else 0.0,
            "orbit_direction": direction,
            "orbit_phase_deg": float((num * 67) % 360),
            "wobble_amp_km": 0.9 if t_type in ("shahed", "molniya", "fpv", "recon_uav") else 0.35,
            "anim_style": "orbit" if orbiting else ("jet" if t_type in ("jet_uav", "cruise_missile", "ballistic") else "cruise"),
            "trail": [from_coords, dst_coords] if from_coords else [dst_coords],
            "count": 1,
            "alt": alt,
            "spawn_at": now_ts,
            "updated_at": now_ts,
            "lost_fix": False,
            "returning_to_base": False,
        }
        active_targets[tid] = target

    safe_print(f"[MANUAL +] {t_cfg['name']} → {to_name}")
    sync_firebase_async(force=True)
    return target


def _find_target_to_update(
    reply_to_id: int | None,
    reply_quote: str | None,
    dst_coords: list[float],
    to_key: str,
    effective_key: str,
    now_ts: float,
) -> str | None:
    if not is_valid_zp_coords(dst_coords):
        return None
    parent_tid = _find_parent_target_by_reply(reply_to_id, reply_quote)
    if parent_tid:
        t = active_targets.get(parent_tid)
        if t and haversine_km(t.get("to_coords"), dst_coords) <= 65.0:
            return parent_tid
    for tid, t in sorted(active_targets.items(), key=lambda kv: float(kv[1].get("updated_at", 0)), reverse=True):
        if t.get("manual"):
            continue
        if t.get("type") == effective_key and (now_ts - float(t.get("updated_at", 0))) <= 900:
            if t.get("to_key") == to_key or haversine_km(t.get("to_coords"), dst_coords) <= 22.0:
                return tid
    return None


def _upsert_single_target(
    line_text: str,
    effective_key: str,
    now_ts: float,
    is_edit: bool,
    tg_msg_id: int | None,
    reply_to_id: int | None,
    reply_quote: str | None = None,
    count: int = 1,
    allow_update: bool = True,
) -> str | None:
    global _next_target_num, _last_launch_coords
    low = line_text.lower()
    locs = extract_locations(line_text, effective_key)
    if not locs:
        return None

    is_aircraft = effective_key in AIRCRAFT_KEYS
    is_patrol = bool(PATROL_RE.search(low))
    is_launch_point = bool(LAUNCH_POINT_RE.search(low))
    altitude = extract_altitude(line_text)

    t_cfg = THREATS_DICT[effective_key]
    explicit_from_to = False
    m_ft = FROM_TO_RE.search(line_text)
    if m_ft:
        src_locs = extract_locations(m_ft.group(1), effective_key)
        dst_locs = extract_locations(m_ft.group(2), effective_key)
        if dst_locs:
            explicit_from_to = True
            dst_name, dst_coords = fmt_loc_name(dst_locs[-1][0]), list(dst_locs[-1][1])
            dst_key = dst_locs[-1][0]
            if src_locs:
                from_coords = list(src_locs[0][1])
            else:
                from_coords = extract_start_from_direction(line_text, dst_coords)
        else:
            dst_name, dst_coords = fmt_loc_name(locs[-1][0]), list(locs[-1][1])
            dst_key = locs[-1][0]
            from_coords = locs[0][1] if len(locs) >= 2 else extract_start_from_direction(line_text, dst_coords)
    elif len(locs) >= 2 and re.search(r"\s*[-–—]\s*", line_text):
        dst_name = f"{fmt_loc_name(locs[-2][0])} - {fmt_loc_name(locs[-1][0])}"
        dst_coords = [(locs[-2][1][0] + locs[-1][1][0]) / 2.0, (locs[-2][1][1] + locs[-1][1][1]) / 2.0]
        dst_key = locs[-1][0]
        from_coords = locs[0][1] if len(locs) >= 3 else extract_start_from_direction(line_text, dst_coords)
    else:
        dst_name, dst_coords = fmt_loc_name(locs[-1][0]), list(locs[-1][1])
        dst_key = locs[-1][0]
        from_coords = locs[0][1] if len(locs) >= 2 else extract_start_from_direction(line_text, dst_coords)

    is_over_point = bool(re.search(r"\bнад\b", low)) and not explicit_from_to

    if explicit_from_to:
        is_orbiting = False
    elif effective_key == "su35" and is_patrol:
        is_orbiting = True
        dst_name, dst_coords = "Мелітополь", list(MELITOPOL_BASE_COORDS)
        dst_key = "мелітополь"
        from_coords = None
    elif is_aircraft:
        is_orbiting = False
        if not from_coords:
            from_coords = list(MELITOPOL_BASE_COORDS)
    else:
        is_orbiting = bool(ORBIT_RE.search(low)) or is_over_point

    if is_launch_point:
        effective_key = "su34"
        is_aircraft = True
        is_orbiting = False
        t_cfg = THREATS_DICT["su34"]
        if not from_coords:
            from_coords = list(MELITOPOL_BASE_COORDS)
        _last_launch_coords = list(dst_coords)

    if effective_key == "kab" and not from_coords and _last_launch_coords:
        from_coords = list(_last_launch_coords)

    target_tid = None
    if allow_update:
        if is_aircraft and not explicit_from_to:
            for tid, t in active_targets.items():
                if t.get("type") == effective_key and not t.get("manual"):
                    target_tid = tid
                    break
        if not target_tid:
            target_tid = _find_target_to_update(reply_to_id, reply_quote, list(dst_coords), dst_key, effective_key, now_ts)

    orbit_r = (2.5 if is_over_point else 6.5) if is_orbiting else 0.0

    if target_tid and target_tid in active_targets:
        t = active_targets[target_tid]
        curr_pos = compute_current_pos(t, now_ts)
        trail = list(t.get("trail") or [])
        if curr_pos and (not trail or haversine_km(trail[-1], curr_pos) > 0.4):
            trail.append(curr_pos)

        if is_orbiting:
            t["from_coords"] = None
            t["anchor_start"] = False
        elif from_coords and haversine_km(from_coords, dst_coords) > 0.6:
            t["from_coords"] = list(from_coords)
            t["anchor_start"] = True
        else:
            t["from_coords"] = list(curr_pos)
            t["anchor_start"] = True

        if dst_coords and (not trail or haversine_km(trail[-1], dst_coords) > 0.4):
            trail.append(list(dst_coords))
        t["trail"] = trail[-10:]

        t["to_coords"] = list(dst_coords)
        t["to_key"] = dst_key
        t["to_name"] = dst_name
        t["type"] = effective_key
        t["name"] = t_cfg["name"]
        t["short"] = t_cfg["short"]
        t["speed"] = t_cfg["speed"] * VISUAL_SPEED_FACTOR
        t["ttl"] = t_cfg["ttl"]
        t["orbiting"] = is_orbiting
        t["orbit_radius_km"] = orbit_r
        t["orbit_speed_deg_s"] = 34.0 if is_orbiting else 0.0
        t["orbit_direction"] = float(t.get("orbit_direction") or 1.0)
        t["anim_style"] = "orbit" if is_orbiting else ("jet" if effective_key in ("jet_uav", "cruise_missile", "ballistic") else "cruise")
        t["count"] = count
        t["returning_to_base"] = False
        if altitude:
            t["alt"] = altitude
        if not is_orbiting and t.get("from_coords"):
            t["heading"] = calc_bearing(t["from_coords"], t["to_coords"])
        t["spawn_at"] = now_ts
        t["updated_at"] = now_ts
        t["lost_fix"] = False
        if tg_msg_id:
            _msg_to_target[tg_msg_id] = target_tid
        safe_print(f"[ЦІЛЬ ~] Оновлено: {t_cfg['name']} x{count} → {dst_name}")
        return target_tid

    num = _next_target_num
    _next_target_num += 1
    tid = f"t_{num}_{effective_key}_{int(now_ts)}"
    if not is_orbiting and not from_coords and is_aircraft:
        from_coords = list(MELITOPOL_BASE_COORDS)

    direction = -1.0 if (num % 2 == 0) else 1.0
    active_targets[tid] = {
        "id": tid,
        "num": num,
        "manual": False,
        "type": effective_key,
        "name": t_cfg["name"],
        "short": t_cfg["short"],
        "speed": t_cfg["speed"] * VISUAL_SPEED_FACTOR,
        "ttl": t_cfg["ttl"],
        "from_coords": None if (is_orbiting or not from_coords) else list(from_coords),
        "to_coords": list(dst_coords),
        "to_key": dst_key,
        "to_name": dst_name,
        "heading": calc_bearing(from_coords, dst_coords) if (from_coords and not is_orbiting) else 0,
        "anchor_start": bool(from_coords and not is_orbiting),
        "orbiting": is_orbiting,
        "orbit_radius_km": orbit_r,
        "orbit_speed_deg_s": 34.0 if is_orbiting else 0.0,
        "orbit_direction": direction,
        "orbit_phase_deg": float((num * 67) % 360),
        "wobble_amp_km": 0.9 if effective_key in ("shahed", "molniya", "fpv", "recon_uav") else 0.35,
        "anim_style": "orbit" if is_orbiting else ("jet" if effective_key in ("jet_uav", "cruise_missile", "ballistic") else "cruise"),
        "trail": [list(from_coords), list(dst_coords)] if (from_coords and not is_orbiting) else [list(dst_coords)],
        "count": count,
        "alt": altitude,
        "spawn_at": now_ts,
        "updated_at": now_ts,
        "lost_fix": False,
        "returning_to_base": False,
    }
    if tg_msg_id:
        _msg_to_target[tg_msg_id] = tid
    safe_print(f"[ЦІЛЬ +] Створено #{num}: {t_cfg['name']} x{count} → {dst_name}")
    return tid


def process_text_event(
    text: str,
    msg_ts: float | None = None,
    is_edit: bool = False,
    tg_msg_id: int | None = None,
    reply_to_id: int | None = None,
    reply_quote: str | None = None,
) -> None:
    global _last_launch_coords
    clean = (text or "").strip()
    if not clean:
        return

    with _state_lock:
        if is_duplicate_tg_message(tg_msg_id, clean, is_edit):
            return

    tag = "TG EDIT" if is_edit else "TG NEW"
    safe_print(f"[{tag}] id={tg_msg_id} reply={reply_to_id} quote={bool(reply_quote)}: {clean[:120].replace(chr(10), ' | ')}")

    now_ts = float(msg_ts or time.time())
    low = _norm_match(clean)

    global_threat = detect_threat(clean)
    has_explicit_threat = has_explicit_threat_word(clean)
    is_summary = bool(SUMMARY_RE.search(clean))
    is_aircraft_clear = bool(AIRCRAFT_CLEAR_RE.search(clean))
    is_launch_point = bool(LAUNCH_POINT_RE.search(low))
    is_orbiting = bool(ORBIT_RE.search(clean))
    is_interceptor_skip = bool(INTERCEPTOR_SKIP_RE.search(clean))
    is_kab_launch = bool(re.search(r"\bпуск\w*\s+каб\w*\b", low))

    counted_items = extract_counted_items(clean, global_threat)
    has_valid_locs = bool(counted_items) or bool(extract_locations(clean, global_threat))
    has_explicit_route = bool(FROM_TO_RE.search(clean))
    is_dismiss = (not has_explicit_route) and (bool(DISMISS_LINE_RE.search(low)) or bool(EXIT_REGION_RE.search(clean)))
    is_explosion_dismiss = (
        bool(re.search(r"\b(вибух\w*|взрыв\w*|прилит\w*|прильот\w*|прилет\w*)\b", low))
        and not has_explicit_route
        and len(clean) <= 45
    )

    with _state_lock:
        msg_id = f"m_{tg_msg_id}" if tg_msg_id else f"m_{int(now_ts * 1000)}"
        msg_obj = {
            "id": msg_id,
            "channel": "Очі Всюди",
            "channel_slug": "eyes_everywhere_ua",
            "text": clean[:600],
            "timestamp": int(now_ts),
            "time_str": ts_to_kyiv_str(now_ts, "%H:%M:%S"),
        }
        existing_idx = next((i for i, m in enumerate(recent_messages) if m.get("id") == msg_id), -1)
        if existing_idx >= 0:
            recent_messages[existing_idx] = msg_obj
        else:
            recent_messages.append(msg_obj)

        effective_global_threat = global_threat
        if not has_explicit_threat:
            parent_tid = _find_parent_target_by_reply(reply_to_id, reply_quote)
            if parent_tid and parent_tid in active_targets:
                parent_t = active_targets[parent_tid]
                if parent_t.get("type") in THREATS_DICT:
                    effective_global_threat = parent_t["type"]
            else:
                effective_global_threat = "jet_uav"

        if is_kab_launch:
            for tid, t in active_targets.items():
                if t.get("type") in ("su34", "su30", "su57", "aviation") and not t.get("returning_to_base"):
                    curr_pos = compute_current_pos(t, now_ts)
                    _last_launch_coords = list(curr_pos)
                    t["from_coords"] = list(curr_pos)
                    t["to_coords"] = list(MELITOPOL_BASE_COORDS)
                    t["to_key"] = "мелітополь"
                    t["to_name"] = "Мелітополь"
                    t["heading"] = calc_bearing(curr_pos, MELITOPOL_BASE_COORDS)
                    t["orbiting"] = False
                    t["anchor_start"] = True
                    t["returning_to_base"] = True
                    t["anim_style"] = "cruise"
                    t["spawn_at"] = now_ts
                    t["updated_at"] = now_ts
                    safe_print(f"[АВІА] {t.get('name')} повертається на Мелітополь після пуску КАБ")

        if is_interceptor_skip or NEWS_STOP_RE.search(clean):
            safe_print("[ПРОПУСК] Перехоплювач або новина — ціль не ставимо")
        elif is_aircraft_clear:
            cleared = 0
            for tid in [k for k, v in active_targets.items() if v.get("type") in AIRCRAFT_KEYS]:
                del active_targets[tid]
                cleared += 1
            _last_launch_coords = None
            safe_print(f"[СБРОС] Відбій авіації, прибрано бортів: {cleared}")
        elif is_explosion_dismiss:
            removed = 0
            parent_tid = _find_parent_target_by_reply(reply_to_id, reply_quote)
            if parent_tid and parent_tid in active_targets:
                del active_targets[parent_tid]
                removed += 1
            if removed == 0 and active_targets:
                ref_coords = None
                for prev_m in reversed(recent_messages[:-1]):
                    prev_locs = extract_locations(prev_m.get("text", ""), "jet_uav")
                    if prev_locs:
                        ref_coords = prev_locs[-1][1]
                        break
                candidates = []
                for tid, t in active_targets.items():
                    if t.get("manual"):
                        continue
                    age = max(0.0, now_ts - float(t.get("updated_at", 0)))
                    dist = haversine_km(t.get("to_coords"), ref_coords) if ref_coords else 0.0
                    candidates.append((age + (dist * 12.0 if ref_coords else 0.0), tid))
                candidates.sort()
                if candidates:
                    del active_targets[candidates[0][1]]
                    removed += 1
            safe_print(f"[ВИБУХ] Знято цілей: {removed}")
        elif is_dismiss and not has_valid_locs and not is_launch_point:
            removed = 0
            parent_tid = _find_parent_target_by_reply(reply_to_id, reply_quote)
            if parent_tid and parent_tid in active_targets:
                del active_targets[parent_tid]
                removed += 1
                safe_print(f"[ВІДБІЙ] Прибрано ціль по reply {reply_to_id}")
            if removed == 0 and active_targets:
                newest_tid = max(
                    active_targets.keys(),
                    key=lambda k: float(active_targets[k].get("updated_at", 0)),
                )
                if not active_targets[newest_tid].get("manual"):
                    del active_targets[newest_tid]
                    safe_print("[ВІДБІЙ] Прибрано останню ціль (не фіксується)")
        elif is_dismiss and has_valid_locs and not is_launch_point:
            locs = extract_locations(clean, effective_global_threat)
            removed = 0
            parent_tid = _find_parent_target_by_reply(reply_to_id, reply_quote)
            if parent_tid and parent_tid in active_targets:
                del active_targets[parent_tid]
                removed += 1
            for dst_key, _ in locs:
                for tid in [k for k, v in active_targets.items() if v.get("to_key") == dst_key]:
                    del active_targets[tid]
                    removed += 1
            safe_print(f"[ВІДБІЙ] Прибрано цілей за локацією: {removed}")
        elif len(counted_items) >= 2 or (is_edit and len(counted_items) >= 1 and not has_explicit_route):
            # Если это reply на предыдущий список целей — заменяем их, а не плодим дубли
            if reply_to_id and reply_to_id in _msg_to_targets:
                for old_tid in _msg_to_targets.pop(reply_to_id, []):
                    active_targets.pop(old_tid, None)
            elif reply_to_id and reply_to_id in _msg_to_target:
                old_tid = _msg_to_target.pop(reply_to_id, None)
                if old_tid:
                    active_targets.pop(old_tid, None)

            created_ids: list[str] = []
            for cnt, body in counted_items:
                line_threat = detect_threat(body) if has_explicit_threat_word(body) else effective_global_threat
                tid = _upsert_single_target(
                    line_text=body,
                    effective_key=line_threat,
                    now_ts=now_ts,
                    is_edit=False,
                    tg_msg_id=None,
                    reply_to_id=None,
                    reply_quote=None,
                    count=cnt,
                    allow_update=False,
                )
                if tid:
                    created_ids.append(tid)
            if tg_msg_id and created_ids:
                _msg_to_targets[tg_msg_id] = created_ids
            if is_summary:
                safe_print(f"[ЗВЕДЕННЯ] Оброблено пунктів: {len(counted_items)}")
        else:
            locs = extract_locations(clean, effective_global_threat)
            if not locs:
                safe_print(f"[NO LOC] Не знайдено локацію у: {clean[:80]}")
                parent_tid = _find_parent_target_by_reply(reply_to_id, reply_quote)
                if is_orbiting and parent_tid and parent_tid in active_targets:
                    active_targets[parent_tid]["orbiting"] = True
                    active_targets[parent_tid]["orbit_radius_km"] = 6.5
                    active_targets[parent_tid]["orbit_speed_deg_s"] = 34.0
                    active_targets[parent_tid]["from_coords"] = None
                    active_targets[parent_tid]["anchor_start"] = False
                    active_targets[parent_tid]["anim_style"] = "orbit"
                    active_targets[parent_tid]["updated_at"] = now_ts
            else:
                if (
                    not has_explicit_threat
                    and effective_global_threat not in AIRCRAFT_KEYS
                    and (TURN_UPDATE_RE.search(clean) or len(clean.split()) <= 3)
                    and active_targets
                    and effective_global_threat != "kab"
                ):
                    dst_key, dst_coords = locs[-1][0], list(locs[-1][1])
                    dst_name = fmt_loc_name(dst_key)
                    t = None
                    # 1. СТРОГО по reply_to_id / reply_quote
                    parent_tid = _find_parent_target_by_reply(reply_to_id, reply_quote)
                    if parent_tid and parent_tid in active_targets:
                        t = active_targets[parent_tid]
                    # 2. Фоллбек только если НЕ reply и того же типа
                    if t is None and not reply_to_id:
                        candidates = [
                            x for x in active_targets.values()
                            if not x.get("manual")
                            and x.get("type") == effective_global_threat
                            and (now_ts - float(x.get("updated_at", 0))) <= 300
                            and haversine_km(x.get("to_coords"), dst_coords) <= 30.0
                        ]
                        if candidates:
                            candidates.sort(key=lambda x: float(x.get("updated_at", 0)), reverse=True)
                            t = candidates[0]
                    if t is not None:
                        curr_pos = compute_current_pos(t, now_ts)
                        t["from_coords"] = list(curr_pos)
                        t["to_coords"] = list(dst_coords)
                        t["to_key"] = dst_key
                        t["to_name"] = dst_name
                        t["heading"] = calc_bearing(curr_pos, dst_coords)
                        t["orbiting"] = False
                        t["anchor_start"] = True
                        t["spawn_at"] = now_ts
                        t["updated_at"] = now_ts
                        if tg_msg_id:
                            _msg_to_target[tg_msg_id] = t["id"]
                        safe_print(f"[ПОВОРОТ] {t.get('name')} повернув на {dst_name}")
                        sync_firebase_async(force=True)
                        return

                cnt = counted_items[0][0] if len(counted_items) == 1 else 1
                _upsert_single_target(
                    line_text=clean,
                    effective_key=effective_global_threat,
                    now_ts=now_ts,
                    is_edit=is_edit,
                    tg_msg_id=tg_msg_id,
                    reply_to_id=reply_to_id,
                    reply_quote=reply_quote,
                    count=cnt,
                    allow_update=True,
                )

    sync_firebase_async(force=True)


# ================= HTTP-СЕРВЕР =================
class RadarHTTPHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self):
        self._send_json(200, {"ok": True})

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._send_json(200, {"ok": True, "status": "alive"})
            return
        if path == "/api/state":
            self._send_json(200, build_payload())
            return
        if path == "/api/locations":
            locs = sorted({fmt_loc_name(k) for k in LOCATIONS.keys()})
            self._send_json(200, {"locations": locs})
            return
        if path == "/api/tot":
            self._send_json(200, fetch_tot_geojson())
            return
        super().do_GET()

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            data = json.loads(body)
        except Exception:
            data = {}

        if path == "/api/create_target":
            target = create_manual_target(data)
            if not target:
                self._send_json(400, {"ok": False, "error": "Локацію не знайдено"})
                return
            self._send_json(200, {"ok": True, "target": target})
            return

        if path == "/api/clear_manual":
            with _state_lock:
                for tid in [k for k, v in active_targets.items() if v.get("manual")]:
                    del active_targets[tid]
            sync_firebase_async(force=True)
            self._send_json(200, {"ok": True})
            return

        self._send_json(404, {"ok": False, "error": "Not found"})

    def log_message(self, fmt, *args):
        return


def run_http_server() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", WEB_PORT), RadarHTTPHandler)
    safe_print(f"[HTTP] Сервер запущено на :{WEB_PORT} (health check /health увімкнено)")
    server.serve_forever()


async def cleanup_loop() -> None:
    last_sync = 0.0
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL_SEC)
        now = time.time()
        if now - last_sync >= SYNC_HEARTBEAT_SEC:
            sync_firebase_async()
            last_sync = now


async def main() -> None:
    load_state_from_disk()
    threading.Thread(target=_firebase_worker, daemon=True).start()
    threading.Thread(target=run_http_server, daemon=True).start()
    asyncio.create_task(cleanup_loop())

    if not API_ID or not API_HASH or not SESSION_STRING:
        safe_print("[TG] Не задано API_ID / API_HASH / SESSION_STRING — працюємо тільки в HTTP/Firebase режимі")
        while True:
            await asyncio.sleep(3600)

    client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)

    @client.on(events.NewMessage(chats=CHANNELS))
    async def on_new_message(event):
        text = event.raw_text or ""
        msg_ts = event.message.date.timestamp() if event.message.date else time.time()
        reply_to_id = event.message.reply_to_msg_id if event.message else None
        reply_quote = getattr(event.message.reply_to, "quote_text", None) if event.message and event.message.reply_to else None
        process_text_event(
            text=text,
            msg_ts=msg_ts,
            is_edit=False,
            tg_msg_id=event.message.id,
            reply_to_id=reply_to_id,
            reply_quote=reply_quote,
        )

    @client.on(events.MessageEdited(chats=CHANNELS))
    async def on_edit_message(event):
        text = event.raw_text or ""
        msg_ts = event.message.date.timestamp() if event.message.date else time.time()
        reply_to_id = event.message.reply_to_msg_id if event.message else None
        reply_quote = getattr(event.message.reply_to, "quote_text", None) if event.message and event.message.reply_to else None
        process_text_event(
            text=text,
            msg_ts=msg_ts,
            is_edit=True,
            tg_msg_id=event.message.id,
            reply_to_id=reply_to_id,
            reply_quote=reply_quote,
        )

    await client.start()
    safe_print(f"[TG] Слухаємо канали: {CHANNELS}")
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
