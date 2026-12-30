# ProDoctorov Assistant

Автономный MCP-сервер для ПроДокторов: поиск врачей, анализ профилей, проверка расписания, просмотр личных записей, запись, отмена и оплата.

## Подробная инструкция

[Инструкция использования на русском](docs/ProDoctorov_Assistant_User_Guide_RU.md): установка, TinyFish, настройка MCP-клиента, примеры запросов, подтверждения и решение ошибок.

## Критические действия

Запись, отмена и оплата разделены на два этапа:
1. prepare_* готовит действие и возвращает точные сведения + одноразовый токен. Финальная отправка не выполняется.
2. Ассистент показывает пользователю врача/дату/время/условия или получателя/сумму/назначение и запрашивает явное согласие.
3. Только после согласия вызывается соответствующий confirm_*.
4. Токен привязан к типу действия, действует 10 минут и может быть использован один раз. Оплата требует отдельного согласия.

Поиск и чтение публичных страниц не требуют подтверждения.

Перед выдачей токена сервер проверяет полноту сведений. Для записи дата передаётся как `YYYY-MM-DD` или `DD.MM.YYYY`, время — `H:MM` или `HH:MM`; возвращённые дата, время и имя пациента должны совпасть с запросом. Телефон маскируется локально. Для отмены требуется ровно одна подходящая запись, для оплаты — получатель, сумма, валюта, назначение и метод. Неполные или противоречивые сведения не дают токен.

Итоговый `status` инструмента различает `confirmed`, `unconfirmed`, `changed`, `blocked` и `not_completed`. Сообщать об успехе можно только при `confirmed` с подтверждением сайта; для записи и оплаты также обязателен номер записи или транзакции. При `unconfirmed` или сетевой ошибке сначала проверьте фактическое состояние на сайте, прежде чем повторять действие.

## Установка (Windows PowerShell)

```powershell
Set-Location C:\Tools\prodoctorov-assistant
py -3.11 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:TINYFISH_API_KEY = "YOUR_KEY"
$env:TINYFISH_PROFILE_ID = "" # для публичного поиска; ID профиля нужен для личных действий
& .\.venv\Scripts\python.exe server.py
```

## macOS / Linux

```bash
cd ~/Tools/prodoctorov-assistant
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export TINYFISH_API_KEY="YOUR_KEY"
export TINYFISH_PROFILE_ID="" # для публичного поиска; ID профиля нужен для личных действий
python server.py
```

API key: https://agent.tinyfish.ai/api-keys. Для личного кабинета и действий создайте TinyProfile в TinyFish и авторизуйте его самостоятельно. Пароли и одноразовые коды не передавайте в чат.

Сервер не загружает `.env` автоматически. Переменные выше действуют в текущем терминале; клиенту передайте их через его настройку `env`. После изменений перезапустите MCP-сервер.

Ручной запуск выше служит проверкой старта: stdio-процесс ждёт служебные сообщения и не открывает окно чата. Остановите его через `Ctrl+C`; при работе через MCP-клиент новый процесс запустит сам клиент.

## MCP client

Подключите локальный stdio-сервер в MCP-клиенте:

```json
{
  "mcpServers": {
    "prodoctorov-assistant": {
      "command": "C:/Tools/prodoctorov-assistant/.venv/Scripts/python.exe",
      "args": ["C:/Tools/prodoctorov-assistant/server.py"],
      "env": {
        "TINYFISH_API_KEY": "YOUR_KEY",
        "TINYFISH_PROFILE_ID": "",
        "TINYFISH_TIMEOUT_SECONDS": "150",
        "MAX_DOCTORS": "8"
      }
    }
  }
}
```

Это JSON-пример для клиентов с форматом `mcpServers`, например Claude Desktop. Для ChatGPT Desktop / Codex используйте настройки STDIO или TOML из [инструкции](docs/ProDoctorov_Assistant_User_Guide_RU.md). Замените пути и ключ, затем перезапустите клиент. Для первого публичного поиска ID профиля можно оставить пустым; для личных действий укажите авторизованный TinyProfile.

Для частного подключения облачного ChatGPT доступен [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels), поддерживающий stdio и HTTP. Отдельный HTTPS MCP endpoint — другой вариант. В репозитории сейчас реализован stdio-сервер; клиентское подключение и туннель требуют отдельной настройки. Публичное распространение плагина требует публичного HTTPS endpoint.

## Инструменты

- search_doctors, inspect_doctor, check_availability
- check_existing_appointments
- prepare_booking → confirm_booking
- prepare_cancellation → confirm_cancellation
- prepare_payment → confirm_payment

Подробный алгоритм поведения ассистента и формулировки подтверждений: CHATGPT_INSTRUCTIONS.md. Спецификация и ограничения: SPEC.md, SECURITY.md.

## Проверка

```bash
python -m compileall -q server.py tests
python -m unittest discover -s tests -v
```

Тесты используют настоящий FastMCP, включая запуск отдельного stdio-процесса, обмен MCP-сообщениями и завершение процесса. Внешние ответы подменяются тестовыми; реальные вызовы TinyFish, авторизация профиля и действия на сайте требуют отдельной live-проверки. Результаты локального прогона: SECURITY_AUDIT_REPORT.md.

TinyFish является внешним обработчиком: содержимое страниц, данные форм и сессия могут передаваться ему. См. SECURITY.md. Успешное завершение агента не доказывает создание записи/оплату — требуется явное подтверждение сайта.
