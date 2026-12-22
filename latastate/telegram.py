import json
import time
import urllib.error
import urllib.request

_MAX_CHARS = 4096
_RETRY_PAUSE = 5
_PAUSE = 3.2  # a bot may post at most 20 messages a minute to a group


class TelegramError(Exception):
    pass


class Telegram:
    def __init__(self, token: str, chat_id: int):
        self._url = f"https://api.telegram.org/bot{token}/"
        self.chat_id = chat_id

    def _call(self, method: str, **params):
        request = urllib.request.Request(self._url + method, json.dumps(params).encode(),
                                         {"Content-Type": "application/json"})
        problem = ""
        for _ in range(3):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    return json.load(response)["result"]
            except urllib.error.HTTPError as error:
                answer = json.loads(error.read() or b"{}")
                if error.code != 429:
                    # "from None": the original error would print the URL, which holds the token.
                    raise TelegramError(f"{method}: {error.code} {answer.get('description')}") from None
                problem = "still rate limited"
                time.sleep(answer.get("parameters", {}).get("retry_after", 30) + 1)
            except OSError as error:
                # Trying again may post a message twice if only the answer was lost, but so would the next run.
                problem = str(error)
                time.sleep(_RETRY_PAUSE)
        raise TelegramError(f"{method}: {problem}")

    def check(self) -> str:
        """Confirms the token and the group without posting anything."""
        bot, chat = self._call("getMe"), self._call("getChat", chat_id=self.chat_id)
        return f"@{bot['username']} can reach the group \"{chat.get('title')}\""

    def send(self, text: str) -> None:
        self._call("sendMessage", chat_id=self.chat_id, text=text, link_preview_options={"is_disabled": True})
        time.sleep(_PAUSE)


def batches(texts: list[str], single_limit: int) -> list[list[int]]:
    """Groups message indexes: one each when there are few, otherwise as many as fit in a message."""
    if len(texts) <= single_limit:
        return [[i] for i in range(len(texts))]
    groups, size = [], 0
    for i, text in enumerate(texts):
        if not groups or size + len(text) + 2 > _MAX_CHARS - 100:  # emoji count double for Telegram
            groups.append([])
            size = 0
        groups[-1].append(i)
        size += len(text) + 2
    return groups
