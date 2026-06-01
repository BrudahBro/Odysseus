"""Regression tests for task-result delivery into chat sessions (issue #326)."""
import asyncio
import sys
import types as _types
from contextlib import contextmanager

# Save mock states
_orig_sys_modules = {}
_core_mod = sys.modules.get("core")
_orig_core_db_attr = getattr(_core_mod, "database", None) if _core_mod else None

# Temporarily clear stubs to load the real ones
bypass_keys = [k for k in sys.modules.keys() if "sqlalchemy" in k or k == "core.database" or k.startswith("core.database")]
for name in bypass_keys:
    _orig_sys_modules[name] = sys.modules[name]
    sys.modules.pop(name, None)
if _core_mod and hasattr(_core_mod, "database"):
    delattr(_core_mod, "database")

import pytest

try:
    sqlalchemy = pytest.importorskip("sqlalchemy")
    if not isinstance(sqlalchemy, _types.ModuleType):
        raise ImportError("sqlalchemy is stubbed")
except ImportError:
    # Restore mock states before skipping
    for name, mod in _orig_sys_modules.items():
        if mod is not None:
            sys.modules[name] = mod
    if _core_mod and _orig_core_db_attr is not None:
        setattr(_core_mod, "database", _orig_core_db_attr)
    pytest.skip("sqlalchemy is stubbed in this environment", allow_module_level=True)

# Import the real database and sqlalchemy classes
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from core.database import Base, Session as DbSession

# Save references to all real modules loaded so far
_real_sys_modules = {}
for name in list(sys.modules.keys()):
    if "sqlalchemy" in name or name == "core.database" or name.startswith("core.database"):
        _real_sys_modules[name] = sys.modules[name]

# Restore mock states to sys.modules
for name, mod in _orig_sys_modules.items():
    if mod is not None:
        sys.modules[name] = mod
    else:
        sys.modules.pop(name, None)
if _core_mod and _orig_core_db_attr is not None:
    setattr(_core_mod, "database", _orig_core_db_attr)


@contextmanager
def _bypass_mocks():
    """Temporarily restore real database and sqlalchemy modules during execution without reloading."""
    _orig = {}
    for name in list(sys.modules.keys()):
        if "sqlalchemy" in name or name == "core.database" or name.startswith("core.database"):
            _orig[name] = sys.modules[name]
            # Restore the saved real module if we have it
            if name in _real_sys_modules:
                sys.modules[name] = _real_sys_modules[name]
            else:
                sys.modules.pop(name, None)

    _c_mod = sys.modules.get("core")
    _orig_attr = getattr(_c_mod, "database", None) if _c_mod else None
    if _c_mod and "core.database" in _real_sys_modules:
        setattr(_c_mod, "database", _real_sys_modules["core.database"])

    try:
        yield
    finally:
        # Restore mock states
        for name, mod in _orig.items():
            if mod is not None:
                sys.modules[name] = mod
            else:
                sys.modules.pop(name, None)
        if _c_mod:
            if _orig_attr is not None:
                setattr(_c_mod, "database", _orig_attr)
            elif hasattr(_c_mod, "database"):
                delattr(_c_mod, "database")


def _make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _make_task():
    return _types.SimpleNamespace(
        id="task-1",
        name="Chat Sessions Tidy",
        prompt="tidy",
        output_target="session",
        endpoint_url=None,
        model=None,
        session_id=None,
        owner=None,
        crew_member_id=None,
    )


def test_session_delivery_survives_empty_database():
    """On a fresh/wiped database there is no session to inherit endpoint/model
    from, so _resolve_defaults returns None. The delivery must still persist a
    session instead of crashing on the NOT NULL constraint (issue #326)."""
    with _bypass_mocks():
        from src.task_scheduler import TaskScheduler
        db = _make_db()
        scheduler = TaskScheduler.__new__(TaskScheduler)
        scheduler._session_manager = None

        asyncio.run(scheduler._deliver_task_result(_make_task(), "done", db))

        sessions = db.query(DbSession).all()
        assert len(sessions) == 1
        assert sessions[0].endpoint_url == ""
        assert sessions[0].model == ""
