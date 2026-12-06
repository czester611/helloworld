"""Zadania w tle: sprawdzanie poczty, briefy o stałych porach, odbieranie pytań z ntfy."""
import asyncio
import datetime as dt
import json
import logging
from zoneinfo import ZoneInfo

import anthropic
import httpx

from . import notify
from .agent import Agent, triage_mails
from .config import settings
from .db import DB
from .gmail import Gmail

log = logging.getLogger("asystent")

MORNING_BRIEF = ("Przygotuj mój poranny brief (do 5 krótkich linii): ważne nieprzeczytane maile z ostatniej doby "
                 "(terminy płatności, paczki), dzisiejsza pogoda w mojej okolicy i przypomnienie o liście zakupów, "
                 "jeśli coś na niej jest. Pomiń sekcje, w których nic nie ma.")
EVENING_BRIEF = ("Przygotuj wieczorne podsumowanie (do 4 krótkich linii): co ważnego przyszło dziś na maila i "
                 "na co uważać jutro (terminy, odbiór paczek). Pomiń sekcje, w których nic nie ma.")


async def check_mail_once(client: anthropic.AsyncAnthropic, db: DB, gmail: Gmail) -> int:
    last = db.get("mail_last_uid")
    mails, top = await asyncio.to_thread(gmail.new_since, int(last) if last else None)
    db.set("mail_last_uid", str(top))
    if not mails:
        return 0
    important = await triage_mails(client, [m.short(chars=1500) for m in mails])
    for m in important:
        await notify.push(m["summary"], title="📧 Ważny mail", priority=4 if m["urgent"] else 3,
                          click_url=f"https://mail.google.com/mail/u/0/#all/{int(m['id']):x}",
                          tags=["email"])
    log.info("Poczta: %d nowych, %d ważnych", len(mails), len(important))
    return len(important)


async def mail_loop(client: anthropic.AsyncAnthropic, db: DB, gmail: Gmail) -> None:
    while True:
        try:
            await check_mail_once(client, db, gmail)
        except Exception:
            log.exception("Błąd sprawdzania poczty")
        await asyncio.sleep(settings.mail_check_minutes * 60)


def due_briefs(now: dt.datetime, times: str, db: DB) -> list[str]:
    """Zwraca godziny briefów, które powinny się teraz wykonać (raz dziennie każda, max 30 min spóźnienia)."""
    due = []
    for t in filter(None, (x.strip() for x in times.split(","))):
        hh, mm = map(int, t.split(":"))
        when = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        key = f"brief_done_{t}"
        if when <= now < when + dt.timedelta(minutes=30) and db.get(key) != now.date().isoformat():
            db.set(key, now.date().isoformat())
            due.append(t)
    return due


async def brief_loop(agent: Agent, db: DB) -> None:
    while True:
        try:
            now = dt.datetime.now(ZoneInfo(settings.timezone))
            for t in due_briefs(now, settings.brief_times, db):
                prompt = MORNING_BRIEF if int(t.split(":")[0]) < 12 else EVENING_BRIEF
                text = await agent.ask(prompt, source="brief", save=False)
                await notify.push(text, title="☀️ Poranny brief" if prompt is MORNING_BRIEF else "🌙 Podsumowanie dnia")
        except Exception:
            log.exception("Błąd briefu")
        await asyncio.sleep(60)


async def ntfy_inbox_loop(agent: Agent) -> None:
    """Pytania wysłane z aplikacji ntfy na temat NTFY_INBOX_TOPIC -> odpowiedź na NTFY_TOPIC."""
    url = f"{settings.ntfy_url}/{settings.ntfy_inbox_topic}/json"
    headers = {"Authorization": f"Bearer {settings.ntfy_token}"} if settings.ntfy_token else {}
    since = None
    while True:
        try:
            params = {"since": since} if since else {}
            async with httpx.AsyncClient(timeout=httpx.Timeout(10, read=None)) as http:
                async with http.stream("GET", url, params=params, headers=headers) as r:
                    r.raise_for_status()
                    async for line in r.aiter_lines():
                        if not line.strip():
                            continue
                        ev = json.loads(line)
                        if ev.get("event") != "message":
                            continue
                        since = ev["id"]
                        question = (ev.get("message") or "").strip()
                        if question:
                            asyncio.create_task(_answer(agent, question))
        except Exception as e:
            log.warning("ntfy inbox: %s - ponawiam za 10 s", e)
        await asyncio.sleep(10)


async def _answer(agent: Agent, question: str) -> None:
    try:
        answer = await agent.ask(question, source="ntfy")
    except Exception as e:
        log.exception("Błąd odpowiedzi")
        answer = f"Coś poszło nie tak: {e}"
    await notify.push(answer, title="🤖 Asystent")
