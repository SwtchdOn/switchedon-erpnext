import csv
import os
from datetime import datetime

import frappe
from frappe import _

from switchedon.switchedon.sync.dedup import generate_csv_activity_id

# Known ConnectTeam CSV column header variations
COLUMN_MAP = {
    # Employee identifiers
    "employee name": "employee_name",
    "user name": "employee_name",
    "name": "employee_name",
    "full name": "employee_name",
    "worker": "employee_name",
    # User ID
    "user id": "user_id",
    "employee id": "user_id",
    # Clock times
    "clock in": "clock_in",
    "start time": "clock_in",
    "shift start": "clock_in",
    "clock out": "clock_out",
    "end time": "clock_out",
    "shift end": "clock_out",
    # Hours
    "total hours": "total_hours",
    "hours": "total_hours",
    "duration": "total_hours",
    "total": "total_hours",
    # Break
    "break": "break_duration_minutes",
    "break duration": "break_duration_minutes",
    "break (minutes)": "break_duration_minutes",
    "breaks": "break_duration_minutes",
    # Job
    "job": "job_name",
    "job name": "job_name",
    "project": "job_name",
    "job id": "job_id",
    # Notes
    "notes": "notes",
    "comment": "notes",
}


def parse_csv_file(file_path, date_format=None):
    """Parse a ConnectTeam CSV or Excel export into normalized activity dicts.

    Args:
        file_path: Absolute path to the CSV or XLSX file
        date_format: Optional date format string (e.g., '%Y-%m-%d %H:%M:%S')

    Returns:
        List of dicts in the same format as API activities
    """
    ext = os.path.splitext(file_path)[1].lower()

    if ext in (".xlsx", ".xls"):
        return _parse_excel(file_path, date_format)
    elif ext in (".csv", ".tsv"):
        return _parse_csv(file_path, date_format)
    else:
        frappe.throw(_("Unsupported file format: {0}. Use CSV or XLSX.").format(ext))


def _parse_csv(file_path, date_format=None):
    """Parse a CSV file."""
    activities = []

    with open(file_path, "r", encoding="utf-8-sig") as f:
        # Sniff the dialect
        sample = f.read(4096)
        f.seek(0)

        try:
            dialect = csv.Sniffer().sniff(sample)
        except csv.Error:
            dialect = csv.excel

        reader = csv.DictReader(f, dialect=dialect)
        column_mapping = _detect_columns(reader.fieldnames)

        for row in reader:
            activity = _normalize_row(row, column_mapping, date_format)
            if activity:
                activities.append(activity)

    return activities


def _parse_excel(file_path, date_format=None):
    """Parse an Excel file using openpyxl."""
    try:
        from openpyxl import load_workbook
    except ImportError:
        frappe.throw(_("openpyxl is required for Excel import. Install it with: pip install openpyxl"))

    activities = []
    wb = load_workbook(file_path, read_only=True, data_only=True)
    ws = wb.active

    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return activities

    headers = [str(h).strip() if h else "" for h in rows[0]]
    column_mapping = _detect_columns(headers)

    for row_values in rows[1:]:
        row = dict(zip(headers, row_values))
        activity = _normalize_row(row, column_mapping, date_format)
        if activity:
            activities.append(activity)

    wb.close()
    return activities


def _detect_columns(headers):
    """Auto-detect which CSV columns map to which fields.

    Args:
        headers: List of column header strings

    Returns:
        Dict mapping normalized field names to original column headers
    """
    mapping = {}
    if not headers:
        return mapping

    for header in headers:
        if not header:
            continue
        normalized = header.strip().lower()
        if normalized in COLUMN_MAP:
            mapping[COLUMN_MAP[normalized]] = header

    return mapping


def _normalize_row(row, column_mapping, date_format=None):
    """Convert a CSV row into a normalized activity dict.

    Args:
        row: Dict of column_name -> value
        column_mapping: Dict mapping our field names to CSV column names
        date_format: Optional datetime format string

    Returns:
        Normalized activity dict or None if row is empty/invalid
    """
    def get_val(field):
        col = column_mapping.get(field)
        if col:
            val = row.get(col)
            if val is not None:
                return str(val).strip() if not isinstance(val, datetime) else val
        return ""

    employee_name = get_val("employee_name")
    clock_in_raw = get_val("clock_in")
    clock_out_raw = get_val("clock_out")

    if not employee_name and not clock_in_raw:
        return None

    clock_in = _parse_datetime(clock_in_raw, date_format)
    clock_out = _parse_datetime(clock_out_raw, date_format)

    total_hours = _parse_hours(get_val("total_hours"))
    break_minutes = _parse_float(get_val("break_duration_minutes"))

    # Generate deterministic ID for dedup
    activity_id = generate_csv_activity_id(
        employee_name or get_val("user_id"),
        str(clock_in) if clock_in else "",
        str(clock_out) if clock_out else "",
    )

    return {
        "id": activity_id,
        "user_id": get_val("user_id"),
        "employee_name": employee_name,
        "clock_in": str(clock_in) if clock_in else None,
        "clock_out": str(clock_out) if clock_out else None,
        "total_hours": total_hours,
        "break_duration_minutes": break_minutes,
        "job_id": get_val("job_id"),
        "job_name": get_val("job_name"),
        "notes": get_val("notes"),
    }


def _parse_datetime(value, date_format=None):
    """Parse a datetime value from string or datetime object.

    Tries the specified format first, then common formats.
    """
    if not value:
        return None

    if isinstance(value, datetime):
        return value

    value = str(value).strip()
    if not value:
        return None

    formats = []
    if date_format:
        formats.append(date_format)

    formats.extend([
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%m/%d/%Y %H:%M",
        "%Y-%m-%d %H:%M",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
    ])

    for fmt in formats:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue

    frappe.log_error(
        title="ConnectTeam CSV Date Parse Error",
        message=f"Could not parse datetime: {value}",
    )
    return None


def _parse_hours(value):
    """Parse hours from various string formats (decimal, HH:MM, HH:MM:SS)."""
    if not value:
        return 0

    value = str(value).strip()
    if not value:
        return 0

    # Handle HH:MM or HH:MM:SS format
    if ":" in value:
        parts = value.split(":")
        try:
            hours = int(parts[0])
            minutes = int(parts[1]) if len(parts) > 1 else 0
            seconds = int(parts[2]) if len(parts) > 2 else 0
            return round(hours + minutes / 60 + seconds / 3600, 2)
        except ValueError:
            return 0

    return _parse_float(value)


def _parse_float(value):
    """Safely parse a float from a string."""
    if not value:
        return 0
    try:
        return round(float(str(value).strip().replace(",", ".")), 2)
    except (ValueError, TypeError):
        return 0
