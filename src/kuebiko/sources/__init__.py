"""Every source in this folder. Adding a file here is enough to register a new one."""

from importlib import import_module
from pkgutil import iter_modules

from kuebiko.sources.base import SOURCES, BaseSource, search_all

for _module in iter_modules(__path__):
    import_module(f"{__name__}.{_module.name}")

__all__ = ["SOURCES", "BaseSource", "search_all"]
