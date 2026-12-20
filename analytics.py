import csv
import io
from dataclasses import dataclass
from config import SCORES_CSV, TIME_LIMIT_SECONDS, WIN_STATUS, ALLOWED_STATUSES


@dataclass
class Record:
    name: str
    time_sec: float
    alerts: int
    status: str


@dataclass
class Achievement:
    code: str
    title: str
    desc: str
    unlocked: bool


def parse_scores_text(text: str) -> tuple[list, list]:
    """Разбор CSV-текста на валидные записи и ошибки."""
    records, errors = [], []
    reader = csv.reader(io.StringIO(text))
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return records, ["Файл пуст"]
    
    for line_no, row in enumerate(rows[1:], start=2):
        if len(row) != 4:
            errors.append(f"Строка {line_no}: ожидалось 4 поля")
            continue
        name, time_sec, alerts, status = (cell.strip() for cell in row)
        try:
            records.append(Record(name, float(time_sec), int(alerts), status))
        except ValueError:
            errors.append(f"Строка {line_no}: нечисловые значения")
    return records, errors


def verify_record(record: Record) -> list:
    """Проверка записи на корректность."""
    issues = []
    if not record.name:
        issues.append("Пустое имя игрока")
    if record.time_sec <= 0 or record.time_sec > TIME_LIMIT_SECONDS * 2:
        issues.append("Неправдоподобное время сессии")
    if record.alerts < 0:
        issues.append("Отрицательное число тревог")
    if record.status not in ALLOWED_STATUSES:
        issues.append("Недопустимый статус")
    return issues


def load_records() -> list:
    """Загрузка всех записей из CSV."""
    if not SCORES_CSV.exists():
        return []
    text = SCORES_CSV.read_text(encoding="utf-8-sig")
    records, _ = parse_scores_text(text)
    return records


def append_records(records: list) -> int:
    """Добавление валидных записей в общий CSV."""
    valid = [r for r in records if not verify_record(r)]
    if not valid:
        return 0
    new_file = not SCORES_CSV.exists()
    with open(SCORES_CSV, "a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["name", "time_sec", "alerts", "status"])
        for r in valid:
            writer.writerow([r.name, r.time_sec, r.alerts, r.status])
    return len(valid)


def leaderboard(records: list, limit: int = 10):
    """Сортировка лидеров: победы по времени (меньше лучше), поражения — по выживанию."""
    return sorted(
        records,
        key=lambda r: (0, r.time_sec) if r.status == WIN_STATUS else (1, -r.time_sec)
    )[:limit]


def player_stats(records: list, name: str) -> dict:
    """Личная статистика игрока."""
    mine = [r for r in records if r.name == name]
    if not mine:
        return {}
    wins = [r for r in mine if r.status == WIN_STATUS]
    return {
        "games": len(mine),
        "wins": len(wins),
        "best_time": min((r.time_sec for r in wins), default=None),
        "avg_alerts": sum(r.alerts for r in mine) / len(mine),
    }


def achievements(records: list, name: str) -> list:
    """Достижения игрока."""
    wins = [r for r in records if r.name == name and r.status == WIN_STATUS]
    return [
        Achievement("ghost", "Призрак", "Победа без единой тревоги", any(r.alerts == 0 for r in wins)),
        Achievement("sprinter", "Скорострел", "Победа быстрее 60 секунд", any(r.time_sec < 60 for r in wins)),
    ]


def format_leaderboard(records: list, highlight: str = None) -> str:
    """Форматирование таблицы лидеров для вывода."""
    rows = leaderboard(records)
    lines = ["#   Имя              Время   Тревоги  Статус"]
    for i, r in enumerate(rows, start=1):
        mark = " ←" if highlight and r.name == highlight else ""
        lines.append(f"{i:<2} {r.name[:18]:<18} {r.time_sec:>6.1f}s {r.alerts:>6} {r.status}{mark}")
    return "\n".join(lines)