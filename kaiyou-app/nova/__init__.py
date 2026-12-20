"""Compatibility name. The app package is `kaiyou`; it was called `nova` up to 1.5.1.

Keeps these working: plugins that say `from nova import ...`, undo entries and shortcuts that run
`python -m nova.<module>`, and the 1.5.1 updater, which looks for nova/__init__.py and nova/commands.py.
Every `nova.x` is the same module object as `kaiyou.x`, so nothing is loaded twice. Do not add code here.
"""
import importlib
import importlib.abc
import importlib.util
import sys

import kaiyou as _kaiyou
from kaiyou import __version__  # noqa: F401


class _Alias(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if not name.startswith(__name__ + "."):
            return None
        real = importlib.util.find_spec("kaiyou" + name[len(__name__):])
        if real is None:
            return None
        spec = importlib.util.spec_from_loader(name, self, origin=real.origin,
                                               is_package=real.submodule_search_locations is not None)
        return spec

    def create_module(self, spec):
        module = importlib.import_module("kaiyou" + spec.name[len(__name__):])
        spec.loader_state = module.__spec__
        return module

    def exec_module(self, module):
        # The import system just pointed the shared module at the alias; point it back at its real name.
        module.__spec__ = importlib.util.find_spec(module.__name__) if module.__spec__ is None else (
            module.__spec__.loader_state or module.__spec__)

    def get_code(self, name):  # used by `python -m nova.<module>`
        real = "kaiyou" + name[len(__name__):]
        return importlib.util.find_spec(real).loader.get_code(real)


sys.meta_path.insert(0, _Alias())


def __getattr__(name):
    return getattr(_kaiyou, name)
