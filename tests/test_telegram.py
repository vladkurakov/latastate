import io
import urllib.error

import pytest

from latastate import telegram


@pytest.fixture
def answers(monkeypatch):
    """What Telegram answers to each request, in order."""
    queue = []

    def urlopen(request, timeout):
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(telegram.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(telegram.time, "sleep", lambda seconds: None)
    return queue


def test_a_dropped_connection_is_tried_again(answers):
    answers += [urllib.error.URLError("reset by peer"), b'{"result": {}}']
    telegram.Telegram("token", 1).send("text")
    assert answers == []


def test_a_lasting_problem_is_reported_without_the_token(answers):
    answers += [urllib.error.URLError("reset by peer")] * 3
    with pytest.raises(telegram.TelegramError, match="sendMessage: .*reset by peer") as error:
        telegram.Telegram("SECRET", 1).send("text")
    assert "SECRET" not in str(error.value)
