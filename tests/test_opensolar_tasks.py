"""Tests for switchedon.switchedon.opensolar.tasks"""

from unittest.mock import MagicMock, patch

import frappe
import pytest

from tests.conftest import FakeDocument


def _make_settings(**overrides):
    settings = FakeDocument()
    settings.doctype = "OpenSolar Settings"
    settings.enable_auto_sync = overrides.get("enable_auto_sync", True)
    settings.sync_frequency = overrides.get("sync_frequency", "Hourly")
    settings.password = overrides.get("password", "test-pass")
    settings._password = overrides.get("password", "test-pass")
    return settings


class TestRunScheduledSync:
    def test_disabled_auto_sync(self):
        settings = _make_settings(enable_auto_sync=False)
        frappe.get_single.return_value = settings

        from switchedon.switchedon.opensolar.tasks import _run_scheduled_sync

        with patch("switchedon.switchedon.opensolar.sync.project_sync.ProjectSync") as MockProject:
            with patch("switchedon.switchedon.opensolar.sync.contact_sync.ContactSync") as MockContact:
                _run_scheduled_sync(["Hourly"])
                MockProject.sync_projects.assert_not_called()
                MockContact.sync_contacts.assert_not_called()

    def test_frequency_mismatch(self):
        settings = _make_settings(sync_frequency="Daily")
        frappe.get_single.return_value = settings

        from switchedon.switchedon.opensolar.tasks import _run_scheduled_sync

        with patch("switchedon.switchedon.opensolar.sync.project_sync.ProjectSync") as MockProject:
            with patch("switchedon.switchedon.opensolar.sync.contact_sync.ContactSync") as MockContact:
                _run_scheduled_sync(["Hourly"])
                MockProject.sync_projects.assert_not_called()
                MockContact.sync_contacts.assert_not_called()

    def test_no_password(self):
        settings = _make_settings(password=None)
        settings._password = None
        frappe.get_single.return_value = settings

        from switchedon.switchedon.opensolar.tasks import _run_scheduled_sync

        with patch("switchedon.switchedon.opensolar.sync.project_sync.ProjectSync") as MockProject:
            with patch("switchedon.switchedon.opensolar.sync.contact_sync.ContactSync") as MockContact:
                _run_scheduled_sync(["Hourly"])
                MockProject.sync_projects.assert_not_called()
                MockContact.sync_contacts.assert_not_called()

    def test_all_conditions_met(self):
        settings = _make_settings()
        frappe.get_single.return_value = settings

        from switchedon.switchedon.opensolar.tasks import _run_scheduled_sync

        with patch("switchedon.switchedon.opensolar.sync.project_sync.ProjectSync") as MockProject:
            with patch("switchedon.switchedon.opensolar.sync.contact_sync.ContactSync") as MockContact:
                _run_scheduled_sync(["Hourly"])
                MockProject.sync_projects.assert_called_once()
                MockContact.sync_contacts.assert_called_once()

    def test_settings_exception_returns_silently(self):
        frappe.get_single.side_effect = Exception("DocType not found")

        from switchedon.switchedon.opensolar.tasks import _run_scheduled_sync

        # Should not raise
        _run_scheduled_sync(["Hourly"])


class TestPublicEntryPoints:
    def test_sync_opensolar_hourly(self):
        from switchedon.switchedon.opensolar.tasks import sync_opensolar_hourly

        with patch("switchedon.switchedon.opensolar.tasks._run_scheduled_sync") as mock_run:
            sync_opensolar_hourly()
            mock_run.assert_called_once_with(["Hourly"])

    def test_sync_opensolar_daily(self):
        from switchedon.switchedon.opensolar.tasks import sync_opensolar_daily

        with patch("switchedon.switchedon.opensolar.tasks._run_scheduled_sync") as mock_run:
            sync_opensolar_daily()
            mock_run.assert_called_once_with(["Daily"])

    def test_sync_opensolar_six_hourly(self):
        from switchedon.switchedon.opensolar.tasks import sync_opensolar_six_hourly

        with patch("switchedon.switchedon.opensolar.tasks._run_scheduled_sync") as mock_run:
            sync_opensolar_six_hourly()
            mock_run.assert_called_once_with(["Every 6 Hours"])
