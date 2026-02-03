import frappe


def sync_hourly():
    """Scheduled task: Sync from ConnectTeam API if auto-sync is enabled with Hourly frequency."""
    _run_scheduled_sync(["Hourly"])


def sync_six_hourly():
    """Scheduled task: Sync from ConnectTeam API every 6 hours."""
    _run_scheduled_sync(["Every 6 Hours"])


def sync_daily():
    """Scheduled task: Daily sync from ConnectTeam API if auto-sync is enabled."""
    _run_scheduled_sync(["Daily"])


def _run_scheduled_sync(frequencies):
    """Check settings and run sync if conditions are met.

    Args:
        frequencies: List of sync_frequency values that trigger this run
    """
    try:
        settings = frappe.get_single("ConnectTeam Settings")
    except Exception:
        return

    if not settings.enable_auto_sync:
        return

    if settings.sync_frequency not in frequencies:
        return

    if not settings.get_password("api_key"):
        return

    from switchedon.switchedon.sync.engine import SyncEngine

    SyncEngine.sync_from_api()
