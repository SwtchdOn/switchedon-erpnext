"""Tests for switchedon.switchedon.opensolar.sync.project_sync"""

from unittest.mock import MagicMock, patch

import frappe
import pytest

from switchedon.switchedon.opensolar.sync.project_sync import (
    ProjectSync,
    _create_sync_log,
    _finalize_sync_log,
    _upsert_project,
)
from tests.conftest import FakeDocument
from tests.fixtures.sample_data import SAMPLE_OPENSOLAR_PROJECT


def _make_settings(**overrides):
    settings = FakeDocument()
    settings.doctype = "OpenSolar Settings"
    settings.default_company = overrides.get("default_company", "Test Co")
    return settings


class TestUpsertProject:
    def test_creates_new_project(self):
        frappe.db.get_value.return_value = None
        new_doc = FakeDocument()
        frappe.new_doc.return_value = new_doc
        settings = _make_settings()
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        _upsert_project(SAMPLE_OPENSOLAR_PROJECT, settings, stats)

        assert stats["created"] == 1
        assert new_doc.project_name == "Solar Install - 123 Main St"
        assert new_doc.opensolar_project_id == "proj-001"
        assert new_doc.company == "Test Co"

    def test_updates_existing_project(self):
        frappe.db.get_value.return_value = "PROJ-001"
        existing_doc = FakeDocument()
        existing_doc.name = "PROJ-001"
        frappe.get_doc.return_value = existing_doc
        settings = _make_settings()
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        _upsert_project(SAMPLE_OPENSOLAR_PROJECT, settings, stats)

        assert stats["updated"] == 1
        assert existing_doc.project_name == "Solar Install - 123 Main St"

    def test_missing_id_counts_error(self):
        settings = _make_settings()
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        _upsert_project({"title": "No ID"}, settings, stats)

        assert stats["errors"] == 1

    def test_stage_maps_to_status(self):
        frappe.db.get_value.return_value = None
        new_doc = FakeDocument()
        frappe.new_doc.return_value = new_doc
        settings = _make_settings()
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        project = {**SAMPLE_OPENSOLAR_PROJECT, "stage": "completed"}
        _upsert_project(project, settings, stats)

        assert new_doc.status == "Completed"

    def test_unknown_stage_defaults_to_open(self):
        frappe.db.get_value.return_value = None
        new_doc = FakeDocument()
        frappe.new_doc.return_value = new_doc
        settings = _make_settings()
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        project = {**SAMPLE_OPENSOLAR_PROJECT, "stage": "unknown_stage"}
        _upsert_project(project, settings, stats)

        assert new_doc.status == "Open"


class TestFinalizeSyncLog:
    def test_success_status(self):
        sync_log = FakeDocument(doctype="OpenSolar Sync Log")
        stats = {"fetched": 5, "created": 5, "updated": 0, "errors": 0, "error_messages": []}
        _finalize_sync_log(sync_log, stats)
        assert sync_log.status == "Success"
        assert sync_log.total_created == 5

    def test_partial_status(self):
        sync_log = FakeDocument(doctype="OpenSolar Sync Log")
        stats = {"fetched": 5, "created": 3, "updated": 0, "errors": 2, "error_messages": ["e1", "e2"]}
        _finalize_sync_log(sync_log, stats)
        assert sync_log.status == "Partial"

    def test_failed_status(self):
        sync_log = FakeDocument(doctype="OpenSolar Sync Log")
        stats = {"fetched": 5, "created": 0, "updated": 0, "errors": 5, "error_messages": ["e"] * 5}
        _finalize_sync_log(sync_log, stats)
        assert sync_log.status == "Failed"


class TestSyncProjects:
    @patch("switchedon.switchedon.opensolar.sync.project_sync._finalize_sync_log")
    @patch("switchedon.switchedon.opensolar.sync.project_sync._upsert_project")
    @patch("switchedon.switchedon.opensolar.sync.project_sync._create_sync_log")
    def test_happy_path(self, mock_create_log, mock_upsert, mock_finalize):
        sync_log = FakeDocument(doctype="OpenSolar Sync Log")
        mock_create_log.return_value = sync_log

        settings = _make_settings()
        frappe.get_single.return_value = settings

        with patch("switchedon.switchedon.opensolar.api.client.OpenSolarClient") as MockClient:
            mock_client = MagicMock()
            mock_client.get_projects.return_value = [SAMPLE_OPENSOLAR_PROJECT] * 3
            MockClient.return_value = mock_client

            ProjectSync.sync_projects()

        mock_finalize.assert_called_once()

    @patch("switchedon.switchedon.opensolar.sync.project_sync._create_sync_log")
    def test_exception_marks_failed(self, mock_create_log):
        sync_log = FakeDocument(doctype="OpenSolar Sync Log")
        mock_create_log.return_value = sync_log

        settings = _make_settings()
        frappe.get_single.return_value = settings

        with patch("switchedon.switchedon.opensolar.api.client.OpenSolarClient") as MockClient:
            MockClient.side_effect = Exception("Connection failed")
            ProjectSync.sync_projects()

        assert sync_log.status == "Failed"
