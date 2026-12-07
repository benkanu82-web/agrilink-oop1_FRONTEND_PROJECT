"""A tiny fake of PyQt6, used ONLY when PyQt6 is not installed (e.g. in a build sandbox)
so the screens can still be constructed and checked for typos and wrong constructor arguments.
It cannot check real Qt behaviour - run the app (or these tests with PyQt6 installed) for that."""
import sys
import types


class _Meta(type):
    _cache: dict = {}

    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name not in _Meta._cache:
            _Meta._cache[name] = _Meta(name, (_Stub,), {})
        return _Meta._cache[name]

    def __or__(cls, other):
        return cls


class _Stub(metaclass=_Meta):
    def __init__(self, *args, **kwargs):
        pass

    def setEnabled(self, enabled=True):      # needed by subclasses that call super().setEnabled()
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Stub()

    def __call__(self, *args, **kwargs):
        return _Stub()

    def __or__(self, other):
        return self

    def __iter__(self):
        return iter(())

    def __len__(self):
        return 0

    def __index__(self):
        return 0

    def __contains__(self, item):
        return False

    def __lt__(self, other):
        return False

    __gt__ = __le__ = __ge__ = __lt__

    def __sub__(self, other):
        return 0

    __rsub__ = __add__ = __radd__ = __mul__ = __rmul__ = __sub__

    def __bool__(self):
        return False          # so 'while layout.count():' style loops end


def using_real_qt() -> bool:
    """True only when the real PyQt6 is importable (a previously installed fake does not count)."""
    try:
        import PyQt6
    except ImportError:
        return False
    return not getattr(PyQt6, "IS_STUB", False)


def install():
    for name in ("PyQt6", "PyQt6.QtCore", "PyQt6.QtGui", "PyQt6.QtWidgets"):
        module = types.ModuleType(name)
        module.__getattr__ = lambda attr, _n=name: (_Meta._cache.setdefault(attr, _Meta(attr, (_Stub,), {}))
                                                      if not attr.startswith("__") else (_ for _ in ()).throw(AttributeError(attr)))
        module.IS_STUB = True
        sys.modules[name] = module
