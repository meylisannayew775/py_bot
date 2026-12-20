import json
from pathlib import Path
from config import SESSION_DIR


def create_new_session(user_id: int) -> dict:
    """Новая сессия пользователя по умолчанию."""
    return {
        "state": "MENU",
        "name": None,
        "subscribed": False,
        "screen_message_id": None,
        "screen_chat_id": None,
    }


def load_session(user_id: int) -> dict:
    """Загрузка JSON-сессии по user_id, если файла нет — создаём новый."""
    SESSION_DIR.mkdir(exist_ok=True)
    path = SESSION_DIR / f"{user_id}.json"
    if not path.exists():
        return create_new_session(user_id)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_session(user_id: int, data: dict) -> None:
    """Сохранение сессии в JSON-файл (stateless-архитектура)."""
    SESSION_DIR.mkdir(exist_ok=True)
    path = SESSION_DIR / f"{user_id}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def all_sessions():
    """Перебор всех сохранённых сессий (для подписок и рассылок)."""
    SESSION_DIR.mkdir(exist_ok=True)
    for p in SESSION_DIR.glob("*.json"):
        try:
            with open(p, "r", encoding="utf-8") as f:
                yield int(p.stem), json.load(f)
        except Exception:
            continue