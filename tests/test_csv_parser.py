"""Tests for switchedon.switchedon.parsers.csv_parser"""

import os
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from switchedon.switchedon.parsers.csv_parser import (
    _detect_columns,
    _normalize_row,
    _parse_datetime,
    _parse_float,
    _parse_hours,
    parse_csv_file,
)
from tests.fixtures.sample_data import (
    SAMPLE_CSV_HEADERS_ALTERNATE,
    SAMPLE_CSV_HEADERS_STANDARD,
)


# -----------------------------------------------------------------------
# TestParseHours
# -----------------------------------------------------------------------
class TestParseHours:
    def test_hh_mm_format(self):
        assert _parse_hours("8:30") == 8.5

    def test_hh_mm_ss_format(self):
        result = _parse_hours("8:30:15")
        assert abs(result - 8.5) < 0.02  # ~8.504

    def test_decimal_string(self):
        assert _parse_hours("7.75") == 7.75

    def test_empty_string(self):
        assert _parse_hours("") == 0

    def test_none_value(self):
        assert _parse_hours(None) == 0

    def test_zero(self):
        assert _parse_hours("0:00") == 0

    def test_invalid_string(self):
        assert _parse_hours("not-a-number") == 0


# -----------------------------------------------------------------------
# TestParseFloat
# -----------------------------------------------------------------------
class TestParseFloat:
    def test_normal_float(self):
        assert _parse_float("1.5") == 1.5

    def test_comma_decimal(self):
        assert _parse_float("1,5") == 1.5

    def test_empty_string(self):
        assert _parse_float("") == 0

    def test_none_value(self):
        assert _parse_float(None) == 0

    def test_invalid_string(self):
        assert _parse_float("abc") == 0


# -----------------------------------------------------------------------
# TestParseDatetime
# -----------------------------------------------------------------------
class TestParseDatetime:
    def test_iso_format(self):
        result = _parse_datetime("2024-06-15 08:30:00")
        assert result == datetime(2024, 6, 15, 8, 30, 0)

    def test_european_format(self):
        result = _parse_datetime("15/06/2024 08:30:00")
        assert result == datetime(2024, 6, 15, 8, 30, 0)

    def test_us_format(self):
        # m/d/Y – 06/15/2024 could match d/m if d<=12, but 15 > 12 so
        # d/m/Y will fail and m/d/Y won't either. Use unambiguous month.
        result = _parse_datetime("01/15/2024 08:30:00")
        # d/m tries 01 as day, 15 as month -> fails (month 15 invalid)
        # m/d tries 01 as month, 15 as day -> success
        assert result == datetime(2024, 1, 15, 8, 30, 0)

    def test_custom_format_takes_priority(self):
        result = _parse_datetime("15-06-2024 08:30", date_format="%d-%m-%Y %H:%M")
        assert result == datetime(2024, 6, 15, 8, 30)

    def test_already_datetime(self):
        dt = datetime(2024, 6, 15, 8, 30)
        assert _parse_datetime(dt) is dt

    def test_none_value(self):
        assert _parse_datetime(None) is None

    def test_unparseable_returns_none(self):
        result = _parse_datetime("not-a-date")
        assert result is None


# -----------------------------------------------------------------------
# TestDetectColumns
# -----------------------------------------------------------------------
class TestDetectColumns:
    def test_standard_headers(self):
        mapping = _detect_columns(SAMPLE_CSV_HEADERS_STANDARD)
        assert mapping["employee_name"] == "Employee Name"
        assert mapping["clock_in"] == "Clock In"
        assert mapping["clock_out"] == "Clock Out"
        assert mapping["total_hours"] == "Total Hours"

    def test_alternate_headers(self):
        mapping = _detect_columns(SAMPLE_CSV_HEADERS_ALTERNATE)
        assert mapping["employee_name"] == "Full Name"
        assert mapping["clock_in"] == "Start Time"
        assert mapping["clock_out"] == "End Time"
        assert mapping["total_hours"] == "Duration"

    def test_mixed_case(self):
        headers = ["EMPLOYEE NAME", "Clock In", "clock out"]
        mapping = _detect_columns(headers)
        assert "employee_name" in mapping
        assert "clock_in" in mapping
        assert "clock_out" in mapping

    def test_empty_headers(self):
        assert _detect_columns([]) == {}
        assert _detect_columns(None) == {}

    def test_unknown_headers_ignored(self):
        mapping = _detect_columns(["Foo", "Bar", "Employee Name"])
        assert len(mapping) == 1
        assert mapping["employee_name"] == "Employee Name"


# -----------------------------------------------------------------------
# TestNormalizeRow
# -----------------------------------------------------------------------
class TestNormalizeRow:
    def test_full_row(self):
        column_mapping = _detect_columns(SAMPLE_CSV_HEADERS_STANDARD)
        row = {
            "Employee Name": "Jane Doe",
            "User ID": "uid-1",
            "Clock In": "2024-06-15 08:00:00",
            "Clock Out": "2024-06-15 16:30:00",
            "Total Hours": "8:30",
            "Break": "30",
            "Job": "Dev Work",
            "Job ID": "j-1",
            "Notes": "Test note",
        }
        result = _normalize_row(row, column_mapping)
        assert result is not None
        assert result["employee_name"] == "Jane Doe"
        assert result["total_hours"] == 8.5
        assert result["break_duration_minutes"] == 30.0
        assert result["id"].startswith("csv-")

    def test_missing_required_fields_returns_none(self):
        column_mapping = _detect_columns(SAMPLE_CSV_HEADERS_STANDARD)
        row = {
            "Employee Name": "",
            "User ID": "",
            "Clock In": "",
            "Clock Out": "",
            "Total Hours": "",
            "Break": "",
            "Job": "",
            "Job ID": "",
            "Notes": "",
        }
        assert _normalize_row(row, column_mapping) is None

    def test_datetime_object_values(self):
        column_mapping = _detect_columns(SAMPLE_CSV_HEADERS_STANDARD)
        row = {
            "Employee Name": "Jane Doe",
            "User ID": "uid-1",
            "Clock In": datetime(2024, 6, 15, 8, 0),
            "Clock Out": datetime(2024, 6, 15, 16, 30),
            "Total Hours": "8:30",
            "Break": "0",
            "Job": "",
            "Job ID": "",
            "Notes": "",
        }
        result = _normalize_row(row, column_mapping)
        assert result is not None
        assert "2024-06-15 08:00:00" in result["clock_in"]


# -----------------------------------------------------------------------
# TestParseCsvFile – extension dispatch
# -----------------------------------------------------------------------
class TestParseCsvFile:
    @patch("switchedon.switchedon.parsers.csv_parser._parse_csv", return_value=[{"id": "1"}])
    def test_csv_extension(self, mock_parse):
        result = parse_csv_file("/tmp/test.csv")
        mock_parse.assert_called_once_with("/tmp/test.csv", None)
        assert result == [{"id": "1"}]

    @patch("switchedon.switchedon.parsers.csv_parser._parse_excel", return_value=[{"id": "2"}])
    def test_xlsx_extension(self, mock_parse):
        result = parse_csv_file("/tmp/test.xlsx")
        mock_parse.assert_called_once_with("/tmp/test.xlsx", None)
        assert result == [{"id": "2"}]

    def test_unsupported_extension_throws(self):
        import frappe
        with pytest.raises(Exception, match="Unsupported file format"):
            parse_csv_file("/tmp/test.pdf")


# -----------------------------------------------------------------------
# TestParseCsvIntegration – real CSV files
# -----------------------------------------------------------------------
class TestParseCsvIntegration:
    @pytest.mark.slow
    def test_parse_real_csv(self, tmp_path):
        csv_content = "Employee Name,Clock In,Clock Out,Total Hours,Break\nJohn,2024-06-15 08:00:00,2024-06-15 16:30:00,8:30,30\n"
        f = tmp_path / "test.csv"
        f.write_text(csv_content)
        result = parse_csv_file(str(f))
        assert len(result) == 1
        assert result[0]["employee_name"] == "John"
        assert result[0]["total_hours"] == 8.5

    @pytest.mark.slow
    def test_bom_handling(self, tmp_path):
        # Write raw bytes: BOM + CSV content
        raw = b"\xef\xbb\xbfEmployee Name,Clock In,Clock Out,Total Hours\nAlice,2024-01-01 09:00:00,2024-01-01 17:00:00,8:00\n"
        f = tmp_path / "bom.csv"
        f.write_bytes(raw)
        result = parse_csv_file(str(f))
        assert len(result) == 1
        assert result[0]["employee_name"] == "Alice"

    @pytest.mark.slow
    def test_dialect_sniffing_semicolons(self, tmp_path):
        csv_content = "Employee Name;Clock In;Clock Out;Total Hours\nBob;2024-03-01 07:00:00;2024-03-01 15:00:00;8:00\n"
        f = tmp_path / "semi.csv"
        f.write_text(csv_content)
        result = parse_csv_file(str(f))
        assert len(result) == 1
        assert result[0]["employee_name"] == "Bob"


# -----------------------------------------------------------------------
# TestParseExcelIntegration – real XLSX via openpyxl
# -----------------------------------------------------------------------
class TestParseExcelIntegration:
    @pytest.mark.slow
    def test_parse_real_xlsx(self, tmp_path):
        openpyxl = pytest.importorskip("openpyxl")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Employee Name", "Clock In", "Clock Out", "Total Hours", "Break"])
        ws.append(["Jane", "2024-06-15 08:00:00", "2024-06-15 16:30:00", "8:30", "30"])
        fpath = str(tmp_path / "test.xlsx")
        wb.save(fpath)

        result = parse_csv_file(fpath)
        assert len(result) == 1
        assert result[0]["employee_name"] == "Jane"

    @pytest.mark.slow
    def test_empty_workbook(self, tmp_path):
        openpyxl = pytest.importorskip("openpyxl")
        wb = openpyxl.Workbook()
        fpath = str(tmp_path / "empty.xlsx")
        wb.save(fpath)

        result = parse_csv_file(fpath)
        assert result == []
