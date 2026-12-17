import asyncio
import hashlib
import json
import math
import os
import re
import threading
import time
from datetime import datetime, timezone, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import requests
from telethon import TelegramClient, events
from telethon.sessions import StringSession

try:
    from zoneinfo import ZoneInfo
    KYIV_TZ = ZoneInfo("Europe/Kyiv")
except Exception:
    KYIV_TZ = timezone(timedelta(hours=2))


def now_kyiv():
    return datetime.now(KYIV_TZ)


def ts_to_kyiv_str(ts_val, fmt="%H:%M:%S"):
    return datetime.fromtimestamp(float(ts_val), tz=KYIV_TZ).strftime(fmt)


def fmt_loc_name(name):
    n = str(name).strip()
    low = n.lower()
    if low == "вх":
        return "ВХ"
    if low == "нх":
        return "НХ"
    if low == "дд":
        return "ДД"
    if low == "зп":
        return "ЗП"
    return n.capitalize()


API_ID = int(os.environ.get('API_ID', 36990318))
API_HASH = os.environ.get('API_HASH', '8aad28920c384ec588a66bb9e11dfe89')
SESSION_STRING = os.environ.get('SESSION_STRING', '').strip()
FIREBASE_CRED_JSON = os.environ.get('FIREBASE_CRED_JSON', '').strip()

FIREBASE_URL = os.environ.get(
    'FIREBASE_URL',
    'https://pulse-of-the-sky-zaporizhzhia-default-rtdb.europe-west1.firebasedatabase.app'
)

CHANNELS = ['eyes_everywhere_ua']

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCATIONS_FILE = os.path.join(BASE_DIR, 'locations_zp.json')
STATE_FILE = os.path.join(BASE_DIR, 'radar_state.json')
WEB_PORT = int(os.environ.get('PORT', 8000))

ZP_CENTER = [47.8388, 35.1396]
MAX_ACTIVE_TARGETS = 40
MAX_FEED_ITEMS = 60
FEED_MAX_AGE_SEC = 3600
CLEANUP_INTERVAL_SEC = 4
POLL_INTERVAL_SEC = 3
MERGE_WINDOW_SEC = 360
MERGE_DISTANCE_KM = 14.0
VISUAL_SPEED_FACTOR = 1.0

SEED_LOCATIONS = {
    "запоріжжя": [47.8388, 35.1396], "зп": [47.8388, 35.1396], "центр": [47.8388, 35.1396],
    "вознесенівський": [47.8388, 35.1396], "фестивальна": [47.8385, 35.1380], "соборний": [47.8388, 35.1396],
    "маяковського": [47.8442, 35.1255], "райдуга": [47.8458, 35.1172], "троянди": [47.8260, 35.1180],
    "пушкіна": [47.8265, 35.1575], "парк перемоги": [47.8328, 35.1565], "славутич арена": [47.8575, 35.0985],
    "соцмісто": [47.8572, 35.1025], "металургів": [47.8585, 35.1055],
    "лівий берег": [47.8360, 35.1780],
    "ліве": [47.8825, 35.2050], "запоріжжя ліве": [47.8825, 35.2050], "запорожье левое": [47.8825, 35.2050],
    "дд": [47.8825, 35.2050],
    "скворцова": [47.8870, 35.1580],
    "правий берег": [47.8680, 35.0580], "праве": [47.8680, 35.0580],
    "дніпрельстан": [47.8735, 35.0760], "днепрострой": [47.8735, 35.0760],
    "зтз": [47.8885, 35.0725], "трансформаторний": [47.8885, 35.0725],
    "водосховище": [47.7650, 35.1350], "каховське водосховище": [47.7650, 35.1350],
    "річпорт": [47.8655, 35.0920], "річковий порт": [47.8655, 35.0920], "порт": [47.8655, 35.0920],
    "олександрівський": [47.8165, 35.1740], "малий ринок": [47.8140, 35.1680], "малий": [47.8140, 35.1680],
    "старе місто": [47.8130, 35.1740], "старий город": [47.8130, 35.1740],
    "анголенко": [47.8065, 35.1815], "дубовка": [47.8085, 35.1580], "дубовий гай": [47.8085, 35.1580],
    "бомбей": [47.8260, 35.1620], "заводи": [47.8760, 35.1720],
    "набережна": [47.8240, 35.1280], "автовокзал": [47.7955, 35.1820], "запоріжжя-1": [47.7915, 35.1840],
    "мостозагін": [47.8015, 35.1620], "мостозагон": [47.8015, 35.1620],
    "жданівський": [47.8280, 35.1050], "жданівка": [47.8280, 35.1050],
    "острів": [47.8180, 35.0820], "остров": [47.8180, 35.0820],
    "шевчік": [47.8445, 35.2140], "шевчик": [47.8445, 35.2140], "шевченківський": [47.8445, 35.2140],
    "1-й шевчік": [47.8410, 35.2050], "2-й шевчік": [47.8470, 35.2210],
    "3-й шевчік": [47.8540, 35.2360], "3-й шевчик": [47.8540, 35.2360],
    "зелений яр": [47.8360, 35.2320], "зелений": [47.8360, 35.2320],
    "дімітрова": [47.8560, 35.2220], "димитрова": [47.8560, 35.2220], "військбуд": [47.8380, 35.2680],
    "леваневського": [47.8320, 35.2450], "леваневський": [47.8320, 35.2450],
    "калантирівка": [47.8220, 35.2280], "мотор січ": [47.8250, 35.2050], "мокрянка": [47.8180, 35.2420],
    "космос": [47.7755, 35.1920], "комунарський": [47.7755, 35.1920],
    "дослідна станція": [47.7680, 35.2250], "дослідна": [47.7680, 35.2250],
    "ростуще": [47.7380, 35.2920],
    "піски": [47.7580, 35.1880], "південний": [47.7580, 35.1880], "гребний канал": [47.7620, 35.1680],
    "бабурка": [47.8480, 35.0480], "хортицький": [47.8480, 35.0480], "хортицький район": [47.8480, 35.0480],
    "село бабурка": [47.8260, 34.9920], "бабурка село": [47.8260, 34.9920],
    "кічкас": [47.8825, 35.1610], "павло-кічкас": [47.8825, 35.1610], "заводський": [47.8825, 35.1610],
    "промзона": [47.8750, 35.1650], "запоріжсталь": [47.8720, 35.1680],
    "бородінський": [47.8920, 35.0580], "бородок": [47.8920, 35.0580],
    "осипенківський": [47.8780, 35.0420], "осипок": [47.8780, 35.0420], "осіпок": [47.8780, 35.0420],
    "дніпровський": [47.8780, 35.0580],
    "великий луг": [47.9080, 35.0550], "великий": [47.9080, 35.0550],
    "кар'єри": [47.8920, 35.0180], "карʼєри": [47.8920, 35.0180],
    "дніпрогес": [47.8692, 35.0875], "гребля": [47.8692, 35.0875], "гес": [47.8692, 35.0875],
    "мости преображенського": [47.8152, 35.1068], "вантовий міст": [47.8315, 35.0985], "вантовий": [47.8315, 35.0985],
    "арочний міст": [47.8468, 35.0685], "арочний": [47.8468, 35.0685],
    "арковий": [47.8468, 35.0685], "арковий міст": [47.8468, 35.0685],
    "мости": [47.8315, 35.0985], "міст": [47.8315, 35.0985],
    "верхня хортиця": [47.8320, 35.0520], "вх": [47.8320, 35.0520],
    "нижня хортиця": [47.7680, 35.0720], "нх": [47.7680, 35.0720],
    "хортиця": [47.8180, 35.0820],
    "аеропорт": [47.8669, 35.3156], "летовище": [47.8669, 35.3156], "мокре": [47.8669, 35.3156], "левада": [47.8580, 35.2950],
    "цирк": [47.8285, 35.1490],

    "нове запоріжжя": [47.8260, 34.9380], "новое запорожье": [47.8260, 34.9380],
    "червонодніпровка": [47.6030, 35.0120], "красноднепровка": [47.6030, 35.0120],
    "лежине": [47.7215, 35.2545], "лещине": [47.7215, 35.2545], "листівка": [47.7215, 35.2545],
    "малишівка": [47.9280, 35.0120], "малышивка": [47.9280, 35.0120],
    "наталівка": [47.8325, 35.3490], "черепівське": [47.8120, 35.3650],
    "балабине": [47.7445, 35.2210], "кушугум": [47.6750, 35.2120], "малокатеринівка": [47.6580, 35.2420],
    "комишуваха": [47.7194, 35.5247], "кмишуваха": [47.7194, 35.5247],
    "сторчове": [48.0500, 35.8453],
    "новоіванівка": [47.7967, 35.6417],
    "зеленопілля": [47.8820, 34.8650],
    "новоолександрівка": [47.7520, 35.3490], "григорівка": [47.6940, 35.3514],
    "веселянка": [47.6720, 35.3680], "юльївка": [47.6480, 35.4210], "зарічне": [47.6840, 35.4250],
    "магдалинівка": [47.6580, 35.4280], "новотаврійське": [47.7580, 35.5120], "запасне": [47.6950, 35.4750],
    "таврійське": [47.6580, 35.5340], "кирпотине": [47.6850, 35.5420], "новооленівка": [47.7480, 35.5250],
    "степне": [47.7950, 35.3080], "розумівка": [47.7520, 35.1340], "біленьке": [47.6210, 35.0420],
    "лисогірка": [47.6650, 35.1050], "канівське": [47.6980, 35.0850], "мар'ївка": [47.6890, 35.0350],
    "смоляне": [47.7680, 34.9650],
    "сонячне": [47.8820, 35.0080], "новослобідка": [47.8550, 34.9920], "долинське": [47.8150, 34.9650],
    "новий світ": [47.8050, 34.9480], "високогірне": [47.7850, 34.9850],
    "широке": [47.9120, 34.9450], "відрадне": [47.9450, 35.0580], "августинівка": [48.0320, 35.0480],
    "володимирівське": [47.9320, 35.1250], "володимирівка": [47.9320, 35.1250],
    "вільноуланівське": [47.9420, 35.3180],
    "лукашеве": [47.9580, 34.9620], "петропіль": [47.9680, 34.9150], "новопетрівка": [48.0550, 35.0020],
    "дніпрові хвилі": [48.0380, 35.0250], "дніпрові-хвилі": [48.0380, 35.0250],
    "федорівка": [48.0620, 35.0950], "веселе запорізьке": [47.9880, 34.9520], "ручаївка": [47.8950, 34.8850],
    "миколай-поле": [48.0680, 34.9180], "миколай поле": [48.0680, 34.9180],
    "адріанівка": [47.9050, 35.6250], "миролюбівка": [47.8750, 35.6650], "яковлеве": [47.6280, 35.3150],
    "гасанівка": [48.0450, 36.1250], "козаче": [47.9950, 35.1850], "тепличне": [47.7920, 35.2380],
    "семененкове": [47.9580, 35.4950], "вирва": [47.9120, 35.2950], "солоне": [48.0950, 34.8650],
    "скелювате": [47.8520, 34.9150], "трудолюбівка": [48.0850, 35.2650], "півколо": [47.7850, 35.1450],

    "вільнянськ": [47.9430, 35.4320], "матвіївка": [47.8860, 35.3240], "українка": [47.8950, 35.3650],
    "спасівка": [47.9180, 35.4750], "вільноандріївка": [47.9720, 35.1650], "соколівка": [48.0050, 35.2250],
    "михайлівка": [47.9540, 35.2580], "петро-михайлівка": [48.0340, 35.2350], "гнаровське": [48.0250, 35.2850],
    "люцерна": [47.9120, 35.3720], "богатирівка": [47.9210, 35.3350], "бакарівка": [47.9210, 35.3350],
    "бекарівка": [47.9210, 35.3350], "привільне": [47.9880, 35.4250], "високе": [47.8680, 35.5120],
    "михайло-лукашеве": [47.9580, 35.5920], "антонівка": [47.9820, 35.6850], "максимівка": [48.0250, 35.6250],
    "любомирівка": [47.9250, 35.5650], "новогупалівка": [48.0350, 35.4450], "новософіївка": [47.8850, 35.5450],
    "дружелюбівка": [47.8950, 35.4850], "кам'яне": [47.8650, 35.4450], "терсянка": [47.8850, 35.8150],
    "різдвянка": [47.8420, 35.8550], "новомиколаївка": [47.9760, 35.9080], "тернувате": [47.8280, 36.1280],
    "любицьке": [47.8680, 35.9820], "барвінівка": [47.8120, 35.9620], "стовбине": [48.0250, 35.8350],
    "підгородне": [48.0150, 35.9650], "підгірне": [47.9228, 35.7580], "калинівка": [47.9650, 35.7420],
    "оленівка": [47.7480, 35.5250], "васильківське": [47.9420, 35.8450],
    "новофедорівка": [47.7280, 35.9520], "новомихайлівка": [47.6280, 35.9850],

    "степногірськ": [47.5892, 35.3611], "приморське": [47.6190, 35.2910], "річне": [47.6380, 35.2750],
    "кам'янське": [47.5410, 35.3730], "лобкове": [47.5250, 35.4380], "п'ятихатки": [47.5080, 35.4680],
    "малі щербаки": [47.5380, 35.5450], "щербаки": [47.5420, 35.5720], "степове": [47.5450, 35.4850],
    "лук'янівське": [47.5950, 35.4350], "павлівка": [47.6120, 35.4820], "новояковлівка": [47.6380, 35.4950],
    "василівка": [47.4367, 35.2800], "скельки": [47.4460, 35.1820], "зелений гай": [47.4150, 35.3550],
    "дніпрорудне": [47.3766, 34.9781], "дніпрорудний": [47.3766, 34.9781],
    "мала білозерка": [47.2480, 34.9180], "велика білозерка": [47.2680, 34.7120],
    "енергодар": [47.4989, 34.6558], "заес": [47.5080, 34.5850], "дніпровка": [47.4280, 34.6120],
    "кам'янка-дніпровська": [47.4850, 34.4150], "водяне": [47.4820, 34.5020], "благовіщенка": [47.4480, 34.8120],
    "велика знам'янка": [47.4320, 34.3350],

    "оріхів": [47.5667, 35.7833], "преображенка": [47.5890, 35.8020], "мала токмачка": [47.5350, 35.8920],
    "новоданилівка": [47.5180, 35.8050], "роботине": [47.4480, 35.8380], "вербове": [47.4350, 35.9750],
    "новоандріївка": [47.5480, 35.7020], "нестерянка": [47.4880, 35.6720], "копані": [47.4520, 35.7350],
    "білогір'я": [47.5280, 35.9920], "чарівне": [47.5520, 36.0820], "мирне": [47.5080, 36.0580],
    "омельник": [47.6380, 35.8220], "єгорівка": [47.6680, 35.8650], "новоселівка": [47.6980, 35.9120],
    "гуляйполе": [47.6610, 36.2650], "залізничне": [47.6480, 36.1650], "долинка": [47.6850, 36.0680],
    "верхня терса": [47.7280, 36.0850], "цвіткове": [47.7320, 36.1480], "воздвижівка": [47.7480, 36.2150],
    "успенівка": [47.7880, 36.3850], "малинівка": [47.6750, 36.4720], "темирівка": [47.8280, 36.5650],
    "перетин трьох областей": [47.8280, 36.6450], "пересечение трех областей": [47.8280, 36.6450],
    "стык трех областей": [47.8280, 36.6450],
    "північний перетин з дніпропетровщиною": [48.0950, 35.4200],
    "перетин з дніпропетровщиною": [48.0950, 35.4200],
    "північний перетин": [48.0950, 35.4200],
    "пологи": [47.4760, 36.2540], "інженерне": [47.4950, 36.1520], "воскресенка": [47.4680, 36.3650],
    "більмак": [47.3580, 36.6480], "кам'янка": [47.3580, 36.6480], "розівка": [47.3880, 37.0650],
    "андріївка": [47.0950, 36.5850], "тот андріївку": [47.0950, 36.5850],

    "токмак": [47.2478, 35.7022], "молочанськ": [47.2060, 35.5950], "чернігівка": [47.1880, 36.2050],
    "веселе": [47.0150, 34.9150], "мелітополь": [46.8489, 35.3653], "якимівка": [46.6980, 35.1580],
    "кирилівка": [46.3760, 35.3680], "приазовське": [46.7380, 35.6350],
    "бердянськ": [46.7556, 36.7889], "приморськ": [46.7250, 36.3530],

    "донецьк": [48.0150, 37.8020], "донецк": [48.0150, 37.8020],
    "донеччина": [48.0500, 37.5500], "донецька область": [48.0500, 37.5500],
    "херсонщина": [47.2500, 34.4500], "херсонська область": [47.2500, 34.4500],
    "дніпропетровщина": [48.1200, 35.4500], "дніпропетровська область": [48.1200, 35.4500],
    "нікополь": [47.5710, 34.3960], "марганець": [47.6450, 34.6250], "томаківка": [47.8180, 34.7450],
    "дніпро": [48.4647, 35.0462], "синельникове": [48.3180, 35.5120], "покровське": [47.9820, 36.2350],

    "північ": [48.1200, 35.1800], "південь": [47.3200, 35.2500],
    "схід": [47.8400, 35.8800], "захід": [47.8000, 34.4800]
}

BRIDGES_DB = {
    "dniproges": {"name": "Гребля ДніпроГЕС", "coords": [47.8692, 35.0875], "keywords": ["дніпрогес", "гребл", "плотин", "гес"]},
    "preobrazhensky": {"name": "Міст Преображенського", "coords": [47.8152, 35.1068], "keywords": ["преображенськ", "міст на космос", "міст на хортиц"]},
    "arochny": {"name": "Арочний міст", "coords": [47.8468, 35.0685], "keywords": ["арочн", "арков", "старий дніпро", "міст на бабурк"]},
    "vantovy": {"name": "Вантовий міст", "coords": [47.8315, 35.0985], "keywords": ["вантов", "новий міст", "нові мости"]}
}

BRIDGE_CLOSE_WORDS = ["перекрит", "закрит", "рух зупинено", "немає проїзду", "обмежено рух", "перекрили", "закрили"]
BRIDGE_OPEN_WORDS = ["відкрит", "відкрили", "відновлено", "відновили", "проїзд вільний", "знято перекриття"]

THREATS_DICT = {
    "shahed": {"name": "Шахед", "short": "Шахед", "speed": 195, "alt": "400–1200 м", "ttl": 360, "keywords": ["шахед", "герань", "мопед", "балалайка", "shahed", "звич", "звичай"]},
    "unknown_uav": {"name": "Невідомий БпЛА", "short": "БпЛА", "speed": 175, "alt": "500–1500 м", "ttl": 300, "keywords": ["невідомий бпла", "бпла", "дрон"]},
    "banderol": {"name": "Бандероль", "short": "Бандероль", "speed": 260, "alt": "300–900 м", "ttl": 240, "keywords": ["бандерол"]},
    "recon_uav": {"name": "Розвідувальний БпЛА", "short": "Розвідник", "speed": 125, "alt": "2500–4500 м", "ttl": 420, "keywords": ["розвід", "орлан", "зала", "zala", "supercam", "суперкам", "мерлін", "крило"]},
    "molniya": {"name": "БпЛА Молнія", "short": "Молнія", "speed": 135, "alt": "150–500 м", "ttl": 240, "keywords": ["молні", "блискавк"]},
    "lancet": {"name": "Ланцет", "short": "Ланцет", "speed": 125, "alt": "100–400 м", "ttl": 210, "keywords": ["ланцет", "lancet"]},
    "fpv": {"name": "FPV-дрон", "short": "FPV", "speed": 110, "alt": "30–180 м", "ttl": 180, "keywords": ["fpv", "фпв", "камікадзе", "коптер"]},
    "jet_uav": {"name": "Реактивний БпЛА", "short": "Реактив", "speed": 650, "alt": "1500–5000 м", "ttl": 240, "keywords": ["реактив", "реактивиа", "герань-3", "швидкісний бпла"]},
    "su34": {"name": "Су-34", "short": "Су-34", "speed": 1150, "alt": "7000–10000 м", "ttl": 240, "keywords": ["су-34", "су34", "su-34"]},
    "su35": {"name": "Су-35", "short": "Су-35", "speed": 1350, "alt": "8000–11000 м", "ttl": 240, "keywords": ["су-35", "су35", "su-35"]},
    "su30": {"name": "Су-30", "short": "Су-30", "speed": 1250, "alt": "7500–10500 м", "ttl": 240, "keywords": ["су-30", "су30", "su-30"]},
    "su57": {"name": "Су-57", "short": "Су-57", "speed": 1450, "alt": "9000–12000 м", "ttl": 240, "keywords": ["су-57", "су57", "su-57"]},
    "aviation": {"name": "Авіація", "short": "Авіація", "speed": 1150, "alt": "7000–10000 м", "ttl": 240, "keywords": ["сучк", "борт", "тактична авіація", "винищувач", "авіаці"]},
    "kab": {"name": "КАБ", "short": "КАБ", "speed": 850, "alt": "3000–6000 м", "ttl": 600, "keywords": ["каб", "уаб", "фаб", "умпк"]},
    "cruise_missile": {"name": "Ракета", "short": "Ракета", "speed": 850, "alt": "50–300 м", "ttl": 150, "keywords": ["крилата", "х-101", "х-59", "х-69", "калібр", "іскандер-к", "ракет"]},
    "ballistic": {"name": "Балістика", "short": "Балістика", "speed": 3200, "alt": "15–45 км", "ttl": 120, "keywords": ["балістик", "іскандер-м", "с-300", "с-400", "кинджал"]},
    "mlrs": {"name": "РСЗВ", "short": "РСЗВ", "speed": 1500, "alt": "2–8 км", "ttl": 120, "keywords": ["рсзв", "град", "смерч", "ураган", "торнадо"]},
    "artillery": {"name": "Артилерія", "short": "Арта", "speed": 1200, "alt": "1–4 км", "ttl": 120, "keywords": ["арта", "артилері", "обстріл", "ствольна"]}
}

LOST_FIX_WORDS = ["без фіксац", "не фіксац", "не фіксу", "не фиксиру", "втрата фіксац", "зник з радар", "локаційно"]
DISMISS_WORDS = [
    "впало", "впали", "впав", "приліт", "прильоти", "вибух", "мінус",
    "збито", "збили", "зник", "ліквідовано", "відбій", "чисто", "бездіє", "знижує",
    "більше не фіксу", "закінчились", "закінчилися", "немає"
]
ORBIT_WORDS = ["кружля", "крутит", "круги", "барражу", "висить", "завис", "маневр", "розвідує"]
RETURN_WORDS = ["відворот", "відвертає", "назад", "на аеродром", "до моря"]
NEW_TARGET_WORDS = [
    "новий", "нова", "нове", "нові", "ще ", "другий", "третій", "четвертий", "+1", "+2", "+3",
    "з'явився", "зʼявився", "з'явилася", "зʼявилася", "з'явилися", "зʼявилися",
    "появился", "появилась", "появились", "фіксується", "фіксуються", "виліз", "вилаз"
]

NEWS_AFTERMATH_PATTERNS = [
    r'\bворог\s+атакував\b',
    r'\bпоранено\b',
    r'\bзагиблих\b',
    r'\bпошкоджень\s+зазнав\b',
    r'\bжитловий\s+будинок\b',
    r'\bнаслідки\s+атаки\b',
    r'\bє\s+мінусарі\b',
    r'\bтільки\s+запоріжжя\s+рідне\b'
]

COMPASS_DIRECTIONS = {
    "північний схід": 45, "пн-сх": 45,
    "південний схід": 135, "пд-сх": 135,
    "південний захід": 225, "пд-зх": 225,
    "північний захід": 315, "пн-зх": 315,
    "північ": 0, "пн": 0,
    "схід": 90, "сх": 90,
    "південь": 180, "пд": 180,
    "захід": 270, "зх": 270
}


def safe_print(msg):
    try:
        print(str(msg).encode('utf-8', errors='replace').decode('utf-8'), flush=True)
    except Exception:
        print(str(msg).encode('ascii', errors='replace').decode('ascii'), flush=True)


_fb_db_ref = None
if FIREBASE_CRED_JSON:
    try:
        import firebase_admin
        from firebase_admin import credentials, db
        cred_dict = json.loads(FIREBASE_CRED_JSON)
        cred = credentials.Certificate(cred_dict)
        if not firebase_admin._apps:
            firebase_admin.initialize_app(cred, {'databaseURL': FIREBASE_URL})
        _fb_db_ref = db.reference('/radar')
        safe_print("[FIREBASE] Підключено через Service Account")
    except Exception as e:
        safe_print(f"[FIREBASE] Admin SDK помилка: {e}")


def load_locations():
    merged = {}
    if os.path.exists(LOCATIONS_FILE):
        try:
            with open(LOCATIONS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        key = str(k).strip().lower()
                        if len(key) >= 2 and isinstance(v, list) and len(v) == 2:
                            merged[key] = [float(v[0]), float(v[1])]
        except Exception:
            pass
    for k, v in SEED_LOCATIONS.items():
        merged[k] = [float(v[0]), float(v[1])]
    try:
        with open(LOCATIONS_FILE, 'w', encoding='utf-8') as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return merged


LOCATIONS = load_locations()
active_targets = {}
active_bridges = {}
msg_to_targets = {}
msg_text_hashes = {}
recent_messages = []
tg_msg_cache = {}
last_known_threat = None
last_known_locs = []
target_counter = 0
_state_lock = threading.Lock()
_http_session = requests.Session()
_last_pushed_hash = ""
_tot_cache = {"ts": 0, "geojson": None}


def fetch_deepstate_tot():
    now = time.time()
    if _tot_cache["geojson"] and (now - _tot_cache["ts"]) < 1800:
        return _tot_cache["geojson"]
    try:
        r = _http_session.get(
            "https://deepstatemap.live/api/history/last",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=4
        )
        if r.status_code == 200:
            data = r.json()
            raw_map = data.get("map") if isinstance(data, dict) else None
            if raw_map and isinstance(raw_map, dict) and raw_map.get("features"):
                occupied = []
                for feat in raw_map["features"]:
                    props = feat.get("properties") or {}
                    name = str(props.get("name", "")).lower()
                    fill = str(props.get("fill", "")).lower()
                    if any(k in name for k in ["окуп", "occupied", "ордло", "крим"]) or "#a52a2a" in fill or "#ff" in fill or "#d32" in fill or "#b71" in fill:
                        occupied.append(feat)
                if occupied:
                    res = {"type": "FeatureCollection", "features": occupied}
                    _tot_cache["ts"] = now
                    _tot_cache["geojson"] = res
                    return res
    except Exception:
        pass
    return None


def next_target_num():
    global target_counter
    used = {t.get("num") for t in active_targets.values() if not t.get("lost_fix")}
    for n in range(1, 50):
        if n not in used:
            return n
    target_counter += 1
    return target_counter


def haversine_km(c1, c2):
    if not c1 or not c2 or len(c1) != 2 or len(c2) != 2:
        return 9999.0
    lat1, lon1 = math.radians(c1[0]), math.radians(c1[1])
    lat2, lon2 = math.radians(c2[0]), math.radians(c2[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def calc_bearing(c1, c2):
    if not c1 or not c2:
        return 0
    lat1, lon1 = math.radians(c1[0]), math.radians(c1[1])
    lat2, lon2 = math.radians(c2[0]), math.radians(c2[1])
    dlon = lon2 - lon1
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return int(round((math.degrees(math.atan2(y, x)) + 360) % 360))


def project_point(start_coords, bearing_deg, distance_km):
    R = 6371.0
    br = math.radians(bearing_deg)
    lat1 = math.radians(start_coords[0])
    lon1 = math.radians(start_coords[1])
    lat2 = math.asin(
        math.sin(lat1) * math.cos(distance_km / R) +
        math.cos(lat1) * math.sin(distance_km / R) * math.cos(br)
    )
    lon2 = lon1 + math.atan2(
        math.sin(br) * math.sin(distance_km / R) * math.cos(lat1),
        math.cos(distance_km / R) - math.sin(lat1) * math.sin(lat2)
    )
    return [round(math.degrees(lat2), 5), round(math.degrees(lon2), 5)]


def build_stem_patterns():
    patterns = []
    for name in sorted(LOCATIONS.keys(), key=len, reverse=True):
        if " " in name or "-" in name:
            parts = re.split(r'[\s-]+', name)
            sep = r'[\s-]+'
            if len(parts[-1]) >= 5 and parts[-1][-1] in "аяеоіуй":
                last_stem = parts[-1][:-1]
                prefix = sep.join(re.escape(p) for p in parts[:-1])
                pat = re.compile(r'(?<!\w)' + prefix + sep + re.escape(last_stem) + r'(?:а|у|ю|і|ою|ею|ом|ем|ого|ому|им|и|ів|ї)?(?!\w)')
            else:
                pat = re.compile(r'(?<!\w)' + sep.join(re.escape(p) for p in parts) + r'(?!\w)')
        elif len(name) >= 5 and name[-1] in "аяеоіуй":
            stem = name[:-1]
            pat = re.compile(r'(?<!\w)' + re.escape(stem) + r'(?:а|у|ю|і|ою|ею|ом|ем|ого|ому|им|и|ів|ї|ь)?(?!\w)')
        else:
            pat = re.compile(r'(?<!\w)' + re.escape(name) + r'(?:а|у|і|ом|ем)?(?!\w)')
        patterns.append((name, pat))
    return patterns


STEM_PATTERNS = build_stem_patterns()


def extract_altitude(text):
    low = text.lower()
    m_pair = re.search(r'висот[аиу]?\s*(\d{3,5})\s*(?:та|і|-|–)\s*(\d{3,5})', low)
    if m_pair:
        return f"{m_pair.group(1)}–{m_pair.group(2)} м"
    m_alt = re.search(r'висот[аиу]?\s*(\d{3,5})\s*(?:м|метрів)?', low)
    if m_alt:
        return f"{m_alt.group(1)} м"
    m_meters = re.search(r'\b(\d{3,5})\s*(?:метрів|метра|м)\b', low)
    if m_meters:
        return f"{m_meters.group(1)} м"
    return None


def extract_locations_and_count(text):
    lat_to_cyr = str.maketrans("ioaecpx", "іоаесрх")
    norm = text.lower().translate(lat_to_cyr).replace("/", " / ").replace("’", "'")

    if norm.strip().endswith(":") or re.match(r'^\s*по\s+[а-яіїєґ\'-]+', norm):
        return [], 1

    if norm.startswith("додатково з області") or norm.startswith("по області"):
        return [], 1

    if re.search(r'\b(?:загалом|всього)\b', norm) or re.search(r'област[іь]\s*/\s*міст', norm):
        return [], 1

    norm_no_alt = re.sub(r'висот[аиу]?\s*\d{3,5}(?:\s*(?:та|і|-|–)\s*\d{3,5})?\s*(?:метрів|метра|м)?', ' ', norm)
    norm_no_alt = re.sub(r'\b\d{3,5}\s*(?:метрів|метра|м)\b', ' ', norm_no_alt)

    found = []
    for loc_name, pat in STEM_PATTERNS:
        coords = LOCATIONS.get(loc_name)
        if not coords:
            continue
        for m in pat.finditer(norm_no_alt):
            found.append((m.start(), m.end() - m.start(), loc_name, coords))

    found.sort(key=lambda x: (x[0], -x[1]))
    clean_locs = []
    occupied_spans = []
    for start, length, name, coords in found:
        end = start + length
        if any(not (end <= s or start >= e) for s, e in occupied_spans):
            continue
        occupied_spans.append((start, end))
        if not clean_locs or clean_locs[-1][0] != name:
            clean_locs.append((name, coords))

    loc_names_set = {n for n, _ in clean_locs}
    if "андріївка" in loc_names_set and (loc_names_set & {"вх", "верхня хортиця", "соколівка", "вільнянськ", "матвіївка", "августинівка"}):
        va_coords = LOCATIONS.get("вільноандріївка", [47.9720, 35.1650])
        clean_locs = [("вільноандріївка", va_coords) if n == "андріївка" else (n, c) for n, c in clean_locs]

    m_after_loc = re.search(r'\b[а-яіїєґ\'-]{3,20}\s+(\d{1,2})\b', norm_no_alt)
    m_grp = re.search(r'(?<!\w)(\d{1,2})\s*(?:х|x|\*|шт|реактив|каб|шахед|бпла|дрон|суч|борт|ракет|звичай)', norm_no_alt)
    m_lead = re.match(r'^\s*(\d{1,2})\b', norm_no_alt)

    if m_after_loc and not m_grp and not m_lead:
        count = int(m_after_loc.group(1))
    elif m_grp:
        count = int(m_grp.group(1))
    elif m_lead:
        count = int(m_lead.group(1))
    else:
        count = 1

    return clean_locs, max(1, min(count, 50))


def detect_threat(text):
    low = text.lower()
    if re.search(r'\b[а-яіїєґ\'-]{3,20}\s+[2-9]\b', low) and not re.search(r'\b(шахед|бпла|каб|ракет|балістик|fpv|молні|розвід)\w*', low):
        return "jet_uav"

    priority_order = [
        "jet_uav", "shahed", "banderol", "recon_uav", "molniya", "lancet", "fpv",
        "su34", "su35", "su30", "su57", "aviation", "kab", "ballistic", "cruise_missile",
        "mlrs", "artillery", "unknown_uav"
    ]
    for t_key in priority_order:
        cfg = THREATS_DICT[t_key]
        if any(kw in low for kw in cfg["keywords"]):
            return t_key
    return None


def check_bridge_alerts(text_low, now_ts):
    clauses = re.split(r'[,.;!\n]+', text_low)
    for clause in clauses:
        is_closed = any(w in clause for w in BRIDGE_CLOSE_WORDS)
        is_opened = any(w in clause for w in BRIDGE_OPEN_WORDS)
        if not (is_closed or is_opened):
            continue
        if ("усім мост" in clause or "всім мост" in clause or "усі мост" in clause) and is_opened:
            for bid in ["preobrazhensky", "arochny", "vantovy"]:
                active_bridges.pop(bid, None)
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
                        "updated_str": now_kyiv().strftime("%H:%M")
                    }
                elif is_opened:
                    active_bridges.pop(b_id, None)


def split_blocks(text):
    new_lines = []
    for line in text.strip().splitlines():
        if re.search(r'звич\w*\s*\+\s*реактив', line, re.IGNORECASE):
            base = re.sub(r'звич\w*\s*\+\s*реактив\w*', '', line, flags=re.IGNORECASE).strip()
            new_lines.append(f"{base} звич")
            new_lines.append(f"{base} реактив")
        else:
            new_lines.append(line)
    text = "\n".join(new_lines)

    expanded = re.sub(
        r'(?<=[а-яіїєґa-z0-9])\s+(?=\b\d{1,2}\s+(?!метр|м\b|км|год|хв|-й\b)[а-яіїєґa-z])',
        '\n',
        text.strip(),
        flags=re.IGNORECASE
    )
    expanded = re.sub(
        r'(?<=[а-яіїєґa-z0-9])\s+(?=(?:один|одна|одне|два|дві|три|чотири|п\'ять|реактив\w*|шахед\w*|бпла|каб\w*|ракет\w*|молні\w*|fpv)\b)',
        '\n',
        expanded,
        flags=re.IGNORECASE
    )
    parts = [p.strip(" ,.-—•⚡⚠") for p in re.split(r'\n+|\s{2,}', expanded) if p.strip(" ,.-—•⚡⚠")]
    return parts if parts else [text.strip()]


def add_message_to_history(msg_id, reply_id, text, channel_title, channel_slug, msg_ts=None):
    cache_key = f"{channel_slug}_{msg_id}"
    tg_msg_cache[cache_key] = {"text": text, "reply_id": reply_id, "slug": channel_slug}
    if len(tg_msg_cache) > 600:
        for k in list(tg_msg_cache.keys())[:-600]:
            tg_msg_cache.pop(k, None)

    now_ts = int(time.time())
    ts_val = int(msg_ts) if msg_ts else now_ts
    time_label = ts_to_kyiv_str(ts_val, "%H:%M:%S")

    fresh = [m for m in recent_messages if (now_ts - int(m.get("timestamp", 0))) <= FEED_MAX_AGE_SEC]
    for item in fresh:
        if item.get("msg_id") == cache_key:
            item["text"] = text[:600]
            item["time_str"] = time_label
            recent_messages[:] = fresh[-MAX_FEED_ITEMS:]
            return

    fresh.append({
        "id": f"msg_{cache_key}_{ts_val}",
        "msg_id": cache_key,
        "channel": channel_title,
        "channel_slug": channel_slug,
        "text": text[:600],
        "timestamp": ts_val,
        "time_str": time_label
    })
    fresh.sort(key=lambda x: x["timestamp"])
    recent_messages[:] = fresh[-MAX_FEED_ITEMS:]


def build_payload():
    with _state_lock:
        now = time.time()
        expired = [tid for tid, t in active_targets.items() if now - t["updated_at"] > t.get("ttl", 300)]
        for tid in expired:
            del active_targets[tid]
        expired_br = [bid for bid, b in active_bridges.items() if now - b["updated_at"] > 14400]
        for bid in expired_br:
            del active_bridges[bid]

        visible_targets = [t for t in active_targets.values() if not t.get("lost_fix")]
        if len(visible_targets) > MAX_ACTIVE_TARGETS:
            visible_targets = sorted(visible_targets, key=lambda x: x["updated_at"])[-MAX_ACTIVE_TARGETS:]

        recent_messages[:] = [m for m in recent_messages if (int(now) - int(m.get("timestamp", 0))) <= FEED_MAX_AGE_SEC]
        return {
            "updated": now_kyiv().strftime("%H:%M:%S"),
            "server_ts": now,
            "targets": visible_targets,
            "bridges": list(active_bridges.values()),
            "messages": list(reversed(recent_messages))
        }


def sync_firebase(payload, force=False):
    global _last_pushed_hash
    if not FIREBASE_URL:
        return
    sig_data = {
        "targets": payload.get("targets"),
        "bridges": payload.get("bridges"),
        "messages_count": len(payload.get("messages", [])),
        "last_msg_id": payload["messages"][0]["id"] if payload.get("messages") else ""
    }
    cur_hash = hashlib.md5(json.dumps(sig_data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    if not force and cur_hash == _last_pushed_hash:
        return
    _last_pushed_hash = cur_hash

    if _fb_db_ref is not None:
        try:
            _fb_db_ref.set(payload)
            return
        except Exception as e:
            safe_print(f"[FIREBASE ADMIN ERR] {e}")

    try:
        resp = _http_session.put(f"{FIREBASE_URL}/radar.json", json=payload, timeout=2.5)
        if resp.status_code >= 400:
            safe_print(f"[FIREBASE HTTP {resp.status_code}] {resp.text[:120]}")
    except Exception as e:
        safe_print(f"[FIREBASE PUT ERR] {e}")


def save_state(push_cloud=True, force=False):
    payload = build_payload()
    try:
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    if push_cloud:
        sync_firebase(payload, force=force)
    return payload


def resolve_reply_chain(reply_id, channel_slug):
    visited = set()
    cur_id = reply_id
    found_tids, found_threat, chain_locs = [], None, []
    while cur_id and cur_id not in visited and len(visited) < 12:
        visited.add(cur_id)
        ckey = f"{channel_slug}_{cur_id}"
        if not found_tids and ckey in msg_to_targets:
            valid = [tid for tid in msg_to_targets[ckey] if tid in active_targets]
            if valid:
                found_tids = valid
                found_threat = active_targets[valid[0]].get("type")
                if not chain_locs:
                    td = active_targets[valid[0]]
                    if td.get("to_name") and td.get("to_coords"):
                        chain_locs = [(td["to_name"], td["to_coords"])]
        cached = tg_msg_cache.get(ckey)
        if cached:
            c_text = cached.get("text", "")
            if not found_threat:
                found_threat = detect_threat(c_text)
            if not chain_locs:
                extracted, _ = extract_locations_and_count(c_text)
                if extracted:
                    chain_locs = extracted
            cur_id = cached.get("reply_id")
        else:
            break
    return found_tids, found_threat, chain_locs


def predict_target_pos(td, now_ts):
    start_pt = td.get("from_coords")
    end_pt = td.get("to_coords")
    if not start_pt or not end_pt:
        return end_pt
    elapsed_sec = max(0.0, now_ts - float(td.get("updated_at", now_ts)))
    total_km = max(0.5, haversine_km(start_pt, end_pt))
    travel_km = float(td.get("speed", 175)) * VISUAL_SPEED_FACTOR * (elapsed_sec / 3600.0)
    frac = min(1.0, max(0.0, travel_km / total_km))
    return [
        round(start_pt[0] + (end_pt[0] - start_pt[0]) * frac, 5),
        round(start_pt[1] + (end_pt[1] - start_pt[1]) * frac, 5)
    ]


def set_active_vector(t_data, points, anchor_start=True):
    clean_pts = []
    for name, coords in points[-2:]:
        disp = fmt_loc_name(name)
        if clean_pts and clean_pts[-1]["name"].lower() == disp.lower() and haversine_km(clean_pts[-1]["coords"], coords) < 0.2:
            continue
        clean_pts.append({"name": disp, "coords": coords})

    t_data["route_points"] = clean_pts
    t_data["anchor_start"] = bool(anchor_start)

    if len(clean_pts) >= 2:
        t_data["from_name"] = clean_pts[0]["name"]
        t_data["from_coords"] = clean_pts[0]["coords"]
        t_data["to_name"] = clean_pts[1]["name"]
        t_data["to_coords"] = clean_pts[1]["coords"]
        t_data["heading"] = calc_bearing(t_data["from_coords"], t_data["to_coords"])
    elif len(clean_pts) == 1:
        only = clean_pts[0]
        t_data["from_name"] = only["name"]
        t_data["from_coords"] = only["coords"]
        t_data["to_name"] = only["name"]
        t_data["to_coords"] = only["coords"]


def process_incoming_text(msg_id, reply_id, text, channel_title="Очі Всюди", channel_slug="eyes", msg_ts=None, push_cloud=True, source_tag="NEW"):
    global last_known_threat, last_known_locs
    clean_text = text.strip()
    if not clean_text:
        return None

    ckey = f"{channel_slug}_{msg_id}"
    txt_hash = hashlib.md5(clean_text.encode('utf-8')).hexdigest()
    if msg_text_hashes.get(ckey) == txt_hash:
        return None
    msg_text_hashes[ckey] = txt_hash
    if len(msg_text_hashes) > 1000:
        for k in list(msg_text_hashes.keys())[:-1000]:
            msg_text_hashes.pop(k, None)

    safe_print(f"[{channel_title} {source_tag}] {clean_text.replace(chr(10), ' ')[:130]}")

    full_low = clean_text.lower()
    now_ts = float(msg_ts) if msg_ts else time.time()

    with _state_lock:
        add_message_to_history(msg_id, reply_id, clean_text, channel_title, channel_slug, msg_ts=now_ts)
        check_bridge_alerts(full_low, now_ts)

        if any(re.search(pat, full_low) for pat in NEWS_AFTERMATH_PATTERNS):
            return save_state(push_cloud=push_cloud, force=True)

        parent_tids, chain_threat, chain_locs = resolve_reply_chain(reply_id, channel_slug)

        first_line = clean_text.splitlines()[0].strip().lower()
        is_group_summary = first_line.endswith(":") and re.match(r'^по\s+', first_line)
        summary_threat = detect_threat(first_line) if is_group_summary else None
        if is_group_summary and summary_threat:
            for tid in list(active_targets.keys()):
                if active_targets[tid].get("type") == summary_threat:
                    active_targets.pop(tid, None)

        blocks = split_blocks(clean_text)

        standalone_count = None
        for b in blocks:
            m_only_num = re.match(r'^\s*(\d{1,2})\s*$', b)
            if m_only_num:
                standalone_count = max(1, min(int(m_only_num.group(1)), 50))
                break

        valid_blocks = [
            b for b in blocks
            if not (
                b.strip().endswith(":")
                or re.match(r'^\s*\d{1,2}\s*$', b)
                or re.match(r'^\s*(?:по\s+[а-яіїєґ\'-]+|додатково\s+з\s+області|по\s+області)', b.lower())
            )
        ]

        multi_item = len(valid_blocks) >= 2
        last_threat = summary_threat
        used_in_msg_ids = set()
        created_or_updated_tids = []

        for idx, block in enumerate(valid_blocks):
            b_low = block.lower().strip()
            is_lost_fix = any(w in b_low for w in LOST_FIX_WORDS) and ("більше не" not in b_low)
            is_dismiss = any(w in b_low for w in DISMISS_WORDS) and not is_lost_fix
            is_orbit = any(w in b_low for w in ORBIT_WORDS)

            locs, count = extract_locations_and_count(block)
            if standalone_count is not None:
                count = standalone_count

            if not locs and ("туди ж" in b_low or "туда же" in b_low) and chain_locs:
                locs = chain_locs

            has_explicit_course = bool(locs and re.search(r'\b(?:курс\w*|на|до|повз|через|біля)\b', b_low))
            is_return = any(w in b_low for w in RETURN_WORDS) and not has_explicit_course

            has_spawn_phrase = any(w in b_low for w in NEW_TARGET_WORDS)
            force_new = has_spawn_phrase and not parent_tids

            explicit_alt = extract_altitude(block) or extract_altitude(full_low)
            block_threat = detect_threat(block)
            explicit_threat = block_threat or summary_threat or (None if multi_item else detect_threat(full_low))

            if explicit_threat and explicit_threat != "unknown_uav":
                last_known_threat = explicit_threat

            if is_lost_fix:
                target_to_pause = None
                if parent_tids:
                    for ptid in parent_tids:
                        if ptid in active_targets:
                            target_to_pause = ptid
                            break
                if not target_to_pause and locs:
                    names = {n.lower() for n, _ in locs}
                    for tid, td in active_targets.items():
                        if {str(td.get("from_name", "")).lower(), str(td.get("to_name", "")).lower()} & names:
                            target_to_pause = tid
                            break
                if not target_to_pause and active_targets:
                    visible_only = [tid for tid, td in active_targets.items() if not td.get("lost_fix")]
                    if visible_only:
                        target_to_pause = max(visible_only, key=lambda k: active_targets[k]["updated_at"])

                if target_to_pause and target_to_pause in active_targets:
                    td = active_targets[target_to_pause]
                    cur_pred = predict_target_pos(td, now_ts)
                    if locs:
                        td["to_name"] = fmt_loc_name(locs[-1][0])
                        td["to_coords"] = locs[-1][1]
                    elif cur_pred:
                        td["from_coords"] = cur_pred
                    td["lost_fix"] = True
                    td["updated_at"] = now_ts
                    created_or_updated_tids.append(target_to_pause)
                continue

            if is_dismiss and not is_orbit:
                if "відбій" in full_low and "балістик" not in full_low:
                    active_targets.clear()
                elif "відбій" in full_low and "балістик" in full_low:
                    for tid in list(active_targets.keys()):
                        if active_targets[tid].get("type") == "ballistic":
                            active_targets.pop(tid, None)
                elif ("чисто" in b_low or "більше не" in b_low or "немає" in b_low) and explicit_threat and not locs and not parent_tids:
                    for tid in list(active_targets.keys()):
                        if active_targets[tid].get("type") == explicit_threat:
                            active_targets.pop(tid, None)
                elif "чисто" in full_low and not explicit_threat and not locs and not parent_tids:
                    active_targets.clear()
                elif parent_tids:
                    for ptid in parent_tids:
                        active_targets.pop(ptid, None)
                elif locs:
                    names = {n.lower() for n, _ in locs}
                    for tid in list(active_targets.keys()):
                        td = active_targets[tid]
                        if explicit_threat and td.get("type") != explicit_threat:
                            continue
                        if {str(td.get("from_name", "")).lower(), str(td.get("to_name", "")).lower()} & names:
                            active_targets.pop(tid, None)
                elif explicit_threat:
                    for tid in list(active_targets.keys()):
                        if active_targets[tid].get("type") == explicit_threat:
                            active_targets.pop(tid, None)
                elif active_targets:
                    latest_tid = max(active_targets.keys(), key=lambda k: active_targets[k]["updated_at"])
                    active_targets.pop(latest_tid, None)
                continue

            if not locs:
                continue

            has_reply_context = bool(reply_id and (parent_tids or chain_locs))
            context_locs = chain_locs if has_reply_context else last_known_locs

            # anchor_start=True только если есть явный вектор между двумя локациями или ответ в тред
            has_explicit_pair = len(locs) >= 2
            has_thread_move = bool(not multi_item and not force_new and context_locs and context_locs[-1][0].lower() != locs[0][0].lower() and (has_reply_context or haversine_km(context_locs[-1][1], locs[0][1]) <= 65))

            if has_explicit_pair:
                route_pts = locs[-2:]
                anchor_start = True
            elif is_return:
                route_pts = [locs[0], ("відворот на південь", LOCATIONS["південь"])]
                anchor_start = False
            elif has_thread_move:
                route_pts = [context_locs[-1], locs[0]]
                anchor_start = True
            else:
                dest_name, dest_coords = locs[0]
                approach_deg = calc_bearing(ZP_CENTER, dest_coords)
                for word, d_val in COMPASS_DIRECTIONS.items():
                    if re.search(r'(?:курс(?:ом)?\s+на|у\s+бік|в\s+бік|на\s+)' + re.escape(word), b_low):
                        approach_deg = (d_val + 180) % 360
                        break
                start_pt = project_point(dest_coords, approach_deg, 5.0)
                route_pts = [(f"підліт до {dest_name}", start_pt), (fmt_loc_name(dest_name), dest_coords)]
                anchor_start = False

            last_known_locs = locs
            if explicit_threat:
                t_key = explicit_threat
            elif has_reply_context and chain_threat:
                t_key = chain_threat
            elif last_threat:
                t_key = last_threat
            elif last_known_threat:
                t_key = last_known_threat
            else:
                t_key = "unknown_uav"

            last_threat = t_key
            cfg = THREATS_DICT.get(t_key, THREATS_DICT["unknown_uav"])
            final_alt = explicit_alt if explicit_alt else cfg["alt"]

            singleton_mode = (t_key == "kab")
            merge_window = 1800 if singleton_mode else MERGE_WINDOW_SEC

            target_tid = None
            if not force_new and not is_group_summary and not multi_item and len(parent_tids) == 1 and parent_tids[0] not in used_in_msg_ids:
                target_tid = parent_tids[0]

            if not target_tid and singleton_mode and not force_new:
                existing_kabs = [
                    (tid, td) for tid, td in active_targets.items()
                    if td.get("type") == "kab"
                    and tid not in used_in_msg_ids
                    and (now_ts - td.get("updated_at", 0)) <= merge_window
                ]
                if existing_kabs:
                    existing_kabs.sort(key=lambda item: item[1].get("updated_at", 0), reverse=True)
                    target_tid = existing_kabs[0][0]

            is_standalone_vector = (not reply_id) and bool(explicit_threat) and len(locs) >= 2
            if not target_tid and not force_new and not is_group_summary:
                merge_lim = 2.0 if (multi_item or is_standalone_vector) else MERGE_DISTANCE_KM
                best_dist = merge_lim
                for tid, td in active_targets.items():
                    if tid in used_in_msg_ids:
                        continue
                    if td.get("type") != t_key and explicit_threat:
                        continue
                    if (now_ts - td.get("updated_at", 0)) <= merge_window:
                        pred_pos = predict_target_pos(td, now_ts)
                        d = min(
                            haversine_km(pred_pos, route_pts[0][1]),
                            haversine_km(pred_pos, route_pts[-1][1]),
                            haversine_km(td.get("to_coords"), route_pts[-1][1])
                        )
                        if d <= best_dist:
                            best_dist = d
                            target_tid = tid

            if target_tid and target_tid in active_targets:
                td = active_targets[target_tid]
                td["lost_fix"] = False
                if explicit_threat:
                    td["type"] = t_key
                    td["name"] = cfg["name"]
                    td["short"] = cfg["short"]
                    td["speed"] = cfg["speed"]
                if explicit_alt:
                    td["alt"] = explicit_alt
                elif not td.get("alt"):
                    td["alt"] = cfg["alt"]

                cur_pred = predict_target_pos(td, now_ts) or td.get("to_coords") or route_pts[0][1]
                cur_name = td.get("to_name", "позиція")
                set_active_vector(td, [(cur_name, cur_pred), route_pts[-1]], anchor_start=True)

                td["count"] = count
                td["orbiting"] = is_orbit
                td["ttl"] = 120 if is_return else cfg["ttl"]
                td["updated_at"] = now_ts
                td["updated_str"] = ts_to_kyiv_str(now_ts, "%H:%M:%S")
                used_in_msg_ids.add(target_tid)
                created_or_updated_tids.append(target_tid)
            else:
                new_id = f"t_{ckey}_{idx}_{int(now_ts * 1000) % 100000}"
                from_loc, to_loc = route_pts[0], route_pts[-1]
                active_targets[new_id] = {
                    "id": new_id,
                    "num": next_target_num(),
                    "type": t_key,
                    "name": cfg["name"],
                    "short": cfg["short"],
                    "alt": final_alt,
                    "count": count,
                    "speed": cfg["speed"],
                    "ttl": 120 if is_return else cfg["ttl"],
                    "orbiting": is_orbit,
                    "lost_fix": False,
                    "anchor_start": anchor_start,
                    "heading": calc_bearing(from_loc[1], to_loc[1]),
                    "from_name": fmt_loc_name(from_loc[0]),
                    "from_coords": from_loc[1],
                    "to_name": fmt_loc_name(to_loc[0]),
                    "to_coords": to_loc[1],
                    "route_points": [
                        {"name": fmt_loc_name(from_loc[0]), "coords": from_loc[1]},
                        {"name": fmt_loc_name(to_loc[0]), "coords": to_loc[1]}
                    ],
                    "spawn_at": now_ts,
                    "updated_at": now_ts,
                    "updated_str": ts_to_kyiv_str(now_ts, "%H:%M:%S")
                }
                used_in_msg_ids.add(new_id)
                created_or_updated_tids.append(new_id)

        if created_or_updated_tids:
            msg_to_targets[ckey] = created_or_updated_tids

    return save_state(push_cloud=push_cloud, force=True)


class RadarHTTPHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', '*')
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith('/api/state'):
            self._send_json(200, build_payload())
            return
        if self.path.startswith('/api/debug'):
            self._send_json(200, {
                "ok": True,
                "active_targets_total": len(active_targets),
                "messages_total": len(recent_messages),
                "locations_loaded": len(LOCATIONS)
            })
            return
        if self.path.startswith('/api/tot'):
            tot = fetch_deepstate_tot()
            self._send_json(200, tot or {"type": "FeatureCollection", "features": []})
            return
        if self.path == '/' or self.path.startswith('/?'):
            self.path = '/index.html'
        return super().do_GET()

    def log_message(self, format, *args):
        return


def start_http_server():
    server = ThreadingHTTPServer(('0.0.0.0', WEB_PORT), RadarHTTPHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    safe_print(f"[WEB] http://127.0.0.1:{WEB_PORT}/")


def periodic_cleanup_loop():
    while True:
        time.sleep(CLEANUP_INTERVAL_SEC)
        try:
            save_state(push_cloud=True, force=False)
        except Exception as e:
            safe_print(f"[CLEANUP WARN] {e}")


session = StringSession(SESSION_STRING) if SESSION_STRING else 'radar_session'
client = TelegramClient(session, API_ID, API_HASH)


async def on_new_msg(event):
    raw = getattr(event, 'raw_text', '') or ''
    if raw:
        process_incoming_text(
            event.id,
            event.reply_to_msg_id,
            raw,
            channel_title='Очі Всюди',
            channel_slug='eyes',
            source_tag="NEW"
        )


async def on_edit_msg(event):
    raw = getattr(event, 'raw_text', '') or ''
    if raw:
        process_incoming_text(
            event.id,
            event.reply_to_msg_id,
            raw,
            channel_title='Очі Всюди',
            channel_slug='eyes',
            source_tag="EDIT"
        )


async def poll_channel_fallback(entity, seen_ids):
    while True:
        await asyncio.sleep(POLL_INTERVAL_SEC)
        try:
            async for m in client.iter_messages(entity, limit=6):
                if not m or not m.id or not m.raw_text:
                    continue
                if m.id in seen_ids:
                    continue
                seen_ids.add(m.id)
                msg_ts = m.date.timestamp() if m.date else time.time()
                if (time.time() - msg_ts) <= 1800:
                    process_incoming_text(
                        m.id,
                        m.reply_to_msg_id,
                        m.raw_text,
                        channel_title='Очі Всюди',
                        channel_slug='eyes',
                        msg_ts=msg_ts,
                        source_tag="POLL"
                    )
        except Exception as e:
            safe_print(f"[POLL WARN] {e}")


async def main():
    active_targets.clear()
    active_bridges.clear()
    start_http_server()
    threading.Thread(target=periodic_cleanup_loop, daemon=True).start()

    try:
        await client.connect()
        if not await client.is_user_authorized():
            await client.start()
    except Exception as conn_err:
        safe_print(f"[TG CONNECT ERR] {conn_err}")
        await asyncio.sleep(5)
        await client.start()

    now_sec = time.time()
    seen_ids = set()
    for ch in CHANNELS:
        try:
            entity = await client.get_entity(ch)
            client.add_event_handler(on_new_msg, events.NewMessage(chats=entity))
            client.add_event_handler(on_edit_msg, events.MessageEdited(chats=entity))
            asyncio.create_task(poll_channel_fallback(entity, seen_ids))

            history_msgs = []
            async for m in client.iter_messages(entity, limit=25):
                if m and m.id and m.raw_text:
                    seen_ids.add(m.id)
                    history_msgs.append(m)
                    tg_msg_cache[f"eyes_{m.id}"] = {
                        "text": m.raw_text,
                        "reply_id": m.reply_to_msg_id,
                        "slug": "eyes"
                    }
            for m in reversed(history_msgs):
                try:
                    msg_ts = m.date.timestamp() if m.date else now_sec
                    if (now_sec - msg_ts) <= 900:
                        process_incoming_text(
                            m.id,
                            m.reply_to_msg_id,
                            m.raw_text,
                            channel_title='Очі Всюди',
                            channel_slug='eyes',
                            msg_ts=msg_ts,
                            push_cloud=False,
                            source_tag="HIST"
                        )
                except Exception as hist_err:
                    safe_print(f"[HIST SKIP] {m.id}: {hist_err}")
        except Exception as e:
            safe_print(f"[CH WARN] {ch}: {e}")

    save_state(push_cloud=True, force=True)
    safe_print(
        f"[READY] Точок у базі: {len(LOCATIONS)} | "
        f"Активних цілей: {len(active_targets)} | "
        f"Повідомлень: {len(recent_messages)}"
    )
    await client.run_until_disconnected()


if __name__ == '__main__':
    asyncio.run(main())
