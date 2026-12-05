"""Refresh long-lived IRIS Python workers when installed planner source changes."""
import importlib
from pathlib import Path
import sys

_MODULES = ('runtime', 'packpresentation', 'packdemand', 'packplan', 'packdata', 'packprojection', 'simulation', 'packservice')
_signature = None


def reload_changed():
    global _signature
    root = Path(__file__).parent
    signature = tuple((root / (name + '.py')).stat().st_mtime_ns for name in _MODULES)
    if signature == _signature:
        return
    importlib.invalidate_caches()
    for name in _MODULES:
        key = 'basketready.' + name
        if key in sys.modules:
            importlib.reload(sys.modules[key])
    _signature = signature
