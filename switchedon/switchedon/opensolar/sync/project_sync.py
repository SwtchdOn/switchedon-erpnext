import frappe
from frappe import _
from frappe.utils import now_datetime


class ProjectSync:
    """Syncs OpenSolar projects into ERPNext Project documents."""

    STAGE_STATUS_MAP = {
        "proposal": "Open",
        "sold": "Open",
        "design": "Open",
        "installation": "Open",
        "completed": "Completed",
        "cancelled": "Cancelled",
        "lost": "Cancelled",
    }

    @staticmethod
    def sync_projects():
        from switchedon.switchedon.opensolar.api.client import OpenSolarClient

        settings = frappe.get_single("OpenSolar Settings")
        sync_log = _create_sync_log("Projects")

        try:
            client = OpenSolarClient()
            projects = client.get_projects()

            stats = {
                "fetched": len(projects),
                "created": 0,
                "updated": 0,
                "errors": 0,
                "error_messages": [],
            }

            for project in projects:
                try:
                    _upsert_project(project, settings, stats)
                except Exception as e:
                    stats["errors"] += 1
                    stats["error_messages"].append(
                        f"Project {project.get('id', '?')}: {str(e)}"
                    )

            frappe.db.commit()
            _finalize_sync_log(sync_log, stats)

        except Exception as e:
            sync_log.status = "Failed"
            sync_log.error_log = str(e)
            sync_log.completed_at = now_datetime()
            sync_log.save(ignore_permissions=True)
            frappe.db.commit()
            frappe.log_error(title="OpenSolar Project Sync Failed", message=str(e))


def _upsert_project(project_data, settings, stats):
    """Create or update an ERPNext Project from OpenSolar project data."""
    os_id = str(project_data.get("id", ""))
    if not os_id:
        stats["errors"] += 1
        stats["error_messages"].append("Project missing ID")
        return

    title = project_data.get("title", f"OpenSolar Project {os_id}")
    address = project_data.get("address", "")
    stage = (project_data.get("stage") or "").lower()
    status = ProjectSync.STAGE_STATUS_MAP.get(stage, "Open")

    existing = frappe.db.get_value("Project", {"opensolar_project_id": os_id}, "name")

    if existing:
        doc = frappe.get_doc("Project", existing)
        doc.project_name = title
        doc.notes = address
        doc.status = status
        doc.save(ignore_permissions=True)
        stats["updated"] += 1
    else:
        doc = frappe.new_doc("Project")
        doc.project_name = title
        doc.company = settings.default_company
        doc.opensolar_project_id = os_id
        doc.notes = address
        doc.status = status
        doc.insert(ignore_permissions=True)
        stats["created"] += 1


def _create_sync_log(sync_type):
    """Create a new OpenSolar Sync Log document with Running status."""
    sync_log = frappe.new_doc("OpenSolar Sync Log")
    sync_log.sync_type = sync_type
    sync_log.status = "Running"
    sync_log.started_at = now_datetime()
    sync_log.insert(ignore_permissions=True)
    frappe.db.commit()
    return sync_log


def _finalize_sync_log(sync_log, stats):
    """Update the Sync Log with final stats and status."""
    sync_log.total_fetched = stats["fetched"]
    sync_log.total_created = stats["created"]
    sync_log.total_updated = stats["updated"]
    sync_log.total_errors = stats["errors"]
    sync_log.completed_at = now_datetime()

    if stats["errors"] and (stats["created"] or stats["updated"]):
        sync_log.status = "Partial"
    elif stats["errors"] and not stats["created"] and not stats["updated"]:
        sync_log.status = "Failed"
    else:
        sync_log.status = "Success"

    if stats["error_messages"]:
        sync_log.error_log = "\n".join(stats["error_messages"][:100])

    sync_log.save(ignore_permissions=True)
    frappe.db.commit()
