"""Tests for switchedon.switchedon.mapper.invoice_helper"""

from unittest.mock import MagicMock, patch
from collections import defaultdict

import frappe
import pytest

from switchedon.switchedon.mapper.invoice_helper import (
    _create_sales_invoice,
    create_invoices_from_timesheets,
    get_unbilled_timesheet_summary,
)
from tests.conftest import FakeDocument


def _make_settings(**overrides):
    settings = FakeDocument()
    settings.doctype = "ConnectTeam Settings"
    settings.default_company = overrides.get("default_company", "Test Co")
    settings.default_customer = overrides.get("default_customer", "Default Customer")
    settings.default_currency = overrides.get("default_currency", "AUD")
    settings.default_service_item = overrides.get("default_service_item", "Consulting")
    return settings


def _make_timesheet(name="TS-001", customer="Acme Corp", docstatus=1, per_billed=0, time_logs=None):
    ts = FakeDocument(doctype="Timesheet")
    ts.name = name
    ts.customer = customer
    ts.docstatus = docstatus
    ts.per_billed = per_billed
    ts.time_logs = time_logs or []
    return ts


def _make_time_log(**kwargs):
    tl = MagicMock()
    tl.name = kwargs.get("name", "TL-001")
    tl.hours = kwargs.get("hours", 8.0)
    tl.billing_rate = kwargs.get("billing_rate", 50.0)
    tl.billing_amount = kwargs.get("billing_amount", 400.0)
    tl.project = kwargs.get("project", "PROJ-001")
    tl.activity_type = kwargs.get("activity_type", "Hourly")
    tl.is_billable = kwargs.get("is_billable", 1)
    tl.from_time = kwargs.get("from_time", "2024-06-15 08:00:00")
    return tl


# -----------------------------------------------------------------------
# TestGetUnbilledTimesheetSummary
# -----------------------------------------------------------------------
class TestGetUnbilledTimesheetSummary:
    def test_no_timesheets(self):
        frappe.get_all.return_value = []
        result = get_unbilled_timesheet_summary()
        assert result == []

    def test_groups_by_customer_project(self):
        ts_mock = MagicMock()
        ts_mock.name = "TS-001"
        ts_mock.customer = "Acme Corp"

        frappe.get_all.side_effect = [
            # First call: get timesheets
            [ts_mock],
            # Second call: get time logs
            [MagicMock(hours=8.0, billing_rate=50.0, billing_amount=400.0,
                       project="PROJ-001", from_time="2024-06-15 08:00:00")],
        ]

        result = get_unbilled_timesheet_summary()
        assert len(result) == 1
        assert result[0]["customer"] == "Acme Corp"
        assert result[0]["total_hours"] == 8.0

    def test_date_filtering(self):
        ts_mock = MagicMock()
        ts_mock.name = "TS-001"
        ts_mock.customer = "Acme Corp"

        tl_early = MagicMock(hours=4.0, billing_rate=50.0, billing_amount=200.0,
                             project="P1", from_time="2024-01-01 08:00:00")
        tl_late = MagicMock(hours=8.0, billing_rate=50.0, billing_amount=400.0,
                            project="P1", from_time="2024-06-15 08:00:00")

        frappe.get_all.side_effect = [
            [ts_mock],
            [tl_early, tl_late],
        ]

        result = get_unbilled_timesheet_summary(from_date="2024-06-01", to_date="2024-06-30")
        assert len(result) == 1
        # Only the June entry should be included
        assert result[0]["total_hours"] == 8.0

    def test_permission_check_called(self):
        frappe.get_all.return_value = []
        get_unbilled_timesheet_summary()
        frappe.only_for.assert_called_once()


# -----------------------------------------------------------------------
# TestCreateInvoicesFromTimesheets
# -----------------------------------------------------------------------
class TestCreateInvoicesFromTimesheets:
    def test_invoice_per_customer(self):
        tl = _make_time_log(billing_amount=400.0)
        ts = _make_timesheet(name="TS-001", customer="Acme Corp", time_logs=[tl])
        frappe.get_doc.return_value = ts

        inv_doc = FakeDocument(doctype="Sales Invoice")
        inv_doc.name = "SINV-001"
        inv_doc.timesheets = []
        inv_doc.items = []
        frappe.new_doc.return_value = inv_doc

        settings = _make_settings()
        frappe.get_single.return_value = settings

        result = create_invoices_from_timesheets(timesheets="TS-001")
        assert len(result) == 1

    def test_string_parsing(self):
        tl = _make_time_log(billing_amount=400.0)
        ts = _make_timesheet(name="TS-001", customer="Acme Corp", time_logs=[tl])
        frappe.get_doc.return_value = ts

        inv_doc = FakeDocument(doctype="Sales Invoice")
        inv_doc.name = "SINV-001"
        inv_doc.timesheets = []
        inv_doc.items = []
        frappe.new_doc.return_value = inv_doc

        settings = _make_settings()
        frappe.get_single.return_value = settings

        result = create_invoices_from_timesheets(timesheets="TS-001, TS-002")
        # TS-002 will also hit frappe.get_doc (same mock), so both resolve to same ts
        assert isinstance(result, list)

    def test_no_timesheets_throws(self):
        frappe.get_all.return_value = []
        with pytest.raises(Exception, match="No unbilled"):
            create_invoices_from_timesheets(timesheets=None)

    def test_skips_billed(self):
        tl = _make_time_log(billing_amount=400.0)
        ts = _make_timesheet(name="TS-001", customer="Acme Corp", per_billed=100, time_logs=[tl])
        frappe.get_doc.return_value = ts

        settings = _make_settings()
        frappe.get_single.return_value = settings

        result = create_invoices_from_timesheets(timesheets="TS-001")
        assert result == []

    def test_skips_no_customer(self):
        tl = _make_time_log(billing_amount=400.0)
        ts = _make_timesheet(name="TS-001", customer=None, time_logs=[tl])
        frappe.get_doc.return_value = ts

        settings = _make_settings(default_customer=None)
        frappe.get_single.return_value = settings

        result = create_invoices_from_timesheets(timesheets="TS-001")
        assert result == []
        frappe.log_error.assert_called()


# -----------------------------------------------------------------------
# TestCreateSalesInvoice
# -----------------------------------------------------------------------
class TestCreateSalesInvoice:
    def test_fields_set(self):
        inv_doc = FakeDocument(doctype="Sales Invoice")
        inv_doc.name = "SINV-001"
        inv_doc.timesheets = []
        inv_doc.items = []
        frappe.new_doc.return_value = inv_doc

        tl = _make_time_log(billing_amount=500.0)
        ts = _make_timesheet(name="TS-001", time_logs=[tl])
        settings = _make_settings(default_service_item="Service Item")

        result = _create_sales_invoice("Acme Corp", [ts], settings)
        assert result.customer == "Acme Corp"
        assert result.company == "Test Co"
        assert len(result.timesheets) == 1
        assert len(result.items) == 1

    def test_no_service_item_throws(self):
        inv_doc = FakeDocument(doctype="Sales Invoice")
        inv_doc.timesheets = []
        inv_doc.items = []
        frappe.new_doc.return_value = inv_doc

        tl = _make_time_log(billing_amount=500.0)
        ts = _make_timesheet(name="TS-001", time_logs=[tl])
        settings = _make_settings(default_service_item=None)

        with pytest.raises(Exception, match="Service Item"):
            _create_sales_invoice("Acme Corp", [ts], settings)
