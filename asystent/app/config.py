"""Konfiguracja z zmiennych środowiskowych (.env)."""
import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


@dataclass(frozen=True)
class Settings:
    # Claude
    model: str = field(default_factory=lambda: os.environ.get("ASSISTANT_MODEL", "claude-opus-5-5"))
    triage_model: str = field(default_factory=lambda: os.environ.get("TRIAGE_MODEL", "claude-opus-5-5"))
    effort: str = field(default_factory=lambda: os.environ.get("ASSISTANT_EFFORT", "medium"))
    web_search: bool = field(default_factory=lambda: os.environ.get("WEB_SEARCH", "1") == "1")

    # Ty
    user_name: str = field(default_factory=lambda: os.environ.get("USER_NAME", ""))
    timezone: str = field(default_factory=lambda: os.environ.get("TZ", "Europe/Warsaw"))
    profile: str = field(default_factory=lambda: os.environ.get("USER_PROFILE", ""))
    mail_rules: str = field(default_factory=lambda: os.environ.get(
        "MAIL_RULES",
        "Ważne: faktury i terminy płatności, urzędy, bank, przesyłki/kurierzy, "
        "wiadomości pisane osobiście do mnie przez ludzi, sprawy pilne. "
        "Nieważne: newslettery, reklamy, promocje, powiadomienia z social media.",
    ))

    # Gmail (IMAP + hasło aplikacji)
    gmail_user: str = field(default_factory=lambda: os.environ.get("GMAIL_USER", ""))
    gmail_app_password: str = field(default_factory=lambda: os.environ.get("GMAIL_APP_PASSWORD", ""))
    mail_check_minutes: int = field(default_factory=lambda: _int("MAIL_CHECK_MINUTES", 15))

    # ntfy
    ntfy_url: str = field(default_factory=lambda: os.environ.get("NTFY_URL", "https://ntfy.sh").rstrip("/"))
    ntfy_topic: str = field(default_factory=lambda: os.environ.get("NTFY_TOPIC", ""))
    ntfy_inbox_topic: str = field(default_factory=lambda: os.environ.get("NTFY_INBOX_TOPIC", ""))
    ntfy_token: str = field(default_factory=lambda: os.environ.get("NTFY_TOKEN", ""))

    # Briefy, np. "07:00,21:00" (puste = wyłączone)
    brief_times: str = field(default_factory=lambda: os.environ.get("BRIEF_TIMES", "07:00,21:00"))

    # API serwera (zegarek / inne klienty)
    api_token: str = field(default_factory=lambda: os.environ.get("API_TOKEN", ""))
    db_path: str = field(default_factory=lambda: os.environ.get("DB_PATH", "/data/asystent.db"))


settings = Settings()
