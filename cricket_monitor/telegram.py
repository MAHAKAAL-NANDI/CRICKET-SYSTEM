"""Minimal Telegram Bot API client; edits one existing message after first send."""
import json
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
        except Exception as exc:
            raise TelegramError(f"Telegram {method} request failed: {exc}") from exc
        if not result.get("ok"):
            raise TelegramError(f"Telegram {method} rejected the request.")
        return result["result"]

    def send(self, text: str) -> int:
        result = self._call("sendMessage", {
            "chat_id": self.chat_id, "text": text, "disable_web_page_preview": "true"
        })
        return int(result["message_id"])

    def edit(self, message_id: int, text: str) -> None:
        self._call("editMessageText", {
            "chat_id": self.chat_id, "message_id": message_id, "text": text,
            "disable_web_page_preview": "true"
        })
