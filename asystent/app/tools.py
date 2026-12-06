"""Narzędzia, z których korzysta agent. Wszystkie działają lokalnie na Raspberry Pi."""
import asyncio
import json
import urllib.parse

from . import notify
from .db import DB
from .gmail import Gmail


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name, "description": description, "strict": True,
        "input_schema": {"type": "object", "properties": properties,
                         "required": required, "additionalProperties": False},
    }


TOOLS = [
    _tool("search_email",
          "Przeszukuje skrzynkę Gmail użytkownika (tylko odczyt). Używa składni wyszukiwania Gmaila, "
          "np. 'is:unread newer_than:2d', 'from:allegro', 'faktura newer_than:30d'. Zwraca nadawcę, temat, "
          "datę, fragment treści i id wiadomości.",
          {"query": {"type": "string", "description": "Zapytanie w składni Gmaila"},
           "max_results": {"type": "integer", "description": "1-20, domyślnie 10"}},
          ["query", "max_results"]),
    _tool("read_email", "Czyta pełną treść jednej wiadomości po id zwróconym przez search_email.",
          {"id": {"type": "string"}}, ["id"]),
    _tool("shopping_list_show", "Pokazuje listę zakupów (z numerami id).", {}, []),
    _tool("shopping_list_add", "Dodaje pozycje do listy zakupów.",
          {"items": {"type": "array", "items": {"type": "object", "properties": {
              "item": {"type": "string"}, "note": {"type": "string", "description": "np. ilość, link, cena"}},
              "required": ["item", "note"], "additionalProperties": False}}},
          ["items"]),
    _tool("shopping_list_remove", "Usuwa pozycje z listy zakupów po id (np. gdy zostały kupione).",
          {"ids": {"type": "array", "items": {"type": "integer"}}}, ["ids"]),
    _tool("remember",
          "Zapisuje trwały fakt o użytkowniku lub jego preferencję (np. 'nosi buty 44', 'woli Lidla'). "
          "Używaj, gdy użytkownik o to prosi albo podaje coś wyraźnie trwałego.",
          {"fact": {"type": "string"}}, ["fact"]),
    _tool("forget", "Usuwa zapamiętany fakt po id.", {"id": {"type": "integer"}}, ["id"]),
    _tool("send_to_phone",
          "Wysyła powiadomienie na telefon użytkownika (widoczne też na zegarku). Opcjonalny link otwiera "
          "się po dotknięciu (np. oferta, strona). Używaj, gdy użytkownik chce coś dostać na telefon.",
          {"title": {"type": "string"}, "message": {"type": "string"},
           "url": {"type": "string", "description": "Pusty string, jeśli bez linku"}},
          ["title", "message", "url"]),
    _tool("send_navigation",
          "Wysyła na telefon powiadomienie, które po dotknięciu uruchamia nawigację Google Maps do celu.",
          {"destination": {"type": "string", "description": "Adres albo nazwa miejsca z miastem"},
           "mode": {"type": "string", "enum": ["driving", "walking", "bicycling", "transit"]}},
          ["destination", "mode"]),
]


def maps_link(destination: str, mode: str = "driving") -> str:
    q = urllib.parse.urlencode({"api": 1, "destination": destination, "travelmode": mode})
    return f"https://www.google.com/maps/dir/?{q}"


class ToolBox:
    def __init__(self, db: DB, gmail: Gmail | None):
        self.db, self.gmail = db, gmail

    async def run(self, name: str, args: dict) -> str:
        """Wykonuje narzędzie i zwraca wynik jako tekst (JSON). Wyjątki obsługuje wywołujący."""
        if name in ("search_email", "read_email") and self.gmail is None:
            raise RuntimeError("Gmail nie jest skonfigurowany (GMAIL_USER / GMAIL_APP_PASSWORD).")

        if name == "search_email":
            n = max(1, min(int(args.get("max_results") or 10), 20))
            mails = await asyncio.to_thread(self.gmail.search, args["query"], n)
            return json.dumps([m.short() for m in mails], ensure_ascii=False) if mails else "Brak wyników."
        if name == "read_email":
            mail = await asyncio.to_thread(self.gmail.read, args["id"])
            if not mail:
                return "Nie znaleziono wiadomości."
            return json.dumps(mail.short(chars=8000), ensure_ascii=False)
        if name == "shopping_list_show":
            items = self.db.shopping_list()
            return json.dumps(items, ensure_ascii=False) if items else "Lista zakupów jest pusta."
        if name == "shopping_list_add":
            ids = [self.db.shopping_add(i["item"], i.get("note", "")) for i in args["items"]]
            return f"Dodano {len(ids)} pozycji."
        if name == "shopping_list_remove":
            return f"Usunięto {self.db.shopping_remove(args['ids'])} pozycji."
        if name == "remember":
            return f"Zapamiętano (id {self.db.remember(args['fact'])})."
        if name == "forget":
            return "Usunięto." if self.db.forget(args["id"]) else "Nie ma takiego wpisu."
        if name == "send_to_phone":
            await notify.push(args["message"], title=args["title"], click_url=args.get("url") or None)
            return "Wysłano na telefon."
        if name == "send_navigation":
            url = maps_link(args["destination"], args.get("mode", "driving"))
            await notify.push(f"Dotknij, aby nawigować: {args['destination']}", title="Nawigacja",
                              click_url=url, tags=["round_pushpin"])
            return f"Wysłano nawigację: {url}"
        raise ValueError(f"Nieznane narzędzie: {name}")
