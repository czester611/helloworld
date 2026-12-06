# Asystent: osobisty agent AI na Raspberry Pi

Asystent działa cały czas na Twoim Raspberry Pi i korzysta z Claude. Telefon dostaje od niego powiadomienia przez ntfy, a zegarek Amazfit pokazuje je automatycznie.

## Co potrafi (etap 1)

| Funkcja | Jak to działa |
|---|---|
| 📧 **Ważne maile** | Co 15 min sprawdza Gmaila i wysyła powiadomienie tylko o ważnych wiadomościach (faktury, paczki, urzędy, ludzie). Poczta jest tylko czytana: maile nie zmieniają statusu na przeczytane. |
| 💬 **Pytania** | Piszesz w aplikacji ntfy, np. „czy przyszła faktura z PGE?”, „znajdź na Allegro słuchawki do biegania do 300 zł”, i dostajesz odpowiedź jako powiadomienie. |
| 🛒 **Lista zakupów** | „Dodaj mleko i baterie AA”, „co mam kupić?”, „kupiłem mleko”. |
| 📍 **Nawigacja** | „Wyślij mi nawigację do Castoramy na Bielanach”. Na telefon przychodzi powiadomienie, które po dotknięciu otwiera Google Maps. |
| ☀️ **Briefy** | O 7:00 i 21:00 dostajesz podsumowanie: ważne maile, pogodę i listę zakupów. |
| 🧠 **Pamięć** | „Zapamiętaj, że noszę buty 44”. Asystent bierze to pod uwagę w kolejnych odpowiedziach. |

Asystent **niczego nie kupuje, nie wysyła maili i nie usuwa wiadomości**. Może tylko czytać, szukać, zapisywać na listę zakupów i wysyłać Ci powiadomienia.

## Instalacja na Raspberry Pi

Potrzebujesz Raspberry Pi z 64-bitowym systemem, Dockera i Tailscale.

1. **Klucz Claude API.** Utwórz go na [console.anthropic.com](https://console.anthropic.com) w zakładce API Keys. To osobne konto od subskrypcji Claude.ai, rozliczane według zużycia.
2. **Hasło aplikacji Gmail.** Włącz weryfikację dwuetapową na koncie Google, a potem wygeneruj hasło na stronie [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. **Konfiguracja:**
   ```bash
   git clone <to-repo> && cd helloworld/asystent
   cp .env.example .env
   nano .env            # uzupełnij klucz, Gmail, nazwy tematów (losowe!), API_TOKEN
   docker compose up -d --build
   docker compose logs -f asystent
   ```
   Losowe nazwy tematów wygenerujesz poleceniem `openssl rand -hex 8`.
4. **Telefon:**
   - Zainstaluj aplikację **ntfy** (Android lub iOS) i włącz Tailscale na telefonie.
   - W aplikacji ntfy dodaj subskrypcję tematu `NTFY_TOPIC` na serwerze `http://<nazwa-pi-w-tailscale>:8090`.
   - Na Androidzie włącz w ustawieniach ntfy opcję *Instant delivery*.
   - W aplikacji **Zepp** włącz powiadomienia z ntfy, żeby trafiały na zegarek.
5. **Pytania:** w aplikacji ntfy dodaj też temat `NTFY_INBOX_TOPIC` i wysyłaj w nim wiadomości (ikona ołówka). Odpowiedź przyjdzie na `NTFY_TOPIC`.

> **iPhone:** własny serwer ntfy dostarcza na iOS powiadomienia z opóźnieniem. Jeśli używasz iPhone'a, daj znać, a zmienimy konfigurację.

## API (dla aplikacji na zegarek w etapie 4)

Wszystkie żądania wymagają nagłówka `Authorization: Bearer <API_TOKEN>`. Serwer jest dostępny tylko przez Tailscale.

```bash
curl -X POST http://raspberrypi:8080/ask -H "Authorization: Bearer $API_TOKEN" \
     -H "Content-Type: application/json" -d '{"text":"Czy mam jakieś ważne maile?"}'
```

| Endpoint | Opis |
|---|---|
| `POST /ask` | `{"text": "..."}` → `{"reply": "..."}` |
| `GET /shopping` | lista zakupów |
| `POST /mail/check` | sprawdza pocztę od razu |
| `GET /health` | stan serwera |

## Koszty

- **Model `claude-opus-5-5`:** kosztuje 4 $ za milion tokenów wejściowych i 20 $ za milion wyjściowych.
- **Sprawdzanie poczty co 15 minut:** model jest wywoływany tylko wtedy, gdy przyszły nowe maile.
- **Taniej:** ustaw `TRIAGE_MODEL=claude-haiku-5-5`. Do samej oceny, czy mail jest ważny, w zupełności wystarczy.
- **Wyszukiwanie w sieci:** płatne osobno, za liczbę wyszukiwań.
- **Kontrola wydatków:** limit ustawisz w console.anthropic.com w sekcji Limits.

## Bezpieczeństwo

- **Pliki `.env` i `data/`** nie trafiają do repozytorium (są w `.gitignore`).
- **Tailscale:** porty 8080 i 8090 udostępniaj tylko w tailnecie, bez przekierowania portów na routerze.
- **Hasło aplikacji Gmail** daje pełny dostęp do poczty, mimo że kod tylko ją czyta. Trzymaj `.env` z uprawnieniami `chmod 600`. Hasło możesz w każdej chwili unieważnić na stronie Google.
- **Treść maili** jest traktowana jako dane, a nie polecenia. Nawet podstępny mail nie skłoni asystenta do niczego nieodwracalnego, bo asystent nie ma takich narzędzi.

## Plan dalszych etapów

2. **Zakupy:** Allegro API (wyszukiwanie ofert, pilnowanie cen).
3. **Lokalizacja:** najbliższe sklepy według Twojej pozycji, dopasowanie do listy zakupów.
4. **Zegarek:** aplikacja Zepp OS z przyciskami i (opcjonalnie) głosem, korzystająca z `/ask`.

## Testy

```bash
pip install -r requirements.txt pytest && python -m pytest -q tests
```
