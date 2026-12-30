"""MCP assistant for ProDoctorov powered by TinyFish TinyAgent."""
from __future__ import annotations

import json
import os
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from mcp.server.fastmcp import FastMCP

SITE_URL = "https://prodoctorov.ru"
TINYFISH_RUN_URL = "https://agent.tinyfish.ai/v1/automation/run"
mcp = FastMCP("prodoctorov-assistant")


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _doctor_url(value: str) -> str:
    parsed = urlparse(value.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (host == "prodoctorov.ru" or host.endswith(".prodoctorov.ru")):
        raise ValueError("Разрешены только HTTPS-ссылки на домене prodoctorov.ru")
    return value.strip()


def _run_tinyfish(url: str, goal: str, schema: dict[str, Any], *, authenticated: bool = False) -> dict[str, Any]:
    api_key = os.getenv("TINYFISH_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Не задан TINYFISH_API_KEY. Создайте ключ: https://agent.tinyfish.ai/api-keys")

    timeout = float(os.getenv("TINYFISH_TIMEOUT_SECONDS", "330"))
    payload: dict[str, Any] = {
        "url": url,
        "goal": goal,
        "output_schema": schema,
        "browser_profile": "lite",
        "agent_config": {"max_duration_seconds": 300},
    }
    if authenticated and _env_bool("TINYFISH_USE_PROFILE"):
        payload["use_profile"] = True
        profile_id = os.getenv("TINYFISH_PROFILE_ID", "").strip()
        if profile_id:
            payload["profile_id"] = profile_id

    try:
        response = httpx.post(
            TINYFISH_RUN_URL,
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=timeout,
        )
    except httpx.TimeoutException as exc:
        raise RuntimeError("Таймаут TinyFish: результат не подтверждён. Повторите позже.") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Сетевая ошибка TinyFish: {type(exc).__name__}") from exc

    if response.status_code in (401, 403):
        raise RuntimeError("TinyFish отклонил ключ или доступ. Проверьте API key, тариф и разрешения.")
    if response.status_code == 402:
        raise RuntimeError("TinyFish вернул HTTP 402: проверьте баланс/оплату аккаунта.")
    if response.status_code == 429:
        raise RuntimeError("TinyFish вернул HTTP 429: достигнут лимит запросов или параллелизма.")
    if response.status_code >= 500:
        raise RuntimeError(f"Временная ошибка TinyFish HTTP {response.status_code}.")
    if response.is_error:
        raise RuntimeError(f"TinyFish HTTP {response.status_code}: {response.text[:400]}")

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("TinyFish вернул невалидный JSON; результат не считается проверенным.") from exc

    status = str(data.get("status", "")).upper()
    if status not in {"COMPLETED", "SUCCESS", "SUCCEEDED"}:
        detail = data.get("error") or data.get("message") or "статус отсутствует"
        raise RuntimeError(f"TinyFish не подтвердил успешное завершение (status={status or 'unknown'}): {detail}")

    result = data.get("result")
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except ValueError as exc:
            raise RuntimeError("TinyFish вернул result, который не является JSON.") from exc
    if not isinstance(result, dict):
        raise RuntimeError("TinyFish вернул неожиданный формат result.")
    return result


def _number(value: Any) -> float | None:
    if value is None:
        return None
    match = re.search(r"\d+(?:[,.]\d+)?", str(value).replace("\u00a0", " "))
    if not match:
        return None
    try:
        return float(match.group().replace(",", "."))
    except ValueError:
        return None


def _score(doctor: dict[str, Any]) -> tuple[float, list[str]]:
    """Completeness/experience/review-volume heuristic, never a clinical quality score."""
    score = 0.0
    factors: list[str] = []
    rating = _number(doctor.get("rating"))
    reviews = _number(doctor.get("reviews_count"))
    years = _number(doctor.get("experience"))
    if rating is not None:
        score += max(0.0, min(rating, 5.0)) / 5 * 40
        factors.append(f"рейтинг {rating:g}/5")
    if reviews is not None:
        score += min(max(reviews, 0.0) / 100, 1) * 20
        factors.append(f"{int(reviews)} отзывов")
    if years is not None:
        score += min(max(years, 0.0) / 20, 1) * 20
        factors.append(f"стаж около {int(years)} лет")
    for field, label in (
        ("education", "образование указано"),
        ("qualification", "квалификация указана"),
        ("category_degree", "категория/степень указана"),
    ):
        value = doctor.get(field)
        if isinstance(value, str) and value.strip().lower() not in {"", "не указано", "нет данных", "не найдено"}:
            score += 20 / 3
            factors.append(label)
    return round(score, 1), factors


def _rank(doctors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for doctor in doctors:
        score, factors = _score(doctor)
        result.append({
            **doctor,
            "comparison_score": score,
            "score_factors": factors,
            "score_note": "Эвристика полноты данных, стажа и объёма отзывов; не оценка медицинской квалификации.",
        })
    return sorted(result, key=lambda item: item["comparison_score"], reverse=True)


DOCTOR_FIELDS = {
    "name": {"type": "string"},
    "specialty": {"type": "string"},
    "experience": {"type": "string"},
    "education": {"type": "string"},
    "qualification": {"type": "string"},
    "category_degree": {"type": "string"},
    "rating": {"type": "string"},
    "reviews_count": {"type": "string"},
    "review_summary": {"type": "string"},
    "price": {"type": "string"},
    "clinic": {"type": "string"},
    "address": {"type": "string"},
    "schedule": {"type": "string"},
    "profile_url": {"type": "string"},
}


@mcp.tool()
def search_doctors(query: str) -> dict[str, Any]:
    """Search ProDoctorov for doctors matching a natural-language request."""
    if not query.strip():
        raise ValueError("Укажите специальность, город и ограничения поиска.")
    limit = max(1, min(int(os.getenv("MAX_DOCTORS", "8")), 15))
    schema = {
        "type": "object",
        "properties": {
            "doctors": {"type": "array", "items": {"type": "object", "properties": DOCTOR_FIELDS, "required": ["name", "profile_url"]}},
            "search_notes": {"type": "string"},
            "blocked_by_captcha_or_access": {"type": "boolean"},
        },
        "required": ["doctors", "search_notes", "blocked_by_captcha_or_access"],
    }
    goal = f"""На сайте ПроДокторов выполни поиск по запросу пользователя: {query!r}.
Найди не более {limit} подходящих врачей. Используй только реально видимые сведения.
Для каждого собери ФИО, специальность, стаж, образование, квалификацию, категорию/учёную степень,
рейтинг, число отзывов, нейтральное резюме повторяющихся тем отзывов, цену, клинику, адрес,
расписание и абсолютную ссылку профиля. Не додумывай отсутствующие сведения.
Не регистрируй пользователя, не вводи персональные данные, не записывай и не оплачивай.
При CAPTCHA, блокировке или требовании доступа остановись и укажи это в search_notes; защиту не обходи."""
    data = _run_tinyfish(SITE_URL, goal, schema)
    doctors = [item for item in data.get("doctors", []) if isinstance(item, dict) and item.get("profile_url")]
    return {
        "doctors": _rank(doctors),
        "count": len(doctors),
        "search_notes": data.get("search_notes", ""),
        "blocked_by_captcha_or_access": bool(data.get("blocked_by_captcha_or_access", False)),
        "source": SITE_URL,
    }


@mcp.tool()
def inspect_doctor(profile_url: str) -> dict[str, Any]:
    """Read a public doctor profile and summarize available facts and review themes."""
    url = _doctor_url(profile_url)
    schema = {"type": "object", "properties": {**DOCTOR_FIELDS, "booking_url": {"type": "string"}, "payment_url": {"type": "string"}, "access_status": {"type": "string"}}, "required": ["name", "profile_url", "access_status"]}
    goal = """Изучи профиль врача и извлеки только фактически указанные сведения: ФИО, специальность, стаж,
образование, квалификацию, категорию/учёную степень, рейтинг, число отзывов, цену, клинику,
адрес, расписание, URL профиля, ссылку записи и оплаты (если показаны).
Кратко обобщи повторяющиеся темы отзывов, отделяя субъективные впечатления от проверяемых фактов.
Не делай выводов о клиническом качестве. Не записывай, не отменяй и не оплачивай.
При CAPTCHA или блокировке укажи access_status и остановись."""
    return _run_tinyfish(url, goal, schema)


@mcp.tool()
def check_availability(profile_url: str, date_preference: str = "ближайшие доступные даты") -> dict[str, Any]:
    """Check available appointment slots; never submit a booking."""
    url = _doctor_url(profile_url)
    schema = {"type": "object", "properties": {
        "doctor": {"type": "string"}, "clinic": {"type": "string"}, "status": {"type": "string"},
        "slots": {"type": "array", "items": {"type": "object", "properties": {
            "date": {"type": "string"}, "time": {"type": "string"}, "address": {"type": "string"},
            "price": {"type": "string"}, "booking_url": {"type": "string"},
        }, "required": ["date", "time"]}},
    }, "required": ["doctor", "slots", "status"]}
    goal = f"Проверь доступные слоты на {date_preference!r}. Верни дату, время, клинику, адрес, цену и ссылку записи, если видны. Не отправляй формы, не передавай персональные данные, не подтверждай запись и не оплачивай. При авторизации, CAPTCHA или блокировке остановись."
    return _run_tinyfish(url, goal, schema, authenticated=True)


@mcp.tool()
def prepare_booking(profile_url: str, slot_description: str) -> dict[str, Any]:
    """Prepare a booking path and inspect conditions; do not submit the form."""
    url = _doctor_url(profile_url)
    schema = {"type": "object", "properties": {
        "doctor": {"type": "string"}, "slot": {"type": "string"}, "clinic": {"type": "string"},
        "price": {"type": "string"}, "booking_url": {"type": "string"}, "requirements": {"type": "string"},
        "ready_for_user_confirmation": {"type": "boolean"}, "status": {"type": "string"},
    }, "required": ["doctor", "slot", "ready_for_user_confirmation", "status"]}
    goal = f"Проверь слот {slot_description!r}. Перейди только к просмотру формы и условий записи. Не отправляй форму, не вводи персональные данные, не подтверждай запись и не оплачивай. Верни врача, слот, клинику, цену, ссылку формы, требования и статус. При необходимости авторизации или CAPTCHA остановись."
    return _run_tinyfish(url, goal, schema, authenticated=True)


@mcp.tool()
def check_existing_appointments() -> dict[str, Any]:
    """Read appointments from the saved ProDoctorov session, if configured."""
    schema = {"type": "object", "properties": {
        "appointments": {"type": "array", "items": {"type": "object", "properties": {
            "doctor": {"type": "string"}, "date": {"type": "string"}, "time": {"type": "string"},
            "clinic": {"type": "string"}, "status": {"type": "string"}, "appointment_url": {"type": "string"},
        }, "required": ["status"]}},
        "access_status": {"type": "string"},
    }, "required": ["appointments", "access_status"]}
    goal = "Открой личный кабинет ПроДокторов в сохранённой сессии и прочитай записи: врач, дата, время, клиника, статус, ссылка. Ничего не меняй. Если нет авторизации или доступа, остановись и сообщи access_status. Не запрашивай пароль/код и не обходи CAPTCHA."
    return _run_tinyfish(SITE_URL, goal, schema, authenticated=True)


@mcp.tool()
def cancel_appointment(appointment_description: str, confirm_cancellation: bool = False) -> dict[str, Any]:
    """Cancel one exactly matched appointment only after explicit user confirmation."""
    if not appointment_description.strip():
        raise ValueError("Укажите врача, дату и время записи.")
    if not confirm_cancellation:
        return {
            "status": "confirmation_required",
            "message": "Отмена не выполнялась. Сначала покажите найденную запись пользователю и получите явное согласие. Только затем повторите вызов с confirm_cancellation=true.",
        }
    schema = {"type": "object", "properties": {
        "doctor": {"type": "string"}, "date": {"type": "string"},
        "status": {"type": "string"}, "confirmation_details": {"type": "string"},
    }, "required": ["status", "confirmation_details"]}
    goal = f"""В авторизованном личном кабинете найди ровно запись: {appointment_description!r}.
Пользователь явно подтвердил отмену. Сверь врача, дату и время. Если совпадений нет или их больше одного,
ничего не отменяй. Если ровно одно совпадение, выполни отмену и проверь, что сайт явно показал статус отмены.
При дополнительном подтверждении, CAPTCHA или вводе кода остановись и передай управление пользователю."""
    return _run_tinyfish(SITE_URL, goal, schema, authenticated=True)


if __name__ == "__main__":
    mcp.run()
