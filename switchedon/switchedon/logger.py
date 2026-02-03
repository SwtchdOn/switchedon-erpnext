import frappe


def log_info(title, message):
    """Log an info-level message."""
    frappe.logger("switchedon").info(f"{title}: {message}")


def log_error(title, message):
    """Log an error and create an Error Log entry."""
    frappe.log_error(title=f"ConnectTeam: {title}", message=message)


def log_warning(title, message):
    """Log a warning-level message."""
    frappe.logger("switchedon").warning(f"{title}: {message}")
