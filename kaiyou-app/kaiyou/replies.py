"""The answer dict every command returns: {"text", "needs_confirm", "confirm_cmd"} plus any extra keys."""


def reply(text, **extra):
    d = {"text": text, "needs_confirm": False, "confirm_cmd": None}
    d.update(extra)
    return d
