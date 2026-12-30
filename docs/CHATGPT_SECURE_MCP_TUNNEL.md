# Подключение ProDoctorov Assistant к облачному ChatGPT через Secure MCP Tunnel

## Цель

Использовать инструменты этого MCP-сервера непосредственно в чате ChatGPT: пользователь пишет обычным языком, ChatGPT выбирает и вызывает `search_doctors`, `inspect_doctor`, `check_availability` и другие инструменты.

Для частного использования не требуется публиковать сервер в интернете или переписывать его с stdio на HTTP. OpenAI Secure MCP Tunnel поддерживает локальный MCP-сервер через stdio и создаёт исходящее защищённое соединение к инфраструктуре OpenAI.

Официальная документация:
- [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
- [Onboarding tunnel-client](https://github.com/openai/tunnel-client/blob/master/docs/onboarding.md)
- [ChatGPT plugin connection and testing](https://developers.openai.com/plugins/deploy/connect-chatgpt)

## Архитектура

```text
ChatGPT (custom MCP app)
        |
        | OpenAI-hosted MCP tunnel
        v
OpenAI Secure MCP Tunnel
        ^
        | outbound HTTPS polling
        |
tunnel-client (на компьютере/сервере пользователя)
        |
        | stdio
        v
ProDoctorov Assistant MCP server
        |
        | HTTPS API
        v
TinyFish TinyAgent -> ПроДокторов
```

- MCP-сервер и секреты остаются в локальном окружении.
- Входящие порты и публичный HTTPS endpoint для частного туннеля не нужны.
- `tunnel-client` должен работать постоянно, пока ChatGPT использует инструменты.
- Туннель передаёт MCP-запросы; он не заменяет TinyFish и не решает блокировки сайта.
- Для одного stdio-туннеля следует запускать только один активный `tunnel-client` с данным tunnel ID.

## Что требуется

1. Право создать/изменить туннель: Tunnels Read + Manage в Platform organization.
2. `tunnel_id`, созданный в [Platform Tunnels](https://platform.openai.com/settings/organization/tunnels).
3. Отдельный runtime API key с минимальными правами Tunnels Read + Use. Не используйте Admin API key для постоянно работающего клиента.
4. Установленный `tunnel-client` из официального репозитория [openai/tunnel-client](https://github.com/openai/tunnel-client).
5. Рабочая локальная копия проекта, Python 3.11+ и настроенный локальный `.env`.
6. Разрешение добавлять custom MCP servers в целевой ChatGPT workspace.

Права Platform и ChatGPT независимы: создателю туннеля нужны Tunnels Read + Manage; runtime key и оператор приложения, который выбирает/использует туннель, должны иметь Tunnels Read + Use. Администратор целевого ChatGPT workspace отдельно разрешает custom MCP servers. Если туннель не отображается, проверьте association туннеля с нужным workspace и обе группы разрешений.

## 1. Подготовить локальный MCP-сервер

Установите проект и зависимости по инструкциям README. В локальном `.env` рядом с `server.py` должны быть заданы:

- `TINYFISH_API_KEY` — ключ TinyFish.
- `TINYFISH_PROFILE_ID` — только если нужны личный кабинет и операции; для публичного поиска может быть пустым.

Не помещайте эти значения в Git, этот документ, аргументы команд, скриншоты или сообщения ChatGPT. Не передавайте пароль ПроДокторов, cookies или одноразовые коды.

Проверьте локальную конфигурацию:

```bash
python server.py --check
```

### Таймауты для Secure MCP Tunnel

У Secure MCP Tunnel есть абсолютный deadline одного MCP-запроса — 120 секунд, включая ожидание в очереди. В текущем сервере `TINYFISH_TIMEOUT_SECONDS` управляет HTTP timeout, а бюджет TinyFish agent равен `min(timeout - 15, 300)`. Поэтому значение по умолчанию `150` может превысить deadline туннеля.

Для вызовов через ChatGPT Tunnel рекомендуется установить в локальном `.env`:

```dotenv
TINYFISH_TIMEOUT_SECONDS=105
```

Это ограничивает HTTP ожидание 105 секундами и бюджет TinyFish agent 90 секундами, оставляя около 15 секунд запаса до tunnel deadline. Если реальная операция регулярно не укладывается, она может завершиться таймаутом; не увеличивайте значение выше 105 для этого транспорта без отдельного решения о переносе долгих операций в асинхронную модель. Для других MCP-клиентов прежний диапазон настройки остаётся доступным.

Затем запустите обычный stdio MCP-сервер локально в тестовом MCP-клиенте и убедитесь, что он отдаёт список инструментов. Сам по себе успешный `--check` не проверяет ключ TinyFish, авторизацию профиля или доступность ПроДокторов.

## 2. Создать Secure MCP Tunnel

1. Откройте [Platform Tunnels](https://platform.openai.com/settings/organization/tunnels).
2. Выберите нужную Platform organization.
3. Создайте туннель и сохраните `tunnel_id`.
4. Свяжите туннель с целевым ChatGPT workspace.
5. Создайте отдельный runtime API key с минимальными правами Tunnels Read + Use.

Не создавайте Admin key для runtime-процесса. Не вводите ключ как литерал команды: используйте скрытый ввод выше или защищённую переменную окружения. Не передавайте значения ключей в чат, Git, аргументы процесса или скриншоты.

## 3. Настроить tunnel-client для stdio

Скачайте актуальный бинарный файл из официальных [релизов tunnel-client](https://github.com/openai/tunnel-client/releases). Используйте команды текущей версии:

```bash
tunnel-client help quickstart
tunnel-client profiles samples list
```

Создайте профиль на основе `sample_mcp_stdio_local`. Пример для macOS/Linux (пути и значения — локальные):

```bash
printf "Runtime API key: "
read -r -s CONTROL_PLANE_API_KEY
printf "\\n"
export CONTROL_PLANE_API_KEY
export CONTROL_PLANE_TUNNEL_ID="значение tunnel_id"

tunnel-client init \
  --sample sample_mcp_stdio_local \
  --profile prodoctorov-local \
  --tunnel-id "$CONTROL_PLANE_TUNNEL_ID" \
  --mcp-command "/absolute/path/to/project/.venv/bin/python /absolute/path/to/project/server.py"
```

Для Windows укажите абсолютный путь к `.venv\\Scripts\\python.exe` и к `server.py`; используйте синтаксис аргументов, который показывает `tunnel-client help quickstart` установленной версии.

Команда MCP-сервера должна запускаться в том же локальном окружении, где находится `.env` проекта. Сервер загружает `.env` рядом с `server.py`; секреты TinyFish не нужно переносить в конфигурацию туннеля, если они уже безопасно хранятся в локальном `.env`.

Проверьте профиль:

```bash
tunnel-client doctor --profile prodoctorov-local --explain
```

Запустите клиент:

```bash
tunnel-client run --profile prodoctorov-local
```

Оставьте процесс работающим. Для stdio не запускайте второй экземпляр `tunnel-client` с тем же tunnel ID параллельно, в том числе во время перезапуска.

## 4. Добавить сервер в ChatGPT

1. Откройте настройки ChatGPT и раздел Plugins / Connectors (название может отличаться в интерфейсе).
2. Выберите добавление custom MCP server.
3. В качестве Connection выберите **Tunnel**, а не Public URL.
4. Выберите созданный туннель или укажите его `tunnel_id`.
5. Пройдите доступную в интерфейсе настройку авторизации и подтверждение доверия.
6. Создайте app/plugin и проверьте, что ChatGPT обнаружил инструменты сервера.

Не вводите приватный адрес локального MCP-сервера как публичный URL. При подключении через Tunnel ChatGPT использует OpenAI-hosted tunnel endpoint.

## 5. Проверить подключение без платных браузерных запусков

1. Убедитесь, что `tunnel-client run` работает и `doctor` не сообщает о проблемах подключения.
2. В ChatGPT проверьте обнаружение инструментов и вызов `get_status`. Он выполняет локальную диагностику и не обращается к TinyFish.
3. Проверьте, что `get_status` показывает ожидаемые признаки локальной конфигурации. Это не подтверждает авторизацию в ПроДокторов.
4. Только после этого, отдельным осознанным тестом, вызовите `search_doctors`. Это уже реальный запрос к TinyFish и может расходовать баланс.
5. Не тестируйте `confirm_booking`, `confirm_cancellation` или `confirm_payment` на реальном аккаунте без конкретной подготовленной операции и явного согласия на неё.

При проблеме сначала проверьте `tunnel-client doctor --profile prodoctorov-local --explain`, состояние процесса и привязку tunnel/workspace. Не меняйте Browser Context Profile и не повторяйте запросы к ПроДокторов вслепую.

## Ограничения и безопасность

- Абсолютный deadline одного запроса Secure MCP Tunnel — 120 секунд. Для текущего синхронного TinyFish вызова используйте `TINYFISH_TIMEOUT_SECONDS=105`; большие значения могут обрываться на стороне туннеля раньше, чем завершится агент.

- Secure MCP Tunnel — транспорт, а не способ обхода 403, CAPTCHA или иных защит ПроДокторов.
- Если TinyFish не может открыть сайт, подключение MCP к ChatGPT не исправит эту проблему.
- Поиск, чтение профилей и расписания — read-only инструменты.
- Запись, отмена и оплата остаются двухэтапными и требуют отдельного подтверждения конкретных условий.
- При неопределённом результате операции не повторяйте её автоматически; сначала проверьте фактическое состояние.
- Локальный tunnel-client должен быть запущен для обнаружения/вызова инструментов.
- Частный туннель подходит для личного тестирования. Для публичной публикации/распространения custom plugin OpenAI требует отдельный стабильный публичный HTTPS MCP endpoint; Secure MCP Tunnel не заменяет это требование.

## Диагностика проблем

| Симптом | Что проверить |
| --- | --- |
| Tunnel отсутствует в ChatGPT | Привязку к нужному workspace, Platform organization и Tunnels Read + Use. |
| Tunnel не подключается | Runtime key, tunnel ID, исходящий HTTPS доступ к `api.openai.com:443`, состояние tunnel-client. |
| MCP tools не обнаружены | Что tunnel-client запущен, stdio-команда запускает нужный `server.py`, MCP initialize и tools/list проходят. |
| `get_status` показывает setup_required | Локальный `.env` и доступность переменных окружения процессу MCP-сервера. |
| `get_status` показывает configured, но поиск не работает | Действительность TinyFish key, баланс, сетевой результат TinyFish; configured не равен live-доступу. |
| ChatGPT запрещает добавлять custom MCP server | Ограничения аккаунта или workspace policy; это не ошибка кода проекта. |

## Официальные источники

- [OpenAI Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
- [OpenAI tunnel-client onboarding](https://github.com/openai/tunnel-client/blob/master/docs/onboarding.md)
- [OpenAI tunnel-client README](https://github.com/openai/tunnel-client)
- [Connect and test your plugin](https://developers.openai.com/plugins/deploy/connect-chatgpt)
