import json
import uuid

import frappe
from frappe import _
from frappe.utils import now_datetime, get_datetime, getdate

from switchedon.switchedon.sync.dedup import is_duplicate


class SyncEngine:
    """Orchestrates syncing data from ConnectTeam into ERPNext staging logs."""

    @staticmethod
    def sync_from_api(from_date=None, to_date=None):
        """Sync time activities from the ConnectTeam API.

        Args:
            from_date: Optional start date (defaults to settings.sync_start_date or 30 days ago)
            to_date: Optional end date (defaults to today)
        """
        from switchedon.switchedon.api.client import ConnectTeamClient

        settings = frappe.get_single("ConnectTeam Settings")
        sync_log = _create_sync_log("API", from_date, to_date)

        try:
            client = ConnectTeamClient()

            if not from_date:
                from_date = settings.sync_start_date or frappe.utils.add_days(
                    frappe.utils.today(), -30
                )
            if not to_date:
                to_date = frappe.utils.today()

            sync_log.date_range_from = getdate(from_date)
            sync_log.date_range_to = getdate(to_date)
            sync_log.save(ignore_permissions=True)

            activities = client.get_time_activities(from_date=from_date, to_date=to_date)

            batch_id = str(uuid.uuid4())[:8]
            stats = _process_activities(activities, batch_id, "API", settings)

            _finalize_sync_log(sync_log, stats)

        except Exception as e:
            sync_log.status = "Failed"
            sync_log.error_log = str(e)
            sync_log.completed_at = now_datetime()
            sync_log.save(ignore_permissions=True)
            frappe.db.commit()
            frappe.log_error(title="ConnectTeam Sync Failed", message=str(e))

    @staticmethod
    def sync_from_csv(file_url, date_format=None):
        """Sync time activities from a CSV/Excel file.

        Args:
            file_url: Frappe file URL to the uploaded CSV/Excel
            date_format: Date format string for parsing CSV dates
        """
        from switchedon.switchedon.parsers.csv_parser import parse_csv_file

        settings = frappe.get_single("ConnectTeam Settings")
        sync_log = _create_sync_log("CSV")

        try:
            file_path = frappe.get_site_path("public", file_url.lstrip("/"))
            if file_url.startswith("/private/"):
                file_path = frappe.get_site_path(file_url.lstrip("/"))

            activities = parse_csv_file(file_path, date_format=date_format)

            batch_id = str(uuid.uuid4())[:8]
            stats = _process_activities(activities, batch_id, "CSV", settings)

            _finalize_sync_log(sync_log, stats)

        except Exception as e:
            sync_log.status = "Failed"
            sync_log.error_log = str(e)
            sync_log.completed_at = now_datetime()
            sync_log.save(ignore_permissions=True)
            frappe.db.commit()
            frappe.log_error(title="ConnectTeam CSV Import Failed", message=str(e))


def _create_sync_log(sync_type, from_date=None, to_date=None):
    """Create a new Sync Log document with Running status."""
    sync_log = frappe.new_doc("ConnectTeam Sync Log")
    sync_log.sync_type = sync_type
    sync_log.status = "Running"
    sync_log.started_at = now_datetime()
    if from_date:
        sync_log.date_range_from = getdate(from_date)
    if to_date:
        sync_log.date_range_to = getdate(to_date)
    sync_log.insert(ignore_permissions=True)
    frappe.db.commit()
    return sync_log


def _process_activities(activities, batch_id, source_type, settings):
    """Process a list of activity records into CT Timesheet Logs.

    Args:
        activities: List of normalized activity dicts
        batch_id: Unique identifier for this sync batch
        source_type: 'API' or 'CSV'
        settings: ConnectTeam Settings document

    Returns:
        Dict with stats: fetched, created, duplicates, errors, error_messages
    """
    stats = {
        "fetched": len(activities),
        "created": 0,
        "duplicates": 0,
        "errors": 0,
        "error_messages": [],
    }

    for activity in activities:
        try:
            activity_id = str(activity.get("id", ""))
            if not activity_id:
                stats["errors"] += 1
                stats["error_messages"].append("Activity missing ID")
                continue

            if is_duplicate(activity_id):
                stats["duplicates"] += 1
                continue

            log = _create_timesheet_log(activity, activity_id, batch_id, source_type, settings)
            if log:
                stats["created"] += 1

        except Exception as e:
            stats["errors"] += 1
            stats["error_messages"].append(f"Activity {activity.get('id', '?')}: {str(e)}")

    frappe.db.commit()
    return stats


def _create_timesheet_log(activity, activity_id, batch_id, source_type, settings):
    """Create a single ConnectTeam Timesheet Log entry.

    Auto-maps employee and project based on configured mappings.
    """
    ct_user_id = str(activity.get("userId", activity.get("user_id", "")))
    clock_in = activity.get("clockIn", activity.get("clock_in"))
    clock_out = activity.get("clockOut", activity.get("clock_out"))
    total_hours = activity.get("totalHours", activity.get("total_hours", 0))
    break_minutes = activity.get("breakDuration", activity.get("break_duration_minutes", 0))
    job_id = str(activity.get("jobId", activity.get("job_id", ""))) if activity.get("jobId", activity.get("job_id")) else ""
    job_name = activity.get("jobName", activity.get("job_name", ""))
    employee_name = activity.get("userName", activity.get("employee_name", ""))

    # Calculate net hours
    if total_hours:
        total_hours = float(total_hours)
    else:
        total_hours = 0
        if clock_in and clock_out:
            try:
                ci = get_datetime(clock_in)
                co = get_datetime(clock_out)
                total_hours = round((co - ci).total_seconds() / 3600, 2)
            except Exception:
                pass

    break_minutes = float(break_minutes) if break_minutes else 0
    net_hours = max(total_hours - (break_minutes / 60), 0)

    # Auto-map employee
    employee = None
    if ct_user_id:
        employee = frappe.db.get_value(
            "Employee", {"connectteam_user_id": ct_user_id}, "name"
        )

    # Auto-map project from job mapping
    project = None
    task = None
    if job_id:
        mapping = _find_job_mapping(job_id, settings)
        if mapping:
            project = mapping.get("project")
            task = mapping.get("task")
        else:
            # Try direct match on Project custom field
            project = frappe.db.get_value(
                "Project", {"connectteam_job_id": job_id}, "name"
            )

    log = frappe.new_doc("ConnectTeam Timesheet Log")
    log.connectteam_activity_id = activity_id
    log.connectteam_user_id = ct_user_id
    log.employee_name_ct = employee_name
    log.employee = employee
    log.clock_in_time = clock_in
    log.clock_out_time = clock_out
    log.total_hours = total_hours
    log.break_duration_minutes = break_minutes
    log.net_hours = round(net_hours, 2)
    log.connectteam_job_id = job_id
    log.connectteam_job_name = job_name
    log.project = project
    log.task = task
    log.sync_status = "Pending"
    log.source_type = source_type
    log.sync_batch_id = batch_id
    log.raw_data = json.dumps(activity, default=str)

    log.insert(ignore_permissions=True)
    return log


def _find_job_mapping(job_id, settings):
    """Look up a job mapping from the Settings child table.

    Returns:
        Dict with project, task, customer, is_billable or None
    """
    for row in settings.job_mappings:
        if row.connectteam_job_id == job_id:
            return {
                "project": row.project,
                "task": row.task,
                "customer": row.customer,
                "is_billable": row.is_billable,
            }
    return None


def _finalize_sync_log(sync_log, stats):
    """Update the Sync Log with final stats and status."""
    sync_log.total_fetched = stats["fetched"]
    sync_log.total_created = stats["created"]
    sync_log.total_duplicates = stats["duplicates"]
    sync_log.total_errors = stats["errors"]
    sync_log.completed_at = now_datetime()

    if stats["errors"] and stats["created"]:
        sync_log.status = "Partial"
    elif stats["errors"] and not stats["created"]:
        sync_log.status = "Failed"
    else:
        sync_log.status = "Success"

    if stats["error_messages"]:
        sync_log.error_log = "\n".join(stats["error_messages"][:100])

    sync_log.save(ignore_permissions=True)
    frappe.db.commit()
