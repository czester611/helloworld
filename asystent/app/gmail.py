"""Gmail przez IMAP (tylko odczyt: SELECT readonly + BODY.PEEK, nic nie oznacza jako przeczytane)."""
import email
import email.header
import email.utils
import html
import imaplib
import re
from dataclasses import dataclass

IMAP_HOST = "imap.gmail.com"
_PEEK_BYTES = 60_000  # pobieramy tylko początek wiadomości, bez dużych załączników
_META_RE = re.compile(rb"UID (\d+)|X-GM-MSGID (\d+)")


@dataclass
class Mail:
    id: str        # X-GM-MSGID - stały identyfikator Gmaila
    uid: int       # UID w folderze, w którym go znaleziono
    sender: str
    subject: str
    date: str
    body: str

    def short(self, chars: int = 400) -> dict:
        return {"id": self.id, "from": self.sender, "subject": self.subject,
                "date": self.date, "snippet": self.body[:chars]}


def _decode(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for text, enc in email.header.decode_header(value):
        if isinstance(text, bytes):
            parts.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(text)
    return "".join(parts).strip()


def _html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return html.unescape(raw)


def _body_text(msg: email.message.Message) -> str:
    plain, htm = None, None
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_maintype() == "multipart" or part.get("Content-Disposition", "").startswith("attachment"):
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if part.get_content_type() == "text/plain" and plain is None:
            plain = text
        elif part.get_content_type() == "text/html" and htm is None:
            htm = text
    text = plain if plain and plain.strip() else _html_to_text(htm or "")
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t\r\f\v]+", " ", text)).strip()


def parse_fetch(data: list) -> list[Mail]:
    """Zamienia odpowiedź imaplib FETCH na listę Mail."""
    out = []
    for item in data:
        if not isinstance(item, tuple):
            continue
        meta, raw = item
        uid = gmid = None
        for m in _META_RE.finditer(meta):
            if m.group(1):
                uid = int(m.group(1))
            if m.group(2):
                gmid = m.group(2).decode()
        msg = email.message_from_bytes(raw)
        out.append(Mail(
            id=gmid or str(uid), uid=uid or 0,
            sender=_decode(msg.get("From")), subject=_decode(msg.get("Subject")),
            date=_decode(msg.get("Date")), body=_body_text(msg),
        ))
    return out


class Gmail:
    def __init__(self, user: str, app_password: str):
        self.user, self.password = user, app_password.replace(" ", "")

    def _connect(self) -> imaplib.IMAP4_SSL:
        imap = imaplib.IMAP4_SSL(IMAP_HOST)
        imap.login(self.user, self.password)
        return imap

    @staticmethod
    def _all_mail_folder(imap: imaplib.IMAP4_SSL) -> str:
        # Nazwa zależy od języka konta ("[Gmail]/All Mail", "[Gmail]/Wszystkie" ...), szukamy flagi \All
        _, folders = imap.list()
        for f in folders or []:
            line = f.decode(errors="replace")
            if "\\All" in line:
                return line.rsplit(' "/" ', 1)[-1].strip().strip('"')
        return "INBOX"

    @staticmethod
    def _fetch(imap: imaplib.IMAP4_SSL, uids: list[bytes]) -> list[Mail]:
        if not uids:
            return []
        _, data = imap.uid("FETCH", b",".join(uids), f"(UID X-GM-MSGID BODY.PEEK[]<0.{_PEEK_BYTES}>)")
        return parse_fetch(data)

    def new_since(self, last_uid: int | None, limit: int = 30) -> tuple[list[Mail], int]:
        """Nowe wiadomości w INBOX z UID > last_uid. Zwraca (maile, najwyższy UID).
        Przy pierwszym uruchomieniu (last_uid=None) tylko zapamiętuje pozycję."""
        imap = self._connect()
        try:
            imap.select("INBOX", readonly=True)
            _, data = imap.uid("SEARCH", None, "ALL")
            uids = [u for u in (data[0] or b"").split()]
            top = int(uids[-1]) if uids else 0
            if last_uid is None:
                return [], top
            new = [u for u in uids if int(u) > last_uid][-limit:]
            return self._fetch(imap, new), max(top, last_uid)
        finally:
            imap.logout()

    def search(self, query: str, limit: int = 10) -> list[Mail]:
        """Wyszukiwanie składnią Gmaila, np. 'from:allegro newer_than:7d'."""
        imap = self._connect()
        try:
            imap.select(f'"{self._all_mail_folder(imap)}"', readonly=True)
            imap.literal = query.encode("utf-8")
            _, data = imap.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
            uids = (data[0] or b"").split()[-limit:]
            mails = self._fetch(imap, uids)
            return list(reversed(mails))  # najnowsze najpierw
        finally:
            imap.logout()

    def read(self, gm_id: str) -> Mail | None:
        imap = self._connect()
        try:
            imap.select(f'"{self._all_mail_folder(imap)}"', readonly=True)
            _, data = imap.uid("SEARCH", None, "X-GM-MSGID", gm_id)
            uids = (data[0] or b"").split()
            mails = self._fetch(imap, uids[:1])
            return mails[0] if mails else None
        finally:
            imap.logout()
