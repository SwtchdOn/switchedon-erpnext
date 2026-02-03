"""Tests for switchedon.switchedon.sync.dedup"""

import frappe
import pytest

from switchedon.switchedon.sync.dedup import (
    generate_csv_activity_id,
    is_duplicate,
)


class TestGenerateCsvActivityId:
    def test_deterministic(self):
        id1 = generate_csv_activity_id("Alice", "2024-01-01 08:00", "2024-01-01 16:00")
        id2 = generate_csv_activity_id("Alice", "2024-01-01 08:00", "2024-01-01 16:00")
        assert id1 == id2

    def test_csv_prefix(self):
        result = generate_csv_activity_id("Alice", "2024-01-01 08:00", "2024-01-01 16:00")
        assert result.startswith("csv-")

    def test_total_length(self):
        result = generate_csv_activity_id("Alice", "2024-01-01 08:00", "2024-01-01 16:00")
        assert len(result) == 20  # "csv-" (4) + 16 hex chars

    def test_different_inputs_differ(self):
        id1 = generate_csv_activity_id("Alice", "2024-01-01 08:00", "2024-01-01 16:00")
        id2 = generate_csv_activity_id("Bob", "2024-01-01 08:00", "2024-01-01 16:00")
        assert id1 != id2


class TestIsDuplicate:
    def test_exists_returns_true(self):
        frappe.db.exists.return_value = "CT-LOG-00001"
        assert is_duplicate("act-123") == "CT-LOG-00001"

    def test_not_exists_returns_false(self):
        frappe.db.exists.return_value = False
        assert is_duplicate("act-123") is False
