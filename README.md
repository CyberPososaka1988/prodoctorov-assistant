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

Сравнительный балл — вспомогательная эвристика полноты данных, стажа и объёма отзывов. Это не оценка медицинской квалификации.

## Требования

- Python 3.11+
- Node.js и npx (для MCP Inspector)
- API key TinyFish с доступом к TinyAgent

TinyAgent API: https://docs.tinyfish.ai/tinyagent/api/agent
Ключ: https://agent.tinyfish.ai/api-keys

## Установка

macOS / Linux:
~~~bash
git clone https://github.com/CyberPososaka1988/prodoctorov-assistant.git
cd prodoctorov-assistant
git switch feat/prodoctorov-mvp
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
~~~

Windows PowerShell:
~~~powershell
git clone https://github.com/CyberPososaka1988/prodoctorov-assistant.git
cd prodoctorov-assistant
git switch feat/prodoctorov-mvp
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
~~~

Задайте секрет в текущей оболочке. Файл .env.example — только шаблон: сервер не загружает .env автоматически.

macOS/Linux:
~~~bash
export TINYFISH_API_KEY="ВАШ_КЛЮЧ"
~~~

PowerShell:
~~~powershell
$env:TINYFISH_API_KEY = "ВАШ_КЛЮЧ"
~~~

Не коммитьте API key и не вставляйте его в чат.

## Тест 1. Статические проверки

Из корня репозитория:
~~~bash
python -m py_compile server.py
python -m unittest discover -s tests -v
~~~

Ожидается: компиляция без ошибок, 6 тестов со статусом OK. Эти тесты проверяют структуру и защитные условия, но не обращаются к TinyFish или ПроДокторов.

## Тест 2. MCP Inspector

Нужен установленный Node.js (npx должен работать). Из корня репозитория:
~~~bash
mcp dev server.py
~~~

Команда откроет MCP Inspector в браузере и запустит сервер через STDIO. Если команда mcp не найдена, проверьте, что виртуальное окружение активировано и зависимости установлены. В Inspector откройте Tools — должны отображаться шесть инструментов.

Вызовите cancel_appointment с:
- appointment_description: тестовая запись, врач Иванов, 01.01.2030 10:00
- confirm_cancellation: false

Ожидается status = confirmation_required. Реальная отмена не должна начинаться.

Остановите Inspector после проверки.

## Тест 3. Реальный поиск через TinyFish

Проверьте, что TINYFISH_API_KEY задан, затем в Inspector вызовите search_doctors:

~~~json
{
  "query": "невролог в Санкт-Петербурге, рейтинг от 4.8, стаж от 10 лет, приём до 5000 рублей"
}
~~~

Ожидается объект с doctors, count, search_notes и blocked_by_captcha_or_access. Проверьте, что profile_url ведёт на prodoctorov.ru, а пустые сведения не заменены догадками.

Затем возьмите точный profile_url из результата и вызовите:
1. inspect_doctor — профиль, образование, стаж, отзывы, цена и клиника.
2. check_availability — date_preference: ближайшие доступные даты.
3. prepare_booking — slot_description: точная дата и время из предыдущего результата.

Убедитесь, что prepare_booking только показывает форму/условия и не отправляет запись. Не вводите реальные персональные данные.

Каждый вызов TinyAgent расходует баланс и лимиты. Начните с одного кандидата; не запускайте массовый перебор.

## Тест 4. Авторизованные функции (опционально)

Для личного кабинета потребуется TinyProfile:
1. Создайте TinyProfile в TinyFish Dashboard или через TinyProfiles API.
2. Откройте setup session и самостоятельно войдите в ПроДокторов в браузере.
3. Сохраните профиль.
4. Установите TINYFISH_USE_PROFILE=true и при необходимости TINYFISH_PROFILE_ID.
5. Перезапустите MCP Inspector и вызовите check_existing_appointments.

Не передавайте пароль и одноразовые коды в ChatGPT или в проект. Если авторизация не доступна на тарифе, личные функции останутся недоступны.

Отмену проверяйте только на своей тестовой/ненужной записи. Сначала вызовите инструмент без подтверждения и убедитесь, что вернулся confirmation_required. Фактический вызов с confirm_cancellation=true разрешён только после явного согласия и точной сверки записи.

Документация TinyProfiles: https://docs.tinyfish.ai/tinyprofiles

## ChatGPT

Текущая версия — локальный MCP через STDIO. Она работает с MCP-клиентом, который может запускать локальный процесс. Сам по себе STDIO сервер не доступен облачному ChatGPT.

Для ChatGPT cloud потребуется удалённый MCP endpoint по HTTPS и поддерживаемый вашим аккаунтом способ подключения. Это отдельный этап; не выставляйте незащищённый endpoint в интернет.

## Ошибки и ограничения

- HTTP 401/403 — ключ, доступ, разрешения или тариф TinyFish.
- HTTP 402 — баланс/оплата TinyFish.
- HTTP 429 — лимит или параллелизм; подождите перед повтором.
- HTTP 5xx/timeout — временная ошибка; проверьте историю запусков, прежде чем повторять платный запрос.
- CAPTCHA, блокировка, недоступная страница или закрытые данные — остановиться, не обходить защиту.
- COMPLETED означает завершение run, а не успешную запись на приём.
- Этот MVP не отправляет финальную форму и не проводит оплату.

## Чек-лист

- [x] Шесть MCP-инструментов реализованы.
- [x] API key берётся из окружения.
- [x] Подготовка записи отделена от отправки формы.
- [x] Отмена имеет confirmation gate.
- [ ] Локальная установка и MCP Inspector на целевой машине.
- [ ] Live smoke-test с реальным TinyFish API key.
- [ ] Проверка фактического поиска и расписания на ПроДокторов.
- [ ] Проверка TinyProfile и личного кабинета (если требуется).
- [ ] HTTPS MCP transport для облачного ChatGPT (если нужен).
