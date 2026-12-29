"""
The Color object that everything uses.

It is the one of ColorAide that has everything, unless `EXPLORER_COLOR` says which one to use, as `module:name`.
"""
import importlib
import inspect
import os
from typing import TYPE_CHECKING, Any
from coloraide import Color as Base
from coloraide.everything import ColorAll

PLUGINS = [
    name for name in (
        'CS_MAP', 'DE_MAP', 'FIT_MAP', 'CAT_MAP', 'FILTER_MAP', 'CONTRAST_MAP', 'INTERPOLATE_MAP', 'CCT_MAP',
        'GAMUT_MAP', 'TONEMAP_MAP'
    )
    # Older versions of ColorAide don't have all of them
    if hasattr(ColorAll, name)
]


def find(name: str) -> Any:
    """Find a Color object."""

    module, _, attribute = name.partition(':')
    if not module or not attribute or module.startswith('.'):
        raise ImportError(f"'{name}' should look like 'module:name'")
    try:
        found = getattr(importlib.import_module(module), attribute)
    except ImportError as e:
        raise ImportError(f"Could not use '{name}': {e}") from e
    except AttributeError as e:
        raise ImportError(f"There is no '{attribute}' in '{module}'") from e
    if not inspect.isclass(found) or not issubclass(found, Base):
        raise ImportError(f"'{name}' is not a Color object of ColorAide")
    return found


def complete(color: Any) -> Any:
    """Add what is missing from a Color object to a copy of it, as spaces and such are needed that it may not have."""

    missing = [
        plugin for plugins in PLUGINS for name, plugin in getattr(ColorAll, plugins).items()
        if name not in getattr(color, plugins)
    ]
    if not missing:
        return color
    copy: Any = type(color.__name__, (color,), {'__module__': color.__module__})
    copy.register(missing)
    return copy


NAME = os.environ.get('EXPLORER_COLOR', '')
SOURCE = ''

if TYPE_CHECKING:
    Color = ColorAll
elif NAME:
    found = find(NAME)
    SOURCE = inspect.getfile(found)
    Color = complete(found)
else:
    Color = ColorAll
