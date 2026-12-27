"""Run from the operator's PC. Keep the existing bot credentials off hosted CI."""

import json
import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values

URL = "https://48-102-170-123.sslip.io/health/ready"


def probe() -> bool:
    try:
        response = httpx.get(URL, timeout=10)
        return response.status_code == 200 and response.json() == {"status": "ok"}
    except (httpx.HTTPError, ValueError):
        return False


def alert(env: Path, owner: int, down: bool) -> bool:
    token = dotenv_values(env).get("BOT_TOKEN")
    if not token:
        return False
    message = (
        "⚠️ Планировщик не прошёл три проверки с вашего компьютера. "
        "Проверьте доступность API, подключение и журнал planner-monitor."
        if down
        else "✅ Планировщик снова отвечает. Проверка сервисов прошла."
    )
    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": owner, "text": message},
            timeout=10,
        )
        return response.status_code == 200 and response.json().get("ok") is True
    except (httpx.HTTPError, ValueError):
        return False


def run(state: Path, env: Path, owner: int) -> int:
    previous = json.loads(state.read_text()) if state.exists() else {}
    misses = 0 if probe() else min(3, previous.get("misses", 0) + 1)
    notified = previous.get("notified", False)
    failed = False
    if (misses == 3 and not notified) or (misses == 0 and notified):
        if alert(env, owner, misses == 3):
            notified = not notified
        else:
            failed = True
    temp = state.with_suffix(".tmp")
    temp.write_text(json.dumps({"misses": misses, "notified": notified}))
    temp.replace(state)
    return int(failed)


if __name__ == "__main__":
    sys.exit(run(Path(__file__).with_name("state.json"), Path(sys.argv[1]), int(sys.argv[2])))
