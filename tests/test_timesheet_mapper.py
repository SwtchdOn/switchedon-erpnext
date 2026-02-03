"""Tests for switchedon.switchedon.mapper.timesheet_mapper"""

from unittest.mock import MagicMock, patch, call
from datetime import date

import frappe
import pytest

from switchedon.switchedon.mapper.timesheet_mapper import TimesheetMapper
from tests.conftest import FakeDocument


def _make_settings(**overrides):
    settings = FakeDocument()
    settings.doctype = "ConnectTeam Settings"
    settings.default_company = overrides.get("default_company", "Test Co")
    settings.default_customer = overrides.get("default_customer", "Default Customer")
    settings.default_activity_type = overrides.get("default_activity_type", "Hourly")
    settings.default_currency = overrides.get("default_currency", "AUD")
    settings.auto_submit_timesheets = overrides.get("auto_submit_timesheets", False)
    settings.job_mappings = overrides.get("job_mappings", [])
    settings.employee_billing_rates = overrides.get("employee_billing_rates", [])
    return settings


def _make_log(**kwargs):
    log = FakeDocument()
    log.doctype = "ConnectTeam Timesheet Log"
    log.name = kwargs.get("name", "CT-LOG-001")
    log.employee = kwargs.get("employee", "HR-EMP-001")
    log.clock_in_time = kwargs.get("clock_in_time", "2024-06-15 08:00:00")
    log.clock_out_time = kwargs.get("clock_out_time", "2024-06-15 16:30:00")
    log.total_hours = kwargs.get("total_hours", 8.5)
    log.net_hours = kwargs.get("net_hours", 8.0)
    log.project = kwargs.get("project", None)
    log.task = kwargs.get("task", None)
    log.connectteam_job_id = kwargs.get("connectteam_job_id", "")
    log.connectteam_job_name = kwargs.get("connectteam_job_name", "")
    log.sync_status = "Pending"
    log.erp_timesheet = None
    log.error_message = None
    return log


def _make_job_mapping(**kwargs):
    row = MagicMock()
    row.connectteam_job_id = kwargs.get("connectteam_job_id", "job-200")
    row.customer = kwargs.get("customer", "Acme Corp")
    row.is_billable = kwargs.get("is_billable", 1)
    return row


def _make_billing_rate_row(**kwargs):
    row = MagicMock()
    row.employee = kwargs.get("employee", "HR-EMP-001")
    row.billing_rate = kwargs.get("billing_rate", 50.0)
    row.currency = kwargs.get("currency", "AUD")
    row.effective_from = kwargs.get("effective_from", None)
    row.effective_to = kwargs.get("effective_to", None)
    return row


# -----------------------------------------------------------------------
# TestGroupLogs
# -----------------------------------------------------------------------
class TestGroupLogs:
    def test_same_employee_same_day(self):
        mapper = TimesheetMapper()
        log1 = _make_log(name="L1", employee="E1", clock_in_time="2024-06-15 08:00:00")
        log2 = _make_log(name="L2", employee="E1", clock_in_time="2024-06-15 13:00:00")
        grouped = mapper._group_logs([log1, log2])
        assert len(grouped) == 1
        key = list(grouped.keys())[0]
        assert len(grouped[key]) == 2

    def test_different_days(self):
        mapper = TimesheetMapper()
        log1 = _make_log(name="L1", employee="E1", clock_in_time="2024-06-15 08:00:00")
        log2 = _make_log(name="L2", employee="E1", clock_in_time="2024-06-16 08:00:00")
        grouped = mapper._group_logs([log1, log2])
        assert len(grouped) == 2

    def test_different_employees(self):
        mapper = TimesheetMapper()
        log1 = _make_log(name="L1", employee="E1", clock_in_time="2024-06-15 08:00:00")
        log2 = _make_log(name="L2", employee="E2", clock_in_time="2024-06-15 08:00:00")
        grouped = mapper._group_logs([log1, log2])
        assert len(grouped) == 2

    def test_no_employee_skipped(self):
        mapper = TimesheetMapper()
        log = _make_log(employee=None)
        grouped = mapper._group_logs([log])
        assert len(grouped) == 0

    def test_empty_list(self):
        mapper = TimesheetMapper()
        grouped = mapper._group_logs([])
        assert len(grouped) == 0


# -----------------------------------------------------------------------
# TestResolveBillingRate
# -----------------------------------------------------------------------
class TestResolveBillingRate:
    def test_employee_custom_field(self):
        mapper = TimesheetMapper()
        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 75.0
        emp_doc.connectteam_billing_currency = "USD"
        frappe.get_doc.return_value = emp_doc

        settings = _make_settings()
        rate, currency = mapper._resolve_billing_rate("E1", "2024-06-15", settings)
        assert rate == 75.0
        assert currency == "USD"

    def test_settings_table_with_date_range(self):
        mapper = TimesheetMapper()
        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 0
        frappe.get_doc.return_value = emp_doc

        rate_row = _make_billing_rate_row(
            employee="E1", billing_rate=60.0, currency="AUD",
            effective_from="2024-01-01", effective_to="2024-12-31",
        )
        settings = _make_settings(employee_billing_rates=[rate_row])
        rate, currency = mapper._resolve_billing_rate("E1", "2024-06-15", settings)
        assert rate == 60.0

    def test_fallback_zero(self):
        mapper = TimesheetMapper()
        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 0
        frappe.get_doc.return_value = emp_doc

        settings = _make_settings(employee_billing_rates=[])
        rate, currency = mapper._resolve_billing_rate("E1", "2024-06-15", settings)
        assert rate == 0.0
        assert currency == "AUD"


# -----------------------------------------------------------------------
# TestResolveCustomer
# -----------------------------------------------------------------------
class TestResolveCustomer:
    def test_job_mapping_customer(self):
        mapper = TimesheetMapper()
        mapping_row = _make_job_mapping(connectteam_job_id="job-200", customer="Acme Corp")
        settings = _make_settings(job_mappings=[mapping_row])
        log = _make_log(connectteam_job_id="job-200")

        result = mapper._resolve_customer(log, settings)
        assert result == "Acme Corp"

    def test_project_customer(self):
        mapper = TimesheetMapper()
        settings = _make_settings(job_mappings=[])
        log = _make_log(project="PROJ-001")
        frappe.db.get_value.return_value = "Project Customer Inc"

        result = mapper._resolve_customer(log, settings)
        assert result == "Project Customer Inc"

    def test_default_customer(self):
        mapper = TimesheetMapper()
        settings = _make_settings(default_customer="Fallback Corp")
        log = _make_log(project=None, connectteam_job_id="")

        result = mapper._resolve_customer(log, settings)
        assert result == "Fallback Corp"


# -----------------------------------------------------------------------
# TestIsBillable
# -----------------------------------------------------------------------
class TestIsBillable:
    def test_mapping_billable(self):
        mapper = TimesheetMapper()
        mapping_row = _make_job_mapping(connectteam_job_id="job-200", is_billable=1)
        settings = _make_settings(job_mappings=[mapping_row])
        log = _make_log(connectteam_job_id="job-200")
        assert mapper._is_billable(log, settings) is True

    def test_mapping_not_billable(self):
        mapper = TimesheetMapper()
        mapping_row = _make_job_mapping(connectteam_job_id="job-200", is_billable=0)
        settings = _make_settings(job_mappings=[mapping_row])
        log = _make_log(connectteam_job_id="job-200")
        assert mapper._is_billable(log, settings) is False

    def test_no_mapping_defaults_true(self):
        mapper = TimesheetMapper()
        settings = _make_settings(job_mappings=[])
        log = _make_log(connectteam_job_id="")
        assert mapper._is_billable(log, settings) is True


# -----------------------------------------------------------------------
# TestCreateTimesheet
# -----------------------------------------------------------------------
class TestCreateTimesheet:
    def test_single_log(self):
        mapper = TimesheetMapper()
        ts_doc = FakeDocument(doctype="Timesheet")
        ts_doc.name = "TS-001"
        ts_doc.time_logs = []
        frappe.new_doc.return_value = ts_doc

        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 50.0
        emp_doc.connectteam_billing_currency = "AUD"
        frappe.get_doc.return_value = emp_doc

        settings = _make_settings()
        log = _make_log()

        result = mapper._create_timesheet("HR-EMP-001", "2024-06-15", [log], settings)
        assert result is not None
        assert result.employee == "HR-EMP-001"
        assert len(result.time_logs) == 1

    def test_multiple_logs(self):
        mapper = TimesheetMapper()
        ts_doc = FakeDocument(doctype="Timesheet")
        ts_doc.name = "TS-002"
        ts_doc.time_logs = []
        frappe.new_doc.return_value = ts_doc

        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 0
        frappe.get_doc.return_value = emp_doc

        settings = _make_settings()
        log1 = _make_log(name="L1", clock_in_time="2024-06-15 08:00:00", clock_out_time="2024-06-15 12:00:00")
        log2 = _make_log(name="L2", clock_in_time="2024-06-15 13:00:00", clock_out_time="2024-06-15 17:00:00")

        result = mapper._create_timesheet("HR-EMP-001", "2024-06-15", [log1, log2], settings)
        assert len(result.time_logs) == 2

    def test_billing_amount_calculated(self):
        mapper = TimesheetMapper()
        ts_doc = FakeDocument(doctype="Timesheet")
        ts_doc.name = "TS-003"
        ts_doc.time_logs = []
        frappe.new_doc.return_value = ts_doc

        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 100.0
        emp_doc.connectteam_billing_currency = "AUD"
        frappe.get_doc.return_value = emp_doc

        settings = _make_settings()
        log = _make_log(net_hours=8.0)

        result = mapper._create_timesheet("HR-EMP-001", "2024-06-15", [log], settings)
        time_log_row = result.time_logs[0]
        assert time_log_row.billing_amount == 800.0

    def test_auto_submit_on(self):
        mapper = TimesheetMapper()
        ts_doc = FakeDocument(doctype="Timesheet")
        ts_doc.name = "TS-004"
        ts_doc.time_logs = []
        ts_doc.submit = MagicMock()
        frappe.new_doc.return_value = ts_doc

        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 0
        frappe.get_doc.return_value = emp_doc

        settings = _make_settings(auto_submit_timesheets=True)
        log = _make_log()

        mapper._create_timesheet("HR-EMP-001", "2024-06-15", [log], settings)
        ts_doc.submit.assert_called_once()

    def test_auto_submit_off(self):
        mapper = TimesheetMapper()
        ts_doc = FakeDocument(doctype="Timesheet")
        ts_doc.name = "TS-005"
        ts_doc.time_logs = []
        ts_doc.submit = MagicMock()
        frappe.new_doc.return_value = ts_doc

        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 0
        frappe.get_doc.return_value = emp_doc

        settings = _make_settings(auto_submit_timesheets=False)
        log = _make_log()

        mapper._create_timesheet("HR-EMP-001", "2024-06-15", [log], settings)
        ts_doc.submit.assert_not_called()

    def test_log_status_updated(self):
        mapper = TimesheetMapper()
        ts_doc = FakeDocument(doctype="Timesheet")
        ts_doc.name = "TS-006"
        ts_doc.time_logs = []
        frappe.new_doc.return_value = ts_doc

        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 0
        frappe.get_doc.return_value = emp_doc

        settings = _make_settings()
        log = _make_log()

        mapper._create_timesheet("HR-EMP-001", "2024-06-15", [log], settings)
        assert log.sync_status == "Mapped"
        assert log.erp_timesheet == "TS-006"


# -----------------------------------------------------------------------
# TestCreateTimesheetsFromLogs
# -----------------------------------------------------------------------
class TestCreateTimesheetsFromLogs:
    def test_groups_and_creates(self):
        mapper = TimesheetMapper()
        settings = _make_settings()
        frappe.get_single.return_value = settings

        ts_doc = FakeDocument(doctype="Timesheet")
        ts_doc.name = "TS-GRP-001"
        ts_doc.time_logs = []
        frappe.new_doc.return_value = ts_doc

        emp_doc = FakeDocument()
        emp_doc.connectteam_billing_rate = 0
        frappe.get_doc.return_value = emp_doc

        log1 = _make_log(name="L1", employee="E1", clock_in_time="2024-06-15 08:00:00")
        log2 = _make_log(name="L2", employee="E2", clock_in_time="2024-06-15 08:00:00")

        result = mapper.create_timesheets_from_logs([log1, log2])
        assert result["created"] == 2
