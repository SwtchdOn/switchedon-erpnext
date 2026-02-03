"""Tests for switchedon.switchedon.tasks"""

from unittest.mock import MagicMock, patch

import frappe
import pytest

from tests.conftest import FakeDocument


def _make_settings(**overrides):
    settings = FakeDocument()
    settings.doctype = "ConnectTeam Settings"
    settings.enable_auto_sync = overrides.get("enable_auto_sync", True)
    settings.sync_frequency = overrides.get("sync_frequency", "Hourly")
    settings.api_key = overrides.get("api_key", "test-key")
    settings._api_key = overrides.get("api_key", "test-key")
    return settings


class TestRunScheduledSync:
    def test_disabled_auto_sync(self):
        settings = _make_settings(enable_auto_sync=False)
        frappe.get_single.return_value = settings

        from switchedon.switchedon.tasks import _run_scheduled_sync

        with patch("switchedon.switchedon.sync.engine.SyncEngine") as MockEngine:
            _run_scheduled_sync(["Hourly"])
            MockEngine.sync_from_api.assert_not_called()

    def test_frequency_mismatch(self):
        settings = _make_settings(sync_frequency="Daily")
        frappe.get_single.return_value = settings

        from switchedon.switchedon.tasks import _run_scheduled_sync

        with patch("switchedon.switchedon.sync.engine.SyncEngine") as MockEngine:
            _run_scheduled_sync(["Hourly"])
            MockEngine.sync_from_api.assert_not_called()

    def test_no_api_key(self):
        settings = _make_settings(api_key=None)
        settings._api_key = None
        frappe.get_single.return_value = settings

        from switchedon.switchedon.tasks import _run_scheduled_sync

        with patch("switchedon.switchedon.sync.engine.SyncEngine") as MockEngine:
            _run_scheduled_sync(["Hourly"])
            MockEngine.sync_from_api.assert_not_called()

    def test_all_conditions_met(self):
        settings = _make_settings()
        frappe.get_single.return_value = settings

        from switchedon.switchedon.tasks import _run_scheduled_sync

        with patch("switchedon.switchedon.sync.engine.SyncEngine") as MockEngine:
            _run_scheduled_sync(["Hourly"])
            MockEngine.sync_from_api.assert_called_once()

    def test_settings_exception_returns_silently(self):
        frappe.get_single.side_effect = Exception("DocType not found")

        from switchedon.switchedon.tasks import _run_scheduled_sync

        # Should not raise
        _run_scheduled_sync(["Hourly"])


class TestPublicEntryPoints:
    def test_sync_hourly_calls_run_scheduled(self):
        from switchedon.switchedon.tasks import sync_hourly

        with patch("switchedon.switchedon.tasks._run_scheduled_sync") as mock_run:
            sync_hourly()
            mock_run.assert_called_once_with(["Hourly"])
