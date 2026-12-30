# ProDoctorov Assistant

Автономный MCP-сервер для ПроДокторов: поиск врачей, анализ профилей, проверка расписания, просмотр личных записей, запись, отмена и оплата.

## Критические действия

Запись, отмена и оплата разделены на два этапа:
1. prepare_* готовит действие и возвращает точные сведения + одноразовый токен. Финальная отправка не выполняется.
2. Ассистент показывает пользователю врача/дату/время/условия или получателя/сумму/назначение и запрашивает явное согласие.
3. Только после согласия вызывается соответствующий confirm_*.
4. Токен привязан к типу действия, действует 10 минут и может быть использован один раз. Оплата требует отдельного согласия.

Поиск и чтение публичных страниц не требуют подтверждения.

## Установка (Windows PowerShell)

```powershell
cd C:\Tools\prodoctorov-assistant
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
$env:TINYFISH_API_KEY = "YOUR_KEY"
$env:TINYFISH_PROFILE_ID = "YOUR_PROFILE_ID" # только для личного кабинета и действий
python server.py
```

## macOS / Linux

```bash
cd ~/Tools/prodoctorov-assistant
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export TINYFISH_API_KEY="YOUR_KEY"
export TINYFISH_PROFILE_ID="YOUR_PROFILE_ID" # только для личного кабинета и действий
python server.py
```

API key: https://agent.tinyfish.ai/api-keys. Browser Context Profile создайте в TinyFish и авторизуйте самостоятельно. Пароли и одноразовые коды не передавайте в чат.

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
        "TINYFISH_PROFILE_ID": "YOUR_PROFILE_ID"
      }
    }
  }
}
```

Перезапустите клиент. Локальный stdio MCP не подключается напрямую к облачному ChatGPT; для ChatGPT cloud требуется отдельно развернутый HTTPS MCP endpoint.

## Инструменты

- search_doctors, inspect_doctor, check_availability
- check_existing_appointments
- prepare_booking → confirm_booking
- prepare_cancellation → confirm_cancellation
- prepare_payment → confirm_payment

Подробный алгоритм поведения ассистента и формулировки подтверждений: CHATGPT_INSTRUCTIONS.md. Спецификация и ограничения: SPEC.md, SECURITY.md.

## Проверка

```bash
python -m py_compile server.py tests/test_server.py
python -m unittest discover -s tests -v
```

Unit-тесты не заменяют live-тест TinyFish и сайта. TinyFish является внешним обработчиком: содержимое страниц, данные форм и сессия могут передаваться ему. См. SECURITY.md. Успешное завершение агента не доказывает создание записи/оплату — требуется явное подтверждение сайта.
