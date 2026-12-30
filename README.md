# ProDoctorov Assistant

Локальный MCP-сервер для поиска врачей на ПроДокторов, чтения профилей и расписания, просмотра своих записей и подготовки записи, отмены или оплаты. Браузерные действия выполняет TinyFish.

Сервер работает через **stdio**: его запускает MCP-клиент. В репозитории нет публичного HTTPS endpoint или облачного развёртывания.

## Что требуется

- Python 3.11 или новее.
- MCP-клиент, который умеет запускать локальные stdio-серверы.
- [API-ключ TinyFish](https://agent.tinyfish.ai/api-keys) для обращений к сайту.
- Для личного кабинета и действий — Browser Context Profile TinyFish, в котором вы самостоятельно вошли в свой аккаунт.

## Настройка существующего TinyProfile через API

Если интерфейс настройки TinyFish выдаёт только `setup_url`, а для прямого управления браузером нужны `session_id` и `cdp_url`, используйте отдельный локальный помощник. Он вызывает документированные TinyProfiles endpoints, не создаёт новый профиль и не меняет MCP-сервер.

Установите необязательную зависимость:

```bash
python -m pip install -r setup-requirements.txt
python -m playwright install chromium
```

В локальном `.env` должны быть заданы `TINYFISH_API_KEY` и `TINYFISH_PROFILE_ID`. Затем выполните:

```bash
python setup_tinyprofile.py
```

По умолчанию используется существующий `TINYFISH_PROFILE_ID` и страница входа ПроДокторов. Скрипт создаёт setup-сеанс через `POST /v1/profiles/{profile_id}/setup-session`, подключается к возвращённому `cdp_url` через Playwright, ждёт ручного входа и сохраняет состояние через `POST /v1/profiles/{profile_id}/save`. Сохранение выполняется только после явного ввода `SAVE` в локальном терминале. Скрипт не принимает пароль/OTP, не записывает cookies на диск и не выводит API key или тело ошибок.

После сохранения проверьте `signed_in_sites` через список профилей TinyFish и затем выполните read-only проверку личного кабинета через MCP. Успешный HTTP-ответ сохранения сам по себе ещё не доказывает, что авторизация действительна.

## Установка MCP-сервера

Если репозиторий уже скачан, откройте его папку и начните с создания окружения.

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
.\.venv\Scripts\python.exe server.py --check
```

### macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env
.venv/bin/python server.py --check
```

### Настройки

Сервер читает `.env` рядом с `server.py`. Переменные, уже заданные окружением MCP-клиента, имеют приоритет. После изменения настроек перезапустите сервер через клиент.

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `TINYFISH_API_KEY` | Пусто | Ключ TinyFish; нужен для браузерных запусков. |
| `TINYFISH_PROFILE_ID` | Пусто | Авторизованный Browser Context Profile для личных данных и действий. |
| `TINYFISH_TIMEOUT_SECONDS` | `150` | Таймаут HTTP-запроса, от 45 до 900 секунд. |
| `MAX_DOCTORS` | `8` | Максимальное количество врачей в выдаче, не более 15. |

Ключ не нужен для локальной диагностики, запуска MCP и тестов. Без него обращения к сайту вернут понятную ошибку настройки.

## Подключение MCP

Пример для Windows; замените пути на абсолютные пути к вашей копии:

```json
{
  "mcpServers": {
    "prodoctorov-assistant": {
      "command": "C:/Tools/prodoctorov-assistant/.venv/Scripts/python.exe",
      "args": ["C:/Tools/prodoctorov-assistant/server.py"]
    }
  }
}
```

На macOS/Linux укажите в `command` путь к `.venv/bin/python`, а в `args` — полный путь к `server.py`. Ключ можно оставить в локальном `.env`; дублировать его в конфигурации клиента не требуется.

## Инструменты

| Инструмент | Что делает |
| --- | --- |
| `get_status` | Локальная диагностика настроек и возможностей. |
| `search_doctors` | Поиск по запросу обычным языком. |
| `inspect_doctor` | Факты из профиля и нейтральное обобщение отзывов. |
| `check_availability` | Чтение видимых слотов без записи. |
| `check_existing_appointments` | Чтение записей в авторизованном аккаунте. |
| `prepare_booking` → `confirm_booking` | Подготовка и отдельное подтверждение записи. |
| `prepare_cancellation` → `confirm_cancellation` | Подготовка и отдельное подтверждение отмены. |
| `prepare_payment` → `confirm_payment` | Подготовка и отдельное подтверждение оплаты. |

## Проверка разработки

```bash
python -m compileall -q server.py setup_tinyprofile.py tests
python -m unittest discover -s tests -v
```

Тесты не выполняют реальные запросы TinyFish, вход, запись, отмену или оплату. Для проверки API нужен локальный ключ, а для авторизованных сценариев — самостоятельно сохранённая сессия.

## Безопасность

Не коммитьте `.env`, ключи, пароли, cookies или одноразовые коды. TinyFish обрабатывает переданные ему страницы и данные форм. CAPTCHA и ограничения доступа не обходятся. Успешное завершение запуска не доказывает создание записи или оплату: требуется явное подтверждение сайта.
