import gc
import importlib
import sys

import pytest


@pytest.fixture(autouse=True)
def dispose_sqlalchemy_engines_after_test():
    yield
    for name, module in list(sys.modules.items()):
        if not name.startswith("scout"):
            continue
        try:
            engine = getattr(module, "engine", None)
            if engine is not None:
                engine.dispose()
        except Exception:
            pass
    gc.collect()
