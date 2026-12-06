"""Powiadomienia przez ntfy (telefon -> automatycznie też zegarek)."""
import httpx

from .config import settings


async def push(message: str, title: str = "Asystent", priority: int = 3,
               click_url: str | None = None, tags: list[str] | None = None,
               topic: str | None = None) -> None:
    topic = topic or settings.ntfy_topic
    if not topic:
        print(f"[ntfy wyłączony] {title}: {message}")
        return
    # Publikacja JSON-em: pełne wsparcie polskich znaków w tytule i przyciskach
    payload: dict = {"topic": topic, "message": message, "title": title, "priority": priority}
    if click_url:
        payload["click"] = click_url
        payload["actions"] = [{"action": "view", "label": "Otwórz", "url": click_url}]
    if tags:
        payload["tags"] = tags
    headers = {"Authorization": f"Bearer {settings.ntfy_token}"} if settings.ntfy_token else {}
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.post(settings.ntfy_url, json=payload, headers=headers)
        r.raise_for_status()
