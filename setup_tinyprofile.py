"""Create and save an authenticated TinyProfile through the official REST API.

This is a local, interactive helper. It never accepts or stores passwords, cookies,
or one-time codes. The user completes authentication in the remote browser.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import webbrowser
from urllib.parse import quote, urljoin, urlparse

import httpx
from dotenv import load_dotenv

API_BASE = "https://agent.tinyfish.ai/v1"
DEFAULT_LOGIN_URL = "https://prodoctorov.ru/profile/login/"
DEFAULT_TIMEOUT_SECONDS = 1800
HTTP_TIMEOUT_SECONDS = 90


def _validate_login_url(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if (
        parsed.scheme != "https"
        or not host
        or not (host == "prodoctorov.ru" or host.endswith(".prodoctorov.ru"))
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise ValueError("Разрешён только HTTPS URL на prodoctorov.ru или его поддомене")
    return url


def _post_json(path: str, payload: dict, api_key: str) -> dict:
    if not api_key.strip():
        raise RuntimeError("Не задан TINYFISH_API_KEY в локальном окружении или .env")
    try:
        response = httpx.post(
            f"{API_BASE}{path}",
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=HTTP_TIMEOUT_SECONDS,
            trust_env=False,
            follow_redirects=False,
        )
    except httpx.TimeoutException as exc:
        raise RuntimeError("TinyFish API: превышено время ожидания; проверьте состояние сессии перед повтором") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Сетевая ошибка TinyFish API: {type(exc).__name__}") from exc

    if not 200 <= response.status_code < 300:
        # Never include the response body: it may contain account/session details.
        raise RuntimeError(f"TinyFish API вернул HTTP {response.status_code}")
    if not response.content:
        return {}
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("TinyFish API вернул некорректный JSON") from exc
    if not isinstance(data, dict) or data.get("error") is not None:
        raise RuntimeError("TinyFish API вернул ошибку или неожиданный формат ответа")
    return data


def start_setup_session(
    profile_id: str,
    login_url: str,
    timeout_seconds: int,
    api_key: str,
) -> dict:
    if not profile_id.strip():
        raise ValueError("Укажите TINYFISH_PROFILE_ID существующего профиля")
    if not 5 <= timeout_seconds <= 86400:
        raise ValueError("timeout_seconds должен быть от 5 до 86400")
    login_url = _validate_login_url(login_url)
    path = f"/profiles/{quote(profile_id, safe='')}/setup-session"
    data = _post_json(
        path,
        {"url": login_url, "timeout_seconds": timeout_seconds},
        api_key,
    )
    session_id = data.get("session_id")
    cdp_url = data.get("cdp_url")
    base_url = data.get("base_url")
    if not all(isinstance(value, str) and value.strip() for value in (session_id, cdp_url, base_url)):
        raise RuntimeError("TinyFish не вернул полный setup-сеанс: требуются session_id, cdp_url и base_url")
    if urlparse(cdp_url).scheme not in ("ws", "wss") or urlparse(base_url).scheme != "https":
        raise RuntimeError("TinyFish вернул URL сеанса с неожиданной схемой")
    return {
        "session_id": session_id,
        "cdp_url": cdp_url,
        "base_url": base_url,
    }


def get_inspector_url(base_url: str, attempts: int = 20) -> str:
    """Resolve TinyFish's documented live DevTools inspector for a non-blank page."""
    base = base_url.rstrip("/") + "/"
    base_host = (urlparse(base_url).hostname or "").lower()
    for attempt in range(attempts):
        try:
            response = httpx.get(
                urljoin(base, "pages"),
                timeout=5,
                trust_env=False,
                follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Не удалось получить список страниц TinyFish: {type(exc).__name__}") from exc
        if not 200 <= response.status_code < 300:
            raise RuntimeError(f"TinyFish session pages вернул HTTP {response.status_code}")
        try:
            pages = response.json()
        except ValueError as exc:
            raise RuntimeError("TinyFish session pages вернул некорректный JSON") from exc
        if not isinstance(pages, list):
            raise RuntimeError("TinyFish session pages вернул неожиданный формат")
        page = next(
            (item for item in pages if isinstance(item, dict)
             and item.get("url") not in ("", "about:blank", "about:newtab")),
            None,
        )
        if page:
            raw_url = page.get("devtoolsFrontendUrl")
            if isinstance(raw_url, str) and raw_url.strip():
                inspector = urljoin(base, raw_url)
                parsed = urlparse(inspector)
                if parsed.scheme not in ("http", "https") or (parsed.hostname or "").lower() != base_host:
                    raise RuntimeError("TinyFish вернул DevTools inspector URL с неожиданным origin")
                return inspector
        if attempt + 1 < attempts:
            time.sleep(1)
    raise RuntimeError("TinyFish не опубликовал DevTools inspector для страницы входа")


def save_setup_session(profile_id: str, session_id: str, api_key: str) -> dict:
    if not profile_id.strip() or not session_id.strip():
        raise ValueError("Для сохранения нужны profile_id и session_id")
    path = f"/profiles/{quote(profile_id, safe='')}/save"
    return _post_json(path, {"session_id": session_id}, api_key)


def cancel_setup_session(profile_id: str, session_id: str, api_key: str) -> dict:
    """Cancel an unsaved setup browser and discard its temporary state."""
    if not profile_id.strip() or not session_id.strip():
        raise ValueError("Для отмены нужны profile_id и session_id")
    path = f"/profiles/{quote(profile_id, safe='')}/setup-session/cancel"
    return _post_json(path, {"session_id": session_id}, api_key)


def run_interactive(profile_id: str, login_url: str, timeout_seconds: int, api_key: str) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright не установлен. Выполните: "
            "python -m pip install -r setup-requirements.txt "
            "и затем python -m playwright install chromium"
        ) from exc

    login_url = _validate_login_url(login_url)
    session = start_setup_session(profile_id, login_url, timeout_seconds, api_key)
    saved = False
    print("TinyFish вернул управляемый setup-сеанс.")
    print("Открываю удалённый браузер через CDP; секреты и cookies не выводятся.")

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(session["cdp_url"])
            if not browser.contexts:
                raise RuntimeError("В CDP-сеансе отсутствует browser context")
            context = browser.contexts[0]
            # TinyFish starts the requested navigation asynchronously. Wait for its
            # non-blank target instead of racing it with a second page.goto().
            inspector = get_inspector_url(session["base_url"])
            page = next(
                (item for item in context.pages if item.url not in ("", "about:blank", "about:newtab")),
                None,
            )
            if page is None:
                raise RuntimeError("TinyFish не открыл целевую страницу в CDP-сеансе")
            try:
                page.wait_for_load_state("domcontentloaded", timeout=30000)
            except Exception:
                # The page can remain interactive even if a network-idle/load event
                # never arrives; the user can inspect it directly.
                pass
            # Do not print page URLs or titles: either may contain account or session data.
            print("Удалённый браузер готов; адрес страницы и данные аккаунта не выводятся.")
            if not webbrowser.open(inspector, new=2):
                raise RuntimeError("Не удалось открыть локальный DevTools inspector TinyFish")
            print("Открыл DevTools inspector удалённого браузера в локальном браузере.")
            print("В inspector перейдите к странице ПроДокторов и выполните вход вручную.")
            print("Не передавайте пароль или OTP в чат. После успешного входа откройте личный кабинет.")
            confirmation = input("Для сохранения состояния введите SAVE; для отказа — любое другое значение: ").strip()
            if confirmation != "SAVE":
                print("Сохранение отменено пользователем. Временный сеанс будет закрыт.")
                return
            current_host = (urlparse(page.url).hostname or "").lower().rstrip(".")
            if not (current_host == "prodoctorov.ru" or current_host.endswith(".prodoctorov.ru")):
                raise RuntimeError("Текущая страница не на домене ПроДокторов; состояние не сохранено")
            saved_result = save_setup_session(profile_id, session["session_id"], api_key)
            saved = True
            print("TinyFish принял запрос на сохранение setup-сеанса.")
            if saved_result:
                print("Ответ API получен. Проверьте signed_in_sites через список профилей.")
            else:
                print("API вернул успешный пустой ответ. Проверьте signed_in_sites через список профилей.")
    finally:
        if not saved:
            try:
                cancel_setup_session(profile_id, session["session_id"], api_key)
                print("Временный setup-сеанс закрыт; сохранённый профиль не изменён.")
            except Exception as exc:
                # Do not hide the original failure or print API response/session data.
                print(
                    "Не удалось подтвердить закрытие временного setup-сеанса "
                    f"({type(exc).__name__}); он может завершиться по тайм-ауту.",
                    file=sys.stderr,
                )


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Ручная настройка существующего TinyProfile через официальный API")
    parser.add_argument("--profile-id", default=os.getenv("TINYFISH_PROFILE_ID", ""))
    parser.add_argument("--url", default=os.getenv("PRODOCTOROV_LOGIN_URL", DEFAULT_LOGIN_URL))
    parser.add_argument("--timeout-seconds", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args(argv)
    try:
        run_interactive(args.profile_id, args.url, args.timeout_seconds, os.getenv("TINYFISH_API_KEY", ""))
    except (RuntimeError, ValueError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nПрервано. Не подтверждённая сессия не сохранялась.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
