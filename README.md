# prodoctorov-assistant

Минимальный MCP-сервер для поиска врачей и чтения профилей ПроДокторов через TinyFish TinyAgent.

## Возможности

| Инструмент | Назначение |
|---|---|
| search_doctors | Поиск по обычному текстовому запросу и сравнение кандидатов |
| inspect_doctor | Сбор сведений из публичного профиля |
| check_availability | Проверка свободных слотов без записи |
| prepare_booking | Просмотр формы и условий записи без отправки |
| check_existing_appointments | Чтение личных записей через сохранённую сессию |
| cancel_appointment | Отмена только после явного подтверждения и точного совпадения |

Сравнительный балл — вспомогательная эвристика полноты данных, стажа и объёма отзывов. Это не оценка медицинской квалификации. Отзывы отражают опыт пользователей и не подтверждают компетентность врача.

## Требования

- Python 3.11+
- API key TinyFish с доступом к TinyAgent
- Доступ к ПроДокторов из браузерного окружения TinyFish

Документация TinyAgent: https://docs.tinyfish.ai/tinyagent/api/agent
Ключ: https://agent.tinyfish.ai/api-keys

## Установка

### macOS / Linux

~~~bash
git clone https://github.com/CyberPososaka1988/prodoctorov-assistant.git
cd prodoctorov-assistant
git switch feat/prodoctorov-mvp
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
~~~

### Windows PowerShell

~~~powershell
git clone https://github.com/CyberPososaka1988/prodoctorov-assistant.git
cd prodoctorov-assistant
git switch feat/prodoctorov-mvp
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
~~~

Файл .env.example содержит шаблон переменных. Сервер не загружает .env автоматически: задайте переменные в текущей оболочке или в менеджере секретов.

macOS/Linux:
~~~bash
export TINYFISH_API_KEY="ВАШ_КЛЮЧ"
~~~

Windows PowerShell:
~~~powershell
$env:TINYFISH_API_KEY = "ВАШ_КЛЮЧ"
~~~

Не вставляйте API key в чат, README, issue или публичный файл.

## Первый локальный тест

1. Проверьте синтаксис: python -m py_compile server.py
2. Запустите тесты: python -m unittest discover -s tests -v
3. Запустите MCP-сервер: python server.py

STDIO-сервер обычно не выводит приветствие в терминал. Процесс должен оставаться запущенным и ожидать MCP-клиент. Остановить — Ctrl+C.

## Live smoke-test TinyFish

Проверьте наличие ключа:

macOS/Linux:
~~~bash
test -n "$TINYFISH_API_KEY" && echo "API key set" || echo "API key missing"
~~~

PowerShell:
~~~powershell
if ($env:TINYFISH_API_KEY) { "API key set" } else { "API key missing" }
~~~

Подключите MCP-сервер в MCP-клиенте и вызовите по очереди:

1. search_doctors с запросом: невролог в Санкт-Петербурге, рейтинг от 4.8, стаж от 10 лет, приём до 5000 рублей.
2. Выберите одного врача и вызовите inspect_doctor с точным profile_url из результата.
3. Вызовите check_availability с тем же URL и date_preference = ближайшие доступные даты.
4. Вызовите prepare_booking для одного конкретного слота. Убедитесь, что возвращены ссылка/условия, а запись не отправлена.
5. Вызовите cancel_appointment без подтверждения на тестовом описании. Ожидается confirmation_required; фактическая отмена не должна начаться.

Каждый вызов TinyAgent расходует баланс/лимиты аккаунта. Начинайте с одного короткого запроса, не запускайте массовый перебор профилей.

## Авторизованная сессия (необязательно)

Личный кабинет, проверка записей и отдельные шаги расписания могут требовать входа.

1. Создайте TinyProfile в TinyFish Dashboard или через TinyProfiles API.
2. Откройте setup session и самостоятельно войдите в ПроДокторов в предоставленном браузере.
3. Сохраните профиль в TinyFish.
4. Установите TINYFISH_USE_PROFILE=true и при необходимости TINYFISH_PROFILE_ID.
5. Перезапустите MCP-сервер и вызовите check_existing_appointments.

Не передавайте пароль или одноразовый код в ChatGPT и не сохраняйте их в файлах проекта. Если TinyFish не поддерживает нужный профиль на вашем тарифе, личные функции будут недоступны.

Документация: https://docs.tinyfish.ai/tinyprofiles

## Подключение к ChatGPT

Локальный MCP через STDIO доступен приложению/клиенту, который запускает локальный процесс. Сам по себе он не доступен облачному ChatGPT.

Для использования в ChatGPT нужен удалённый MCP endpoint, доступный по HTTPS, и поддерживаемый вашим тарифом/режимом ChatGPT способ добавления MCP-коннектора. Для MVP сервер пока STDIO-only; его можно запускать локально через MCP-клиент или отдельно разместить с HTTPS transport. Не публикуйте endpoint без аутентификации.

См. актуальную справку OpenAI по MCP/коннекторам и TinyFish MCP integration:
https://docs.tinyfish.ai/integrations/mcp

## Интерпретация результатов и ошибок

- COMPLETED означает, что задача TinyFish завершилась, но не гарантирует, что сайт предоставил все нужные сведения.
- HTTP 401/403 — ключ, доступ, разрешения или тариф.
- HTTP 402 — баланс/оплата TinyFish.
- HTTP 429 — лимит или параллелизм; подождите перед повтором.
- HTTP 5xx/timeout — временная ошибка; проверьте историю запусков, чтобы не создавать лишние платные повторы.
- CAPTCHA, блокировка, недоступная страница или закрытые данные — остановиться; обход не выполняется.
- Отсутствующие сведения должны оставаться пустыми, а не додумываться.
- Запись считается состоявшейся только при явном подтверждении сайта. Этот MVP не отправляет финальную форму и не проводит оплату.

## Чек-лист

- [x] MCP-инструменты и базовая логика подготовлены.
- [x] API key берётся из окружения, секреты исключены из Git.
- [x] Подготовка записи отделена от отправки формы.
- [x] Отмена имеет confirmation gate.
- [ ] Установить зависимости и проверить запуск на целевой машине.
- [ ] Выполнить live smoke-test с реальным TinyFish API key.
- [ ] Проверить фактическую доступность страниц и расписания ПроДокторов.
- [ ] Проверить TinyProfile и личный кабинет (если требуется).
- [ ] Развернуть HTTPS MCP transport для облачного ChatGPT (если нужен именно ChatGPT cloud).
