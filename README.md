# Sound Spy Analytics Bot (Вариант 1)

Telegram-бот — сервис-аналитик для игры **Sound Spy**. Бот принимает выгрузки
результатов (CSV), верифицирует данные, строит таблицу лидеров, личную
статистику и достижения, а также рассылает уведомления подписчикам.

## Архитектура

- **aiogram 3.x** + long polling
- **Stateless**: состояние пользователя хранится в JSON-сессии по `user_id`
- **FSM** (`aiogram.fsm`): состояния `MENU`, `UPLOAD`, `WAIT_NAME`, `BROADCAST`
- **Anti-flood**: экраны обновляются через `edit_message_text`
- **Модульность**: `bot.py` / `session.py` / `analytics.py` / `keyboards.py` / `config.py`

## Структура проекта
