from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

# Замените на ваши реальные ID из Polar.sh (Settings -> Identifiers / Benefits)
POLAR_ORG_ID = "00000000-0000-4000-8000-000000000000"
SINGLE_BENEFIT_ID = "00000000-0000-4000-8000-000000000001"
BUNDLE_BENEFIT_ID = "00000000-0000-4000-8000-000000000099"
PLACEHOLDER_PREFIX = "00000000-0000-4000-8000-"

POLAR_VALIDATE_URL = "https://api.polar.sh/v1/customer-portal/license-keys/validate"
CACHE_FILE = Path.home() / ".localknife" / "license.json"
OFFLINE_GRACE_SECONDS = 14 * 24 * 3600  # 14 дней работы без интернета


def _is_benefit_allowed(benefit_id: str | None) -> bool:
    # Если ID еще не настроены (стоят заглушки), принимаем любой granted-ключ организации
    if SINGLE_BENEFIT_ID.startswith(PLACEHOLDER_PREFIX) and BUNDLE_BENEFIT_ID.startswith(PLACEHOLDER_PREFIX):
        return True
    return benefit_id in {SINGLE_BENEFIT_ID, BUNDLE_BENEFIT_ID}


def is_pro_unlocked() -> bool:
    """Проверяет локальный кэш активной лицензии (SheetKnife или All-Access Bundle)."""
    if not CACHE_FILE.exists():
        return False
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        if data.get("status") != "granted":
            return False
        if (time.time() - data.get("checked_at", 0)) >= OFFLINE_GRACE_SECONDS:
            return False
        if data.get("key") == "DEV-PRO-UNLOCK":
            return os.getenv("LOCALKNIFE_DEV") == "1"
        return _is_benefit_allowed(data.get("benefit_id"))
    except Exception:
        return False


def activate_license_key(key: str) -> tuple[bool, str]:
    """Проверяет ключ через Polar.sh и сохраняет локально."""
    clean_key = key.strip()
    if not clean_key:
        return False, "Введите ключ лицензии."

    # Тестовый ключ работает только при запуске с LOCALKNIFE_DEV=1
    if clean_key == "DEV-PRO-UNLOCK" and os.getenv("LOCALKNIFE_DEV") == "1":
        _save_cache(clean_key, "granted", BUNDLE_BENEFIT_ID)
        return True, "Режим разработчика активирован!"

    try:
        resp = httpx.post(
            POLAR_VALIDATE_URL,
            json={"key": clean_key, "organization_id": POLAR_ORG_ID},
            timeout=10.0,
        )
        if resp.status_code == 200:
            payload = resp.json()
            benefit_id = payload.get("benefit_id")
            if payload.get("status") == "granted":
                if not _is_benefit_allowed(benefit_id):
                    return False, "Этот ключ относится к другому приложению LocalKnife."
                _save_cache(clean_key, "granted", benefit_id)
                return True, "Лицензия SheetKnife Pro / Bundle активирована!"
            return False, f"Статус ключа: {payload.get('status', 'неактивен')}"
        return False, "Ключ не найден или недействителен."
    except httpx.HTTPError as exc:
        return False, f"Ошибка сети при проверке ключа: {exc}"


def _save_cache(key: str, status: str, benefit_id: str | None) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(
        json.dumps(
            {"key": key, "status": status, "benefit_id": benefit_id, "checked_at": time.time()}
        ),
        encoding="utf-8",
    )
