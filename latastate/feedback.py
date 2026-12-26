"""Collects how people marked ads in the group: with a reaction, or with a reply that starts with a minus."""

import hashlib
import hmac
import re
from collections import Counter
from datetime import datetime, timezone

from .store import Store
from .telegram import Telegram, TelegramError

REMOVE, DROPPED, VIEWED = "remove", "dropped", "viewed"  # the strongest first: it wins if an ad has several
_REACTIONS = {"💩": REMOVE, "👎": DROPPED, "👀": VIEWED}
_UPDATES = ["message_reaction", "message"]
_SAVED, _UNCLEAR = "👌", "🤔"  # the bot's answer to a reply; a reaction needs none

_MINUS = re.compile(r"[-−–—]\s*(.*)", re.S)
_PLUS = re.compile(r"\+\s*")
_SOURCE_LINE = re.compile(r"^(\S+) · (https?://\S+)$", re.M)  # the last line of message.render


def _reaction_mark(reactions: list[dict]) -> str | None:
    marks = {_REACTIONS.get(reaction.get("emoji")) for reaction in reactions}
    return next((mark for mark in (REMOVE, DROPPED, VIEWED) if mark in marks), None)


def _ads_in_reply(message: dict, store: Store) -> list[tuple[str, str]]:
    """The ads a reply is about. Several only if it quotes several, none if that is unclear."""
    original = message["reply_to_message"]
    text = original.get("text", "")
    quote = message.get("quote", {}).get("text", "").strip()
    if quote:
        named = _SOURCE_LINE.findall(quote)
        if not named:
            blocks = [block for block in text.split("\n\n") if quote in block]
            named = _SOURCE_LINE.findall(blocks[0]) if len(blocks) == 1 else []
    else:
        ads = store.ads_in_message(original["message_id"])
        if len(ads) == 1:
            return ads
        named = _SOURCE_LINE.findall(text)
        if len(named) != 1:
            return []
    ads = [store.find_ad(source, url) for source, url in named]
    return [ad for ad in ads if ad] if all(ads) else []


def collect(bot: Telegram, store: Store, log=print) -> None:
    """Saves the marks made since the last time. A problem here must not stop the check of the sites."""
    try:
        updates = bot.updates(store.next_update(), _UPDATES)
    except TelegramError as error:
        log(f"Marks: FAILED, {error}")
        return
    outcome, answers = Counter(), []

    def who(update: dict) -> str:
        # The memory is public. This tells people apart without saying who they are.
        person = update.get("actor_chat") or update.get("sender_chat") or update.get("user") or update.get("from") or {}
        return hmac.new(bot.secret, str(person.get("id")).encode(), hashlib.sha256).hexdigest()[:16]

    with store.db:  # all of them together with the place to go on from
        for update in updates:
            store.set_next_update(update["update_id"] + 1)
            reaction, message = update.get("message_reaction"), update.get("message")
            event = reaction or message
            if not event or event["chat"]["id"] != bot.chat_id:
                continue
            at = datetime.fromtimestamp(event["date"], timezone.utc).isoformat()
            if reaction:
                ads = store.ads_in_message(reaction["message_id"])
                if len(ads) != 1:  # not an ad, or several in one message
                    continue
                mark = _reaction_mark(reaction["new_reaction"])
                store.set_mark(ads[0], reaction["message_id"], who(reaction), "reaction", mark, "", at)
                outcome[mark or "no mark"] += 1
                continue
            text = message.get("text", "").strip()
            minus, plus = _MINUS.fullmatch(text), _PLUS.fullmatch(text)
            original = message.get("reply_to_message")
            if not original or not (minus or plus) or original.get("from", {}).get("id") != bot.id:
                continue
            ads = _ads_in_reply(message, store)
            for ad in ads:
                store.set_mark(ad, original["message_id"], who(message), "reply",
                               REMOVE if minus else None, minus[1] if minus else "", at)
                outcome[REMOVE if minus else "no mark"] += 1
            if not ads:
                outcome["unclear reply"] += 1
            answers.append((message["message_id"], _SAVED if ads else _UNCLEAR))
    log(f"Marks: {len(updates)} updates, {dict(outcome)}")
    for message_id, emoji in answers:
        try:
            bot.react(message_id, emoji)
        except TelegramError as error:
            log(f"Marks: could not answer a reply, {error}")
