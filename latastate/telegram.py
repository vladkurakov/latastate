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
        self.secret = token.encode()
        self.id = int(token.split(":")[0]) if ":" in token else None  # a token starts with the bot's own id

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
        member = self._call("getChatMember", chat_id=self.chat_id, user_id=bot["id"])
        reactions = "sees reactions" if member["status"] == "administrator" else "does NOT see reactions: make it an admin of the group"
        return f"@{bot['username']} can reach the group \"{chat.get('title')}\" and {reactions}"

    def send(self, text: str) -> int:
        """Returns the number of the message in the group."""
        sent = self._call("sendMessage", chat_id=self.chat_id, text=text, link_preview_options={"is_disabled": True})
        time.sleep(_PAUSE)
        return sent["message_id"]

    def updates(self, start: int | None, kinds: list[str]) -> list[dict]:
        """What happened in the group from update number start on, 100 at most.

        Telegram forgets everything before start, so start must already be saved. The rest comes again next time.
        """
        place = {} if start is None else {"offset": start}
        return self._call("getUpdates", allowed_updates=kinds, limit=100, timeout=0, **place)

    def react(self, message_id: int, emoji: str) -> None:
        self._call("setMessageReaction", chat_id=self.chat_id, message_id=message_id, reaction=[{"type": "emoji", "emoji": emoji}])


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
