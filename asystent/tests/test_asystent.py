import asyncio
import datetime as dt
import json
from types import SimpleNamespace as NS

from app import agent as agent_mod
from app.db import DB
from app.gmail import parse_fetch
from app.jobs import due_briefs
from app.tools import ToolBox, maps_link


def test_db_shopping_and_memory(tmp_path):
    db = DB(str(tmp_path / "t.db"))
    a = db.shopping_add("mleko", "2 l")
    db.shopping_add("baterie AA")
    assert [i["item"] for i in db.shopping_list()] == ["mleko", "baterie AA"]
    assert db.shopping_remove([a]) == 1
    m = db.remember("woli Lidla")
    assert db.memories()[0]["fact"] == "woli Lidla"
    assert db.forget(m) and not db.memories()


def test_parse_fetch_multipart_and_encoded_headers():
    raw = (b"From: =?UTF-8?Q?PGE_Obr=C3=B3t?= <faktury@pge.pl>\r\n"
           b"Subject: =?UTF-8?B?RmFrdHVyYSB6YSBncnVkemll?=\r\n"
           b"Date: Fri, 4 Dec 2026 10:00:00 +0100\r\nMIME-Version: 1.0\r\n"
           b"Content-Type: multipart/alternative; boundary=XX\r\n\r\n"
           b"--XX\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>Kwota <b>214 z\xc5\x82</b></p>\r\n--XX--\r\n")
    data = [(b"1 (UID 42 X-GM-MSGID 1789 BODY[]<0> {300}", raw), b")"]
    [m] = parse_fetch(data)
    assert (m.uid, m.id) == (42, "1789")
    assert m.subject == "Faktura za grudzie"
    assert "PGE Obrót" in m.sender
    assert "Kwota 214 zł" in " ".join(m.body.split())


def test_due_briefs_once_per_day(tmp_path):
    db = DB(str(tmp_path / "t.db"))
    now = dt.datetime(2026, 12, 6, 7, 5)
    assert due_briefs(now, "07:00,21:00", db) == ["07:00"]
    assert due_briefs(now, "07:00,21:00", db) == []
    assert due_briefs(dt.datetime(2026, 12, 6, 8, 0), "07:00", db) == []


def test_maps_link():
    assert maps_link("Lidl, Puławska 1 Warszawa", "walking") == (
        "https://www.google.com/maps/dir/?api=1&destination=Lidl%2C+Pu%C5%82awska+1+Warszawa&travelmode=walking")


class FakeMessages:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    async def create(self, **kw):
        self.calls.append(kw)
        return self.responses.pop(0)


def _client(responses):
    msgs = FakeMessages(responses)
    return NS(beta=NS(messages=msgs)), msgs


def test_agent_runs_tool_then_answers(tmp_path):
    db = DB(str(tmp_path / "t.db"))
    client, msgs = _client([
        NS(stop_reason="tool_use", content=[
            NS(type="tool_use", id="t1", name="shopping_list_add",
               input={"items": [{"item": "mleko", "note": ""}]})]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="Dodałem mleko.")]),
    ])
    a = agent_mod.Agent(client, db, ToolBox(db, None))
    assert asyncio.run(a.ask("dodaj mleko")) == "Dodałem mleko."
    assert db.shopping_list()[0]["item"] == "mleko"
    second = msgs.calls[1]["messages"]
    assert second[-2]["content"][0] == {"type": "tool_result", "tool_use_id": "t1", "content": "Dodano 1 pozycji."}
    assert db.recent_history()[0]["answer"] == "Dodałem mleko."


def test_agent_tool_error_is_returned_to_model(tmp_path):
    db = DB(str(tmp_path / "t.db"))
    client, msgs = _client([
        NS(stop_reason="tool_use", content=[NS(type="tool_use", id="t1", name="search_email",
                                               input={"query": "x", "max_results": 5})]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="Brak dostępu do poczty.")]),
    ])
    a = agent_mod.Agent(client, db, ToolBox(db, None))
    asyncio.run(a.ask("maile?"))
    result = msgs.calls[1]["messages"][-2]["content"][0]
    assert result["is_error"] is True and "Gmail" in result["content"]


def test_triage_ignores_unknown_ids():
    payload = {"important": [{"id": "1", "summary": "Faktura PGE 214 zł do 12.12", "urgent": False},
                             {"id": "999", "summary": "wymyślony", "urgent": True}]}
    client, _ = _client([NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(payload))])])
    out = asyncio.run(agent_mod.triage_mails(client, [{"id": "1", "subject": "Faktura"}]))
    assert [m["id"] for m in out] == ["1"]
