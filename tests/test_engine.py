"""Tests for switchedon.switchedon.sync.engine"""

from unittest.mock import MagicMock, patch, call

import frappe
import pytest

from switchedon.switchedon.sync.engine import (
    SyncEngine,
    _create_sync_log,
    _create_timesheet_log,
    _find_job_mapping,
    _finalize_sync_log,
    _process_activities,
)
from tests.conftest import FakeDocument
from tests.fixtures.sample_data import SAMPLE_API_ACTIVITY, SAMPLE_CSV_ACTIVITY


def _make_settings(**overrides):
    settings = FakeDocument()
    settings.doctype = "ConnectTeam Settings"
    settings.job_mappings = overrides.pop("job_mappings", [])
    settings.default_company = overrides.pop("default_company", "Test Co")
    settings.sync_start_date = overrides.pop("sync_start_date", "2024-01-01")
    for k, v in overrides.items():
        setattr(settings, k, v)
    return settings


def _make_job_mapping_row(**kwargs):
    row = MagicMock()
    row.connectteam_job_id = kwargs.get("connectteam_job_id", "job-200")
    row.project = kwargs.get("project", "PROJ-001")
    row.task = kwargs.get("task", "TASK-001")
    row.customer = kwargs.get("customer", "Acme Corp")
    row.is_billable = kwargs.get("is_billable", 1)
    return row


# -----------------------------------------------------------------------
# TestFindJobMapping
# -----------------------------------------------------------------------
class TestFindJobMapping:
    def test_match_found(self):
        row = _make_job_mapping_row(connectteam_job_id="job-200")
        settings = _make_settings(job_mappings=[row])
        result = _find_job_mapping("job-200", settings)
        assert result is not None
        assert result["project"] == "PROJ-001"
        assert result["customer"] == "Acme Corp"

    def test_no_match(self):
        row = _make_job_mapping_row(connectteam_job_id="job-999")
        settings = _make_settings(job_mappings=[row])
        assert _find_job_mapping("job-200", settings) is None

    def test_empty_mappings(self):
        settings = _make_settings(job_mappings=[])
        assert _find_job_mapping("job-200", settings) is None


# -----------------------------------------------------------------------
# TestProcessActivities
# -----------------------------------------------------------------------
class TestProcessActivities:
    @patch("switchedon.switchedon.sync.engine._create_timesheet_log")
    @patch("switchedon.switchedon.sync.engine.is_duplicate", return_value=False)
    def test_all_new(self, mock_dup, mock_create):
        mock_create.return_value = MagicMock()
        settings = _make_settings()
        activities = [SAMPLE_API_ACTIVITY, {**SAMPLE_API_ACTIVITY, "id": "act-002"}]

        stats = _process_activities(activities, "batch-1", "API", settings)
        assert stats["fetched"] == 2
        assert stats["created"] == 2
        assert stats["duplicates"] == 0

    @patch("switchedon.switchedon.sync.engine._create_timesheet_log")
    @patch("switchedon.switchedon.sync.engine.is_duplicate", return_value=True)
    def test_all_duplicates(self, mock_dup, mock_create):
        settings = _make_settings()
        activities = [SAMPLE_API_ACTIVITY]

        stats = _process_activities(activities, "batch-1", "API", settings)
        assert stats["duplicates"] == 1
        assert stats["created"] == 0
        mock_create.assert_not_called()

    @patch("switchedon.switchedon.sync.engine.is_duplicate", return_value=False)
    def test_missing_id(self, mock_dup):
        settings = _make_settings()
        activities = [{"employee_name": "John"}]  # no "id" key

        stats = _process_activities(activities, "batch-1", "API", settings)
        assert stats["errors"] == 1
        assert "missing ID" in stats["error_messages"][0]

    @patch("switchedon.switchedon.sync.engine._create_timesheet_log")
    @patch("switchedon.switchedon.sync.engine.is_duplicate")
    def test_mixed_activities(self, mock_dup, mock_create):
        mock_dup.side_effect = [False, True, False]
        mock_create.return_value = MagicMock()
        settings = _make_settings()
        activities = [
            {**SAMPLE_API_ACTIVITY, "id": "a1"},
            {**SAMPLE_API_ACTIVITY, "id": "a2"},
            {**SAMPLE_API_ACTIVITY, "id": "a3"},
        ]

        stats = _process_activities(activities, "batch-1", "API", settings)
        assert stats["created"] == 2
        assert stats["duplicates"] == 1

    @patch("switchedon.switchedon.sync.engine._create_timesheet_log")
    @patch("switchedon.switchedon.sync.engine.is_duplicate", return_value=False)
    def test_exception_handling(self, mock_dup, mock_create):
        mock_create.side_effect = Exception("DB error")
        settings = _make_settings()
        activities = [SAMPLE_API_ACTIVITY]

        stats = _process_activities(activities, "batch-1", "API", settings)
        assert stats["errors"] == 1
        assert stats["created"] == 0


# -----------------------------------------------------------------------
# TestCreateTimesheetLog
# -----------------------------------------------------------------------
class TestCreateTimesheetLog:
    def test_api_format_fields(self):
        log_doc = FakeDocument()
        frappe.new_doc.return_value = log_doc
        settings = _make_settings()

        result = _create_timesheet_log(SAMPLE_API_ACTIVITY, "act-api-001", "batch-1", "API", settings)
        assert result is not None
        assert log_doc.connectteam_activity_id == "act-api-001"
        assert log_doc.employee_name_ct == "John Smith"
        assert log_doc.source_type == "API"

    def test_csv_format_fields(self):
        log_doc = FakeDocument()
        frappe.new_doc.return_value = log_doc
        settings = _make_settings()

        result = _create_timesheet_log(SAMPLE_CSV_ACTIVITY, "csv-abc123", "batch-2", "CSV", settings)
        assert result is not None
        assert log_doc.source_type == "CSV"
        assert log_doc.employee_name_ct == "John Smith"

    def test_employee_mapping(self):
        log_doc = FakeDocument()
        frappe.new_doc.return_value = log_doc
        frappe.db.get_value.return_value = "HR-EMP-001"
        settings = _make_settings()

        _create_timesheet_log(SAMPLE_API_ACTIVITY, "act-1", "b-1", "API", settings)
        assert log_doc.employee == "HR-EMP-001"

    def test_project_mapping_via_job(self):
        log_doc = FakeDocument()
        frappe.new_doc.return_value = log_doc
        row = _make_job_mapping_row(connectteam_job_id="job-200", project="PROJ-X")
        settings = _make_settings(job_mappings=[row])

        _create_timesheet_log(SAMPLE_API_ACTIVITY, "act-1", "b-1", "API", settings)
        assert log_doc.project == "PROJ-X"

    def test_hours_calculation_from_clock_times(self):
        log_doc = FakeDocument()
        frappe.new_doc.return_value = log_doc
        settings = _make_settings()

        activity = {
            "id": "act-hours",
            "userId": "u1",
            "userName": "Test",
            "clockIn": "2024-06-15 08:00:00",
            "clockOut": "2024-06-15 16:30:00",
            "totalHours": 0,
            "breakDuration": 30,
        }
        _create_timesheet_log(activity, "act-hours", "b-1", "API", settings)
        assert log_doc.total_hours == 8.5
        assert log_doc.net_hours == 8.0


# -----------------------------------------------------------------------
# TestFinalizeSyncLog
# -----------------------------------------------------------------------
class TestFinalizeSyncLog:
    def test_success_status(self):
        sync_log = FakeDocument(doctype="ConnectTeam Sync Log")
        stats = {"fetched": 10, "created": 10, "duplicates": 0, "errors": 0, "error_messages": []}
        _finalize_sync_log(sync_log, stats)
        assert sync_log.status == "Success"
        assert sync_log.total_created == 10

    def test_partial_status(self):
        sync_log = FakeDocument(doctype="ConnectTeam Sync Log")
        stats = {"fetched": 10, "created": 5, "duplicates": 3, "errors": 2, "error_messages": ["err1", "err2"]}
        _finalize_sync_log(sync_log, stats)
        assert sync_log.status == "Partial"

    def test_failed_status(self):
        sync_log = FakeDocument(doctype="ConnectTeam Sync Log")
        stats = {"fetched": 10, "created": 0, "duplicates": 0, "errors": 10, "error_messages": ["err"] * 10}
        _finalize_sync_log(sync_log, stats)
        assert sync_log.status == "Failed"

    def test_error_truncation(self):
        sync_log = FakeDocument(doctype="ConnectTeam Sync Log")
        stats = {
            "fetched": 200,
            "created": 0,
            "duplicates": 0,
            "errors": 200,
            "error_messages": [f"err-{i}" for i in range(200)],
        }
        _finalize_sync_log(sync_log, stats)
        # Only first 100 error messages should be included
        lines = sync_log.error_log.split("\n")
        assert len(lines) == 100


# -----------------------------------------------------------------------
# TestSyncFromApi
# -----------------------------------------------------------------------
class TestSyncFromApi:
    @patch("switchedon.switchedon.sync.engine._finalize_sync_log")
    @patch("switchedon.switchedon.sync.engine._process_activities")
    @patch("switchedon.switchedon.sync.engine._create_sync_log")
    def test_happy_path(self, mock_create_log, mock_process, mock_finalize):
        sync_log = FakeDocument(doctype="ConnectTeam Sync Log")
        mock_create_log.return_value = sync_log

        settings = _make_settings()
        frappe.get_single.return_value = settings

        mock_process.return_value = {"fetched": 5, "created": 5, "duplicates": 0, "errors": 0, "error_messages": []}

        with patch("switchedon.switchedon.api.client.ConnectTeamClient") as MockClient:
            mock_client_instance = MagicMock()
            mock_client_instance.get_time_activities.return_value = [SAMPLE_API_ACTIVITY] * 5
            MockClient.return_value = mock_client_instance

            SyncEngine.sync_from_api(from_date="2024-01-01", to_date="2024-01-31")

        mock_process.assert_called_once()
        mock_finalize.assert_called_once()

    @patch("switchedon.switchedon.sync.engine._create_sync_log")
    def test_exception_marks_failed(self, mock_create_log):
        sync_log = FakeDocument(doctype="ConnectTeam Sync Log")
        mock_create_log.return_value = sync_log

        settings = _make_settings()
        frappe.get_single.return_value = settings

        with patch("switchedon.switchedon.api.client.ConnectTeamClient") as MockClient:
            MockClient.side_effect = Exception("Connection failed")
            SyncEngine.sync_from_api()

        assert sync_log.status == "Failed"


# -----------------------------------------------------------------------
# TestSyncFromCsv
# -----------------------------------------------------------------------
class TestSyncFromCsv:
    @patch("switchedon.switchedon.sync.engine._finalize_sync_log")
    @patch("switchedon.switchedon.sync.engine._process_activities")
    @patch("switchedon.switchedon.sync.engine._create_sync_log")
    def test_happy_path(self, mock_create_log, mock_process, mock_finalize):
        sync_log = FakeDocument(doctype="ConnectTeam Sync Log")
        mock_create_log.return_value = sync_log

        settings = _make_settings()
        frappe.get_single.return_value = settings

        mock_process.return_value = {"fetched": 3, "created": 3, "duplicates": 0, "errors": 0, "error_messages": []}

        with patch("switchedon.switchedon.parsers.csv_parser.parse_csv_file") as mock_parse:
            mock_parse.return_value = [SAMPLE_CSV_ACTIVITY] * 3
            SyncEngine.sync_from_csv("/files/test.csv")

        mock_process.assert_called_once()

    @patch("switchedon.switchedon.sync.engine._create_sync_log")
    def test_exception_marks_failed(self, mock_create_log):
        sync_log = FakeDocument(doctype="ConnectTeam Sync Log")
        mock_create_log.return_value = sync_log

        settings = _make_settings()
        frappe.get_single.return_value = settings

        with patch("switchedon.switchedon.parsers.csv_parser.parse_csv_file") as mock_parse:
            mock_parse.side_effect = Exception("File not found")
            SyncEngine.sync_from_csv("/files/bad.csv")

        assert sync_log.status == "Failed"
