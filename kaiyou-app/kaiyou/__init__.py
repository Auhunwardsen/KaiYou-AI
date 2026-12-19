"""KaiYou — a free, offline, self-learning personal AI that runs on your PC via Ollama."""

__version__ = "1.5.1"


def _adopt_old_environment(env):
    """Accept the NOVA_* variables of 1.5.1 and older when the matching KAIYOU_* one is not set."""
    for key in [k for k in env if k.startswith("NOVA_")]:
        env.setdefault("KAIYOU_" + key[5:], env[key])


def _startup():
    import os
    _adopt_old_environment(os.environ)


_startup()
