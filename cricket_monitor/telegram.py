"""Minimal Telegram Bot API client; never expose the bot token in exceptions."""
import json
import urllib.error
import urllib.parse
import urllib.request


class TelegramError(RuntimeError):
    pass


class TelegramClient:
    def __init__(self, token: str, chat_id: str, timeout: int = 20):
        if not token or not chat_id:
            raise ValueError("Telegram token and chat ID are required.")
        self.token, self.chat_id, self.timeout = token, str(chat_id), timeout

    def _call(self, method: str, payload: dict) -> dict:
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        data = urllib.parse.urlencode(payload).encode()
        request = urllib.request.Request(url, data=data, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
                description = str(body.get("description") or "Telegram HTTP error")
            except Exception:
                description = "Telegram returned an unreadable HTTP error"
            # Do not include the exception itself: urllib errors can contain the token URL.
            raise TelegramError(f"Telegram {method} failed (HTTP {exc.code}): {description}") from None
        except Exception as exc:
            # Report the exception class only; never include request URL or credentials.
            raise TelegramError(
                f"Telegram {method} request failed: {type(exc).__name__}"
            ) from None
        if not isinstance(result, dict) or not result.get("ok"):
            description = result.get("description", "Telegram rejected the request") if isinstance(result, dict) else "Invalid Telegram response"
            raise TelegramError(f"Telegram {method} rejected the request: {description}")
        return result["result"]

    def send(self, text: str) -> int:
        result = self._call("sendMessage", {
            "chat_id": self.chat_id, "text": text, "disable_web_page_preview": "true"})
        return int(result["message_id"])

    def edit(self, message_id: int, text: str) -> None:
        self._call("editMessageText", {
            "chat_id": self.chat_id, "message_id": message_id, "text": text,
            "disable_web_page_preview": "true"})
