"""Frappe mock injection and shared fixtures.

This module patches sys.modules BEFORE any test collection happens so that
``import frappe`` resolves to a controllable mock everywhere in the codebase.
"""

import sys
import types
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# 1. Build the mock ``frappe`` module graph
# ---------------------------------------------------------------------------

def _build_frappe_mock():
    """Return a MagicMock that behaves enough like the real frappe package."""
    frappe = MagicMock()

    # frappe._() – translation passthrough
    frappe._ = lambda s: s
    frappe._ = MagicMock(side_effect=lambda s: s)

    # frappe.whitelist – passthrough decorator
    frappe.whitelist = MagicMock(return_value=lambda fn: fn)

    # frappe.only_for – no-op in tests
    frappe.only_for = MagicMock()

    # frappe.throw – raise so tests can assert
    frappe.throw = MagicMock(side_effect=lambda msg, *a, **kw: (_ for _ in ()).throw(Exception(msg)))
    # Use a real exception helper
    def _throw(msg, *args, **kwargs):
        raise Exception(msg)
    frappe.throw = MagicMock(side_effect=_throw)

    # frappe.log_error – silent by default
    frappe.log_error = MagicMock()

    # frappe.msgprint – silent
    frappe.msgprint = MagicMock()

    # frappe.db
    frappe.db = MagicMock()
    frappe.db.commit = MagicMock()
    frappe.db.exists = MagicMock(return_value=False)
    frappe.db.get_value = MagicMock(return_value=None)

    # frappe.new_doc – returns a MagicMock document by default
    frappe.new_doc = MagicMock()

    # frappe.get_doc – returns a MagicMock document by default
    frappe.get_doc = MagicMock()

    # frappe.get_single – returns a MagicMock settings by default
    frappe.get_single = MagicMock()

    # frappe.get_all – returns empty list by default
    frappe.get_all = MagicMock(return_value=[])

    # frappe.get_site_path
    frappe.get_site_path = MagicMock(side_effect=lambda *parts: "/".join(parts))

    # frappe.enqueue
    frappe.enqueue = MagicMock()

    # frappe.logger
    mock_logger = MagicMock()
    frappe.logger = MagicMock(return_value=mock_logger)

    return frappe


def _build_frappe_utils():
    """Return a module-like object for ``frappe.utils``."""
    utils = MagicMock()

    # Provide real-ish implementations for commonly used utils
    from datetime import date, datetime

    def _flt(value, precision=None):
        try:
            v = float(value or 0)
        except (ValueError, TypeError):
            v = 0.0
        if precision is not None:
            return round(v, precision)
        return v

    def _getdate(value=None):
        if value is None:
            return date.today()
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    return datetime.strptime(value, fmt).date()
                except ValueError:
                    continue
        return value

    def _get_datetime(value=None):
        if value is None:
            return datetime.now()
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
                try:
                    return datetime.strptime(value, fmt)
                except ValueError:
                    continue
        return value

    def _now_datetime():
        return datetime.now()

    def _today():
        return str(date.today())

    def _add_days(dt_str, days):
        d = _getdate(dt_str)
        from datetime import timedelta
        return str(d + timedelta(days=days))

    utils.flt = _flt
    utils.getdate = _getdate
    utils.get_datetime = _get_datetime
    utils.now_datetime = _now_datetime
    utils.today = _today
    utils.add_days = _add_days

    return utils


class FakeDocument:
    """Minimal stand-in for ``frappe.model.document.Document``.

    Real enough for ``class Foo(Document)`` to work without MagicMock
    inheritance problems.
    """

    def __init__(self, *args, **kwargs):
        self._doc_fields = {}
        self.name = None
        self.doctype = None
        self.docstatus = 0
        for k, v in kwargs.items():
            setattr(self, k, v)

    def save(self, *args, **kwargs):
        pass

    def insert(self, *args, **kwargs):
        pass

    def submit(self, *args, **kwargs):
        self.docstatus = 1

    def cancel(self, *args, **kwargs):
        self.docstatus = 2

    def delete(self, *args, **kwargs):
        pass

    def append(self, table_field, row_data=None):
        lst = getattr(self, table_field, None)
        if lst is None:
            lst = []
            setattr(self, table_field, lst)
        if isinstance(row_data, dict):
            obj = MagicMock(**row_data)
            for k, v in row_data.items():
                setattr(obj, k, v)
            lst.append(obj)
            return obj
        return row_data

    def get(self, key, default=None):
        return getattr(self, key, default)

    def get_password(self, fieldname):
        return getattr(self, f"_{fieldname}", getattr(self, fieldname, None))

    def __repr__(self):
        return f"<FakeDocument {self.doctype}:{self.name}>"


# ---------------------------------------------------------------------------
# 2. Inject into sys.modules  (runs at import time, before collection)
# ---------------------------------------------------------------------------

_frappe_mock = _build_frappe_mock()
_frappe_utils = _build_frappe_utils()

# Build frappe.model.document module with FakeDocument as Document
_frappe_model = types.ModuleType("frappe.model")
_frappe_model_document = types.ModuleType("frappe.model.document")
_frappe_model_document.Document = FakeDocument

# Wire utils functions onto the frappe mock as well
_frappe_mock.utils = _frappe_utils
_frappe_mock.utils.flt = _frappe_utils.flt
_frappe_mock.utils.getdate = _frappe_utils.getdate
_frappe_mock.utils.get_datetime = _frappe_utils.get_datetime
_frappe_mock.utils.now_datetime = _frappe_utils.now_datetime
_frappe_mock.utils.today = _frappe_utils.today
_frappe_mock.utils.add_days = _frappe_utils.add_days

sys.modules["frappe"] = _frappe_mock
sys.modules["frappe.utils"] = _frappe_utils
sys.modules["frappe.model"] = _frappe_model
sys.modules["frappe.model.document"] = _frappe_model_document


# ---------------------------------------------------------------------------
# 3. Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def reset_frappe_mock():
    """Reset key mock state between every test."""
    _frappe_mock.reset_mock()

    # Re-establish side effects that reset_mock clears
    _frappe_mock._ = MagicMock(side_effect=lambda s: s)
    _frappe_mock.whitelist = MagicMock(return_value=lambda fn: fn)
    _frappe_mock.only_for = MagicMock()

    def _throw(msg, *args, **kwargs):
        raise Exception(msg)
    _frappe_mock.throw = MagicMock(side_effect=_throw)
    _frappe_mock.log_error = MagicMock()
    _frappe_mock.msgprint = MagicMock()

    _frappe_mock.db = MagicMock()
    _frappe_mock.db.commit = MagicMock()
    _frappe_mock.db.exists = MagicMock(return_value=False)
    _frappe_mock.db.get_value = MagicMock(return_value=None)

    _frappe_mock.new_doc = MagicMock()
    _frappe_mock.get_doc = MagicMock()
    _frappe_mock.get_single = MagicMock()
    _frappe_mock.get_all = MagicMock(return_value=[])
    _frappe_mock.get_site_path = MagicMock(side_effect=lambda *parts: "/".join(parts))
    _frappe_mock.enqueue = MagicMock()

    mock_logger = MagicMock()
    _frappe_mock.logger = MagicMock(return_value=mock_logger)

    # Re-wire utils
    _frappe_mock.utils = _frappe_utils
    _frappe_mock.utils.flt = _frappe_utils.flt
    _frappe_mock.utils.getdate = _frappe_utils.getdate
    _frappe_mock.utils.get_datetime = _frappe_utils.get_datetime
    _frappe_mock.utils.now_datetime = _frappe_utils.now_datetime
    _frappe_mock.utils.today = _frappe_utils.today
    _frappe_mock.utils.add_days = _frappe_utils.add_days

    yield

    # No teardown needed; next test will reset again


@pytest.fixture()
def mock_settings():
    """Return a populated ConnectTeam Settings mock."""
    settings = FakeDocument()
    settings.doctype = "ConnectTeam Settings"
    settings.name = "ConnectTeam Settings"
    settings.api_key = "test-api-key-123"
    settings._api_key = "test-api-key-123"  # for get_password
    settings.api_base_url = "https://api.connecteam.com"
    settings.time_clock_id = "tc-001"
    settings.enable_auto_sync = True
    settings.sync_frequency = "Hourly"
    settings.sync_start_date = "2024-01-01"
    settings.default_company = "Test Company"
    settings.default_customer = "Default Customer"
    settings.default_activity_type = "Hourly"
    settings.default_currency = "AUD"
    settings.default_service_item = "Consulting Services"
    settings.auto_submit_timesheets = False
    settings.job_mappings = []
    settings.employee_billing_rates = []
    settings.csv_import_file = None
    settings.csv_date_format = None
    return settings


@pytest.fixture()
def mock_doc_factory():
    """Factory for creating mock Frappe documents with specified fields."""
    def _make(doctype="Test DocType", **fields):
        doc = FakeDocument()
        doc.doctype = doctype
        doc.name = fields.pop("name", f"{doctype}-001")
        for k, v in fields.items():
            setattr(doc, k, v)
        return doc
    return _make
