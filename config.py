import os
from pathlib import Path
from dotenv import load_dotenv

# Загружаем переменные из .env
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

# Пути к файлам и папкам
BASE_DIR = Path(__file__).resolve().parent
SESSION_DIR = BASE_DIR / "sessions"
SCORES_CSV = BASE_DIR / "agent_logs.csv"
LOG_FILE = BASE_DIR / "bot_flight.log"

# Игровые параметры (Вариант 1)
TIME_LIMIT_SECONDS = 180
WIN_STATUS = "Победа"
ALLOWED_STATUSES = ("Победа", "Поражение", "Время вышло")

# Создаем папку для сессий, если её нет
SESSION_DIR.mkdir(exist_ok=True)