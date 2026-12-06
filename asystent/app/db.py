"""Prosta baza SQLite: stan, lista zakupów, pamięć, historia rozmów."""
import sqlite3
import threading
import time

_SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS shopping (
    id INTEGER PRIMARY KEY, item TEXT NOT NULL, note TEXT DEFAULT '', added_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS memory (
    id INTEGER PRIMARY KEY, fact TEXT NOT NULL, added_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, question TEXT NOT NULL,
    answer TEXT NOT NULL, at REAL NOT NULL);
"""


class DB:
    def __init__(self, path: str):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(_SCHEMA)

    def _exec(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self._conn.execute(sql, args)
            rows = cur.fetchall()
            self._conn.commit()
            return rows

    # kv
    def get(self, key: str, default: str | None = None) -> str | None:
        rows = self._exec("SELECT value FROM kv WHERE key=?", (key,))
        return rows[0]["value"] if rows else default

    def set(self, key: str, value: str) -> None:
        self._exec("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, value))

    # lista zakupów
    def shopping_add(self, item: str, note: str = "") -> int:
        self._exec("INSERT INTO shopping(item,note,added_at) VALUES(?,?,?)", (item.strip(), note, time.time()))
        return self._exec("SELECT last_insert_rowid() AS id")[0]["id"]

    def shopping_list(self) -> list[dict]:
        return [dict(r) for r in self._exec("SELECT id,item,note FROM shopping ORDER BY id")]

    def shopping_remove(self, ids: list[int]) -> int:
        n = 0
        for i in ids:
            n += len(self._exec("DELETE FROM shopping WHERE id=? RETURNING id", (i,)))
        return n

    # pamięć
    def remember(self, fact: str) -> int:
        self._exec("INSERT INTO memory(fact,added_at) VALUES(?,?)", (fact.strip(), time.time()))
        return self._exec("SELECT last_insert_rowid() AS id")[0]["id"]

    def memories(self) -> list[dict]:
        return [dict(r) for r in self._exec("SELECT id,fact FROM memory ORDER BY id")]

    def forget(self, mem_id: int) -> bool:
        return bool(self._exec("DELETE FROM memory WHERE id=? RETURNING id", (mem_id,)))

    # historia
    def add_history(self, source: str, question: str, answer: str) -> None:
        self._exec("INSERT INTO history(source,question,answer,at) VALUES(?,?,?,?)",
                   (source, question, answer, time.time()))

    def recent_history(self, limit: int = 6) -> list[dict]:
        rows = self._exec("SELECT question,answer,at FROM history ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in reversed(rows)]
