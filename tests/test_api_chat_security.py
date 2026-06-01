import ipaddress
import importlib.util
import sys
import types
from pathlib import Path

import pytest


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8000/v1",
    "http://localhost:8000/v1",
    "http://10.0.0.5/v1",
    "http://172.16.0.1/v1",
    "http://192.168.1.2/v1",
    "http://169.254.169.254/latest/meta-data/",
    "http://metadata.google.internal/",
    "http://[::1]:8000/v1",
    "http://[fc00::1]/v1",
    "http://224.0.0.1/v1",
    "http://0.0.0.0/v1",
    "file:///etc/passwd",
])
def test_public_url_validator_blocks_internal_targets(url):
    from src.url_security import is_public_http_url

    assert is_public_http_url(url) is False


def test_public_url_validator_allows_public_endpoint(monkeypatch):
    from src import url_security

    monkeypatch.setattr(
        url_security,
        "_resolve_hostname_ips",
        lambda host: [ipaddress.ip_address("93.184.216.34")],
    )

    assert url_security.validate_public_http_url("https://api.example.com/v1") == "https://api.example.com/v1"


def test_public_url_validator_blocks_dns_to_private(monkeypatch):
    from src import url_security

    monkeypatch.setattr(
        url_security,
        "_resolve_hostname_ips",
        lambda host: [ipaddress.ip_address("10.0.0.5")],
    )

    with pytest.raises(ValueError):
        url_security.validate_public_http_url("https://api.example.com/v1")


def _load_webhook_routes_for_test(monkeypatch):
    core_pkg = types.ModuleType("core")
    core_pkg.__path__ = []
    core_db = types.ModuleType("core.database")
    core_db.SessionLocal = object
    core_db.Webhook = object
    core_db.ModelEndpoint = object
    core_middleware = types.ModuleType("core.middleware")
    core_middleware.require_admin = lambda request: None
    webhook_manager = types.ModuleType("src.webhook_manager")
    webhook_manager.WebhookManager = object
    webhook_manager.validate_webhook_url = lambda url: url
    webhook_manager.validate_events = lambda events: events

    monkeypatch.setitem(sys.modules, "core", core_pkg)
    monkeypatch.setitem(sys.modules, "core.database", core_db)
    monkeypatch.setitem(sys.modules, "core.middleware", core_middleware)
    monkeypatch.setitem(sys.modules, "src.webhook_manager", webhook_manager)

    module_name = "routes.webhook_routes_under_test"
    spec = importlib.util.spec_from_file_location(
        module_name,
        Path(__file__).resolve().parent.parent / "routes" / "webhook_routes.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_api_chat_fallback_endpoint_is_owner_scoped(monkeypatch):
    webhook_routes = _load_webhook_routes_for_test(monkeypatch)

    calls = {}

    class _Column:
        def __init__(self, name):
            self.name = name

        def __eq__(self, other):
            return (self.name, "eq", other)

        def desc(self):
            return (self.name, "desc")

    class _ModelEndpoint:
        is_enabled = _Column("is_enabled")
        owner = _Column("owner")
        created_at = _Column("created_at")

    class _Query:
        def __init__(self):
            self.filters = []
            self.orders = []

        def filter(self, *exprs):
            self.filters.extend(exprs)
            return self

        def order_by(self, *exprs):
            self.orders.extend(exprs)
            return self

        def first(self):
            return "endpoint"

    class _DB:
        def __init__(self, query):
            self.query_obj = query

        def query(self, model):
            assert model is _ModelEndpoint
            return self.query_obj

    def _owner_filter(query, model, owner):
        calls["owner"] = owner
        calls["model"] = model
        return query.filter(("owner_filter", owner))

    query = _Query()
    monkeypatch.setattr(webhook_routes, "ModelEndpoint", _ModelEndpoint)
    monkeypatch.setattr(webhook_routes, "owner_filter", _owner_filter)

    assert webhook_routes._select_api_chat_fallback_endpoint(_DB(query), "alice") == "endpoint"
    assert calls == {"owner": "alice", "model": _ModelEndpoint}
    assert ("owner_filter", "alice") in query.filters
    assert ("owner", "desc") in query.orders


def test_api_chat_fallback_without_owner_uses_shared_only(monkeypatch):
    webhook_routes = _load_webhook_routes_for_test(monkeypatch)

    class _Column:
        def __init__(self, name):
            self.name = name

        def __eq__(self, other):
            return (self.name, "eq", other)

    class _ModelEndpoint:
        is_enabled = _Column("is_enabled")
        owner = _Column("owner")
        created_at = _Column("created_at")

    class _Query:
        def __init__(self):
            self.filters = []

        def filter(self, *exprs):
            self.filters.extend(exprs)
            return self

        def order_by(self, *exprs):
            return self

        def first(self):
            return "endpoint"

    class _DB:
        def __init__(self, query):
            self.query_obj = query

        def query(self, model):
            return self.query_obj

    query = _Query()
    monkeypatch.setattr(webhook_routes, "ModelEndpoint", _ModelEndpoint)

    assert webhook_routes._select_api_chat_fallback_endpoint(_DB(query), None) == "endpoint"
    assert ("owner", "eq", None) in query.filters
