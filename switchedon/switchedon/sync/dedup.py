import hashlib

import frappe


def is_duplicate(activity_id):
    """Check if a ConnectTeam activity ID already exists in the staging table.

    Args:
        activity_id: The ConnectTeam activity ID to check

    Returns:
        True if the record already exists, False otherwise
    """
    return frappe.db.exists(
        "ConnectTeam Timesheet Log",
        {"connectteam_activity_id": activity_id},
    )


def generate_csv_activity_id(employee_identifier, clock_in, clock_out):
    """Generate a deterministic activity ID for CSV-imported records.

    Uses a hash of employee identifier + clock in + clock out times to create
    a unique, reproducible ID for deduplication of CSV imports.

    Args:
        employee_identifier: Employee name or ID from the CSV
        clock_in: Clock in datetime string
        clock_out: Clock out datetime string

    Returns:
        A deterministic hash string prefixed with 'csv-'
    """
    raw = f"{employee_identifier}|{clock_in}|{clock_out}"
    return "csv-" + hashlib.sha256(raw.encode()).hexdigest()[:16]
