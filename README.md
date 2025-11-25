# Ultimate Logger Bot

Повноцінний Discord-бот для тотального журналювання подій сервера з виводом у канали та збереженням в SQLite. Весь інтерфейс локалізовано українською.

## Можливості

- **Повідомлення:** редагування, видалення, масові видалення (з audit log).
- **Учасники:** join/leave, зміна ніку/ролей/аватару, бан/розбан.
- **Структура:** створення/видалення/оновлення каналів, ролей, сервера.
- **Voice:** заходи/виходи, переміщення, м’ют/дефен, стріми.
- **SQLite-логування:** кожна подія зберігається з JSON-даними.
- **Конфіг через slash-команди:** `/setup_logging auto|set_channel|view|clear_channel`.
- **Доступи:** `/manager access add_role|add_user|list`, панель `/manager settings` з перемикачами.
- **Історія:** `/logs view` з фільтрами, пагінацією та експортом у файл.

## Вимоги

- Python 3.10+
- `discord.py[voice]`, `aiosqlite`, `python-dotenv`
- У Developer Portal вмикаємо Privileged Gateway Intents: Presence, Server Members, Message Content.
- Бот має бути доданий з правами `Administrator` або еквівалентним набором для читання всіх потрібних каналів.

## Встановлення

```bash
git clone <repo>
cd logs-discord-bot
python -m venv .venv
.venv\Scripts\activate
pip install -U discord.py[voice] aiosqlite python-dotenv
```

## Налаштування оточення

```powershell
$env:DISCORD_TOKEN = "токен_бота"
$env:DISCORD_APP_ID = "application_id"
$env:LOGGER_SYNC_GUILD = "ID_серверу_для_швидкої_синхронізації"
```

> Використовуємо `setx` для постійних змінних (не забудь перезапустити консоль).

## Запуск

```powershell
python main.py
```

У логах побачиш `Extensions loaded` та `Shard ID ... connected`.

## Початкове налаштування (одна команда)

1. Після запуску бота на сервері введи `/setup_logging auto` (потрібні адмін-права).
2. Команда:
   - Створить/прив’яже канали для кожної категорії логів.
   - Дасть тобі доступ до переглядача.
   - Синхронізує slash-команди для сервера.
3. За потреби відредагуй канали через `/setup_logging set_channel` або очисти `/setup_logging clear_channel`.

## Управління доступами й категоріями

- `/manager access add_role @Moderators`
- `/manager access add_user @Користувач`
- `/manager access list`
- `/manager settings` — Embed із кнопками для вмикання/вимикання категорій (`Повідомлення`, `Голос`, `Ролі` тощо).

## Перегляд історії

```text
/logs view
  target_user: @User (опційно)
  channel: #general (опційно)
  log_type: MESSAGE_DELETE (опційно)
  limit: 5-100
```

Натискай кнопки пагінації або «Експорт у файл» для .txt із повними JSON-даними.

## Синхронізація slash-команд вручну

Якщо вносиш зміни в дерево команд:

1. Переконайся, що `LOGGER_SYNC_GUILD` виставлений (для конкретного сервера).
2. Виконай `!sync` (команда доступна лише власнику бота).
3. Відповідь «Синхронізовано N команд…» означає, що оновлення застосовано.

## Траблшутинг

- **`PrivilegedIntentsRequired`** — увімкни інтенти в Developer Portal.
- **Slash-команди не з’являються** — перевір `DISCORD_APP_ID`, повторно запроси бота зі scope `applications.commands`, виконай `!sync`.
- **`Missing permissions` у логах** — дай боту доступ до відповідного каналу або audit log.
- **Помилки в `/logs view`** — переконайся, що користувач має доступ через `/manager access`.

## Структура

- `main.py` — бот, репозиторій конфігів, команда `!sync`.
- `cogs/config.py` — конфіг і авто-налаштування логів.
- `cogs/logger.py` — всі слухачі подій, запис у базу та канали.
- `cogs/manager.py` — система доступів і settings-дашборд.
- `cogs/viewer.py` — перегляд історії з пагінацією та експортом.
- `data/log_config.db` — SQLite база (створюється автоматично).

## Бекап

Логи зберігаються у `data/log_config.db`. Для резервного копіювання зупини бота та скопіюй файл у безпечне місце.

