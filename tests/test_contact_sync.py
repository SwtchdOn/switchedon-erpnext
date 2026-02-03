"""Tests for switchedon.switchedon.opensolar.sync.contact_sync"""

from unittest.mock import MagicMock, patch

import frappe
import pytest

from switchedon.switchedon.opensolar.sync.contact_sync import (
    ContactSync,
    _create_sync_log,
    _finalize_sync_log,
    _upsert_contact,
)
from tests.conftest import FakeDocument
from tests.fixtures.sample_data import SAMPLE_OPENSOLAR_CONTACT


def _make_settings(**overrides):
    settings = FakeDocument()
    settings.doctype = "OpenSolar Settings"
    settings.contact_create_as = overrides.get("contact_create_as", "Customer")
    return settings


class TestUpsertContactAsCustomer:
    def test_creates_new_customer(self):
        frappe.db.get_value.return_value = None
        new_doc = FakeDocument()
        frappe.new_doc.return_value = new_doc
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        _upsert_contact(SAMPLE_OPENSOLAR_CONTACT, "Customer", stats)

        assert stats["created"] == 1
        assert new_doc.customer_name == "Jane Smith"
        assert new_doc.opensolar_contact_id == "contact-001"

    def test_updates_existing_customer(self):
        frappe.db.get_value.return_value = "CUST-001"
        existing_doc = FakeDocument()
        existing_doc.name = "CUST-001"
        frappe.get_doc.return_value = existing_doc
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        _upsert_contact(SAMPLE_OPENSOLAR_CONTACT, "Customer", stats)

        assert stats["updated"] == 1
        assert existing_doc.customer_name == "Jane Smith"

    def test_missing_id_counts_error(self):
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        _upsert_contact({"first_name": "No ID"}, "Customer", stats)

        assert stats["errors"] == 1


class TestUpsertContactAsLead:
    def test_creates_new_lead(self):
        frappe.db.get_value.return_value = None
        new_doc = FakeDocument()
        frappe.new_doc.return_value = new_doc
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        _upsert_contact(SAMPLE_OPENSOLAR_CONTACT, "Lead", stats)

        assert stats["created"] == 1
        assert new_doc.lead_name == "Jane Smith"
        assert new_doc.first_name == "Jane"
        assert new_doc.last_name == "Smith"

    def test_updates_existing_lead(self):
        frappe.db.get_value.return_value = "LEAD-001"
        existing_doc = FakeDocument()
        existing_doc.name = "LEAD-001"
        frappe.get_doc.return_value = existing_doc
        stats = {"fetched": 1, "created": 0, "updated": 0, "errors": 0, "error_messages": []}

        _upsert_contact(SAMPLE_OPENSOLAR_CONTACT, "Lead", stats)

        assert stats["updated"] == 1
        assert existing_doc.lead_name == "Jane Smith"


class TestFinalizeSyncLog:
    def test_success_status(self):
        sync_log = FakeDocument(doctype="OpenSolar Sync Log")
        stats = {"fetched": 5, "created": 5, "updated": 0, "errors": 0, "error_messages": []}
        _finalize_sync_log(sync_log, stats)
        assert sync_log.status == "Success"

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


class TestSyncContacts:
    @patch("switchedon.switchedon.opensolar.sync.contact_sync._finalize_sync_log")
    @patch("switchedon.switchedon.opensolar.sync.contact_sync._upsert_contact")
    @patch("switchedon.switchedon.opensolar.sync.contact_sync._create_sync_log")
    def test_happy_path(self, mock_create_log, mock_upsert, mock_finalize):
        sync_log = FakeDocument(doctype="OpenSolar Sync Log")
        mock_create_log.return_value = sync_log

        settings = _make_settings(contact_create_as="Customer")
        frappe.get_single.return_value = settings

        with patch("switchedon.switchedon.opensolar.api.client.OpenSolarClient") as MockClient:
            mock_client = MagicMock()
            mock_client.get_contacts.return_value = [SAMPLE_OPENSOLAR_CONTACT] * 2
            MockClient.return_value = mock_client

            ContactSync.sync_contacts()

        mock_finalize.assert_called_once()

    @patch("switchedon.switchedon.opensolar.sync.contact_sync._create_sync_log")
    def test_exception_marks_failed(self, mock_create_log):
        sync_log = FakeDocument(doctype="OpenSolar Sync Log")
        mock_create_log.return_value = sync_log

        settings = _make_settings()
        frappe.get_single.return_value = settings

        with patch("switchedon.switchedon.opensolar.api.client.OpenSolarClient") as MockClient:
            MockClient.side_effect = Exception("Connection failed")
            ContactSync.sync_contacts()

        assert sync_log.status == "Failed"
