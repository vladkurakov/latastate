from datetime import timedelta

import pytest

from latastate import feedback, filter_check, message, telegram
from latastate.store import Store

from test_monitor import NOW, SETTINGS, listing

GROUP, BOT, ANNA, BOHDAN = -100, 7, 1, 2


class Bot:
    chat_id, id, secret = GROUP, BOT, b"token"

    def __init__(self):
        self.pending, self.answers, self.starts = [], [], []

    def updates(self, start, kinds):
        self.starts.append(start)
        return [update for update in self.pending if start is None or update["update_id"] >= start][:100]

    def react(self, message_id, emoji):
        self.answers.append(emoji)

    def add(self, **event):
        self.pending.append({"update_id": len(self.pending) + 500, **event})

    def reaction(self, message_id, *emoji, user=ANNA, chat=GROUP):
        self.add(message_reaction={"chat": {"id": chat}, "message_id": message_id, "date": 1000 + len(self.pending), "user": {"id": user},
                                   "old_reaction": [], "new_reaction": [{"type": "emoji", "emoji": e} for e in emoji]})

    def reply(self, text, message_id, original="", quote=None, user=ANNA, author=BOT):
        self.add(message={"chat": {"id": GROUP}, "message_id": 9000 + len(self.pending), "date": 1000 + len(self.pending), "from": {"id": user},
                          "text": text, "reply_to_message": {"message_id": message_id, "from": {"id": author}, "text": original},
                          **({"quote": {"text": quote}} if quote else {})})


@pytest.fixture
def bot():
    return Bot()


@pytest.fixture
def store():
    """Ads 1 and 2 have their own messages, 11 and 12. Ads 3 and 4 share message 13."""
    store = Store(":memory:")
    ads = [listing(str(i)) for i in range(1, 7)]
    store.save_ads([(ad, None) for ad in ads], NOW)
    store.record_posted(ads[:1], 11, NOW)
    store.record_posted(ads[1:2], 12, NOW)
    store.record_posted(ads[2:4], 13, NOW)
    return store


def collect(bot, store):
    feedback.collect(bot, store, log=lambda *_: None)
    return {id: marks for (_, id), marks in store.marks().items()}


@pytest.mark.parametrize("emoji, mark", [("💩", "remove"), ("👎", "dropped"), ("👀", "viewed")])
def test_reactions(bot, store, emoji, mark):
    bot.reaction(11, emoji)
    assert collect(bot, store) == {"1": [(mark, "")]}


def test_a_reaction_can_be_changed_and_removed(bot, store):
    bot.reaction(11, "👀")
    bot.reaction(11, "💩")
    assert collect(bot, store) == {"1": [("remove", "")]}
    bot.reaction(11, "❤")
    assert collect(bot, store) == {}


def test_one_person_does_not_undo_anothers_mark(bot, store):
    bot.reaction(11, "💩", user=ANNA)
    bot.reaction(11, "👀", user=BOHDAN)
    bot.reaction(11, user=BOHDAN)
    assert collect(bot, store) == {"1": [("remove", "")]}


def test_what_is_not_a_mark(bot, store):
    bot.reaction(11, "❤")
    bot.reaction(99, "💩")  # not an ad
    bot.reaction(13, "💩")  # two ads
    bot.reaction(11, "💩", chat=5)
    bot.reply("подивлюсь завтра", 11)
    bot.reply("- ні", 11, author=ANNA)
    bot.add(message={"chat": {"id": GROUP}, "message_id": 1, "date": 1, "from": {"id": ANNA}, "text": "- просто текст"})
    assert collect(bot, store) == {} and bot.answers == []


def test_a_minus_reply_gives_a_reason_and_a_plus_takes_it_back(bot, store):
    bot.reply("- меблі, це офіс, 067 123 45 67", 11)
    assert collect(bot, store) == {"1": [("remove", "меблі, це офіс, [contact]")]}
    bot.reply("+", 11)
    assert collect(bot, store) == {}
    assert bot.answers == ["👌", "👌"]


def test_replies_to_ads_posted_before_messages_were_remembered(bot, store):
    texts = {i: message.render(listing(i, price=1000 * int(i)), "м.Київ") for i in "56"}
    both = "\n\n".join(texts.values())
    bot.reply("- склад", 3, texts["5"])
    assert collect(bot, store) == {"5": [("remove", "склад")]}
    bot.reply("- який?", 4, both)
    bot.reply("- який?", 4, both, quote="м.Київ")
    assert list(collect(bot, store)) == ["5"]
    bot.reply("−", 4, both, quote=texts["6"].split("\n")[0])
    assert collect(bot, store)["6"] == [("remove", "")]
    assert bot.answers == ["👌", "🤔", "🤔", "👌"]


def test_marks_are_collected_once_and_again_if_they_were_not_saved(bot, store):
    copy = Store(":memory:")
    store.db.backup(copy.db)
    bot.reaction(11, "💩")
    bot.reply("- склад", 12)
    assert collect(bot, store) == collect(bot, copy)  # the first result was lost
    collect(bot, store)
    assert bot.starts == [None, None, 502]
    assert len(store.marks()) == 2


def test_who_marked_is_not_saved(bot, store):
    bot.reaction(11, "💩", user=162889638)
    collect(bot, store)
    assert "162889638" not in "\n".join(store.db.iterdump())


def test_a_problem_with_telegram_does_not_stop_the_run(bot, store):
    def fail(*_):
        raise telegram.TelegramError("getUpdates: 409")
    bot.updates = fail
    assert collect(bot, store) == {}


def test_marked_ads_are_kept_for_good(bot, store):
    bot.reaction(11, "👎")
    collect(bot, store)
    store.forget_old_ads(NOW + timedelta(days=400))
    assert [ad.id for ad, _ in store.saved_ads()] == ["1"]


def test_report(bot, store):
    store.save_ads([(listing("2", title="Продаж приміщення"), None)], NOW)
    bot.reaction(11, "💩")
    bot.reply("- меблі", 11)
    bot.reaction(12, "💩")
    lines = []
    collect(bot, store)
    filter_check.report_marks(store, SETTINGS["filters"], log=lines.append)
    assert lines[0] == "Marked in the group: 2 to remove (1 of them still KEPT by the filter), 0 dropped, 0 viewed"
    assert "    why: меблі" in lines and any(line.startswith("  sale\n") for line in lines)
