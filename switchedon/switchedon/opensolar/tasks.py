import frappe


def sync_opensolar_hourly():
    """Scheduled task: Sync from OpenSolar API if auto-sync is enabled with Hourly frequency."""
    _run_scheduled_sync(["Hourly"])


def sync_opensolar_six_hourly():
    """Scheduled task: Sync from OpenSolar API every 6 hours."""
    _run_scheduled_sync(["Every 6 Hours"])


def sync_opensolar_daily():
    """Scheduled task: Daily sync from OpenSolar API if auto-sync is enabled."""
    _run_scheduled_sync(["Daily"])


def _run_scheduled_sync(frequencies):
    """Check settings and run sync if conditions are met."""
    try:
        settings = frappe.get_single("OpenSolar Settings")
    except Exception:
        return

    if not settings.enable_auto_sync:
        return

    if settings.sync_frequency not in frequencies:
        return

    if not settings.get_password("password"):
        return

    from switchedon.switchedon.opensolar.sync.project_sync import ProjectSync
    from switchedon.switchedon.opensolar.sync.contact_sync import ContactSync

    ProjectSync.sync_projects()
    ContactSync.sync_contacts()
