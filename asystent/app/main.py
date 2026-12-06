"""Serwer HTTP asystenta (dla zegarka i innych klientów) + start zadań w tle."""
import asyncio
import logging
import secrets
from contextlib import asynccontextmanager

import anthropic
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from .agent import Agent
from .config import settings
from .db import DB
from .gmail import Gmail
from .jobs import brief_loop, check_mail_once, mail_loop, ntfy_inbox_loop
from .tools import ToolBox

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("asystent")

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = DB(settings.db_path)
    gmail = Gmail(settings.gmail_user, settings.gmail_app_password) \
        if settings.gmail_user and settings.gmail_app_password else None
    client = anthropic.AsyncAnthropic()
    agent = Agent(client, db, ToolBox(db, gmail))
    state.update(db=db, gmail=gmail, client=client, agent=agent)

    tasks = [asyncio.create_task(brief_loop(agent, db))]
    if gmail:
        tasks.append(asyncio.create_task(mail_loop(client, db, gmail)))
    else:
        log.warning("Gmail nieskonfigurowany - sprawdzanie poczty wyłączone")
    if settings.ntfy_inbox_topic:
        tasks.append(asyncio.create_task(ntfy_inbox_loop(agent)))
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="Asystent", lifespan=lifespan)


def auth(authorization: str = Header(default="")) -> None:
    if not settings.api_token:
        raise HTTPException(503, "Ustaw API_TOKEN w .env")
    if not secrets.compare_digest(authorization, f"Bearer {settings.api_token}"):
        raise HTTPException(401, "Zły token")


class Ask(BaseModel):
    text: str
    source: str = "api"


@app.get("/health")
async def health():
    return {"ok": True, "gmail": state.get("gmail") is not None}


@app.post("/ask", dependencies=[Depends(auth)])
async def ask(body: Ask):
    return {"reply": await state["agent"].ask(body.text, source=body.source)}


@app.get("/shopping", dependencies=[Depends(auth)])
async def shopping():
    return {"items": state["db"].shopping_list()}


@app.post("/mail/check", dependencies=[Depends(auth)])
async def mail_check():
    if not state.get("gmail"):
        raise HTTPException(400, "Gmail nieskonfigurowany")
    return {"important": await check_mail_once(state["client"], state["db"], state["gmail"])}
