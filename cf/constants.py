"""Глобальные константы и настройки игры Counterforce."""

WIDTH, HEIGHT = 1280, 720
FPS = 60
TITLE = "COUNTERFORCE"

# Цвета
WHITE = (235, 235, 235)
GRAY = (130, 130, 130)
DARK = (24, 26, 30)
DARKER = (14, 15, 18)
ACCENT = (225, 170, 60)
CT_COLOR = (90, 150, 220)
T_COLOR = (215, 150, 70)
BLOOD_COLOR = (170, 20, 25)
GREEN = (90, 200, 110)
RED = (220, 70, 70)

# Матч
TEAM_CT = "CT"
TEAM_T = "T"
MAX_TEAM_SIZE = 5
ROUND_TIME = 115          # секунд на раунд
FREEZE_TIME = 15           # закупка в начале раунда
BOMB_TIMER = 40           # таймер бомбы
BOMB_PLANT_TIME = 3.0     # секунд на установку
BOMB_DEFUSE_TIME = 5.0    # секунд на разминирование
START_MONEY = 800
MAX_MONEY = 16000
WIN_REWARD = 3250
LOSE_REWARD = 1400
KILL_REWARD = 300
ROUNDS_TO_WIN = 8         # до скольки побед в раундах игра
RESPAWN_DELAY = 3.0       # в тренировке с ботами

# Физика
PLAYER_SPEED = 220.0
PLAYER_RADIUS = 16
BULLET_SPEED = 1500.0
GRAVITY = 900.0

# Онлайн
FIREBASE_URL = "https://counterforce-af34f-default-rtdb.europe-west1.firebasedatabase.app"
NET_TICK = 0.05           # 20 Гц отправка состояния
LOBBY_CODE_LEN = 6

# Пути
import os
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(ROOT_DIR, "assets")
DATA_DIR = os.path.join(ROOT_DIR, "data")


def ensure_dirs():
    for d in (ASSETS_DIR, DATA_DIR):
        os.makedirs(d, exist_ok=True)