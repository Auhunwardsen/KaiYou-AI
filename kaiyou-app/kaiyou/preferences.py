"""Interpret explicit teaching requests and prepare saved preferences for chat."""
import json
import re
import unicodedata


TEACH = re.compile(r"(?:please\s+)?teach(?:\s+kaiyou)?\s*:\s*(\S.*)", re.I | re.S)
REMEMBER_SETTING = re.compile(r"(?:please\s+)?remember\s+(?:that\s+)?my\s+(.{1,80}?)\s+is\s+(.+)", re.I)
REMEMBER_FACT = re.compile(r"(?:please\s+)?remember\s+that\s+(\S.*)", re.I)

RECALL = re.compile(r"what(?:[ \t]+is|['’]s)[ \t]+my[ \t]+([^?\r\n]{1,80})\?", re.I)
RECALL_PREFIX = "**Saved preference**\n\n"


def key(name):
    label = " ".join(unicodedata.normalize("NFKC", name).split())
    if not label or len(label) > 80 or "=" in label or any(unicodedata.category(c).startswith("C") for c in label):
        raise ValueError("Give the preference a name of 1 to 80 characters without an equals sign.")
    return label.casefold(), label


def recall_key(question):
    match = RECALL.fullmatch(unicodedata.normalize("NFKC", question).strip())
    if match:
        try:
            return key(match.group(1))[0]
        except ValueError:
            pass
    return None


def is_recall_reply(question, answer):
    return answer.startswith(RECALL_PREFIX) and recall_key(question) is not None


def chat_command(message):
    """Route explicit chat requests through the normal local command handlers."""
    if match := TEACH.fullmatch(message):
        return "/teach " + match.group(1)
    if not message.endswith("?"):
        if match := REMEMBER_SETTING.fullmatch(message):
            return f"/teach {match.group(1)} = {match.group(2)}"
        if match := REMEMBER_FACT.fullmatch(message):
            return "/remember " + match.group(1)
    return None


def conversation_messages(messages):
    """Keep preference edits and recall values from being replayed in model context."""
    skip_reply = False
    question = ""
    for message in messages:
        if message["role"] == "user":
            question = message["content"].strip()
            routed = chat_command(question) or question
            words = routed.casefold().split(maxsplit=2)
            skip_reply = bool(words and (words[0] in ("/teach", "/preferences") or words[:2] == ["/forget", "preference"]))
            if skip_reply:
                continue
        elif message["role"] == "assistant":
            skip = skip_reply or is_recall_reply(question, message["content"])
            skip_reply = False
            question = ""
            if skip:
                continue
        yield message


def prompt_text(rows, words):
    """Prefer names related to the current turn while keeping general defaults available."""
    ranked = sorted(rows, key=lambda row: sum(word in row[0] for word in words), reverse=True)
    entries, remaining = [], 2200
    for _, label, value in ranked[:12]:
        entry = json.dumps({"name": label, "value": value}, ensure_ascii=False)
        if len(entry) > remaining:
            continue
        remaining -= len(entry) + 1
        entries.append(entry)
    return "\n".join(entries)
