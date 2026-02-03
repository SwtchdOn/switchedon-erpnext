import frappe


def before_uninstall():
    """Clean up before app uninstallation."""
    from switchedon.custom_fields import remove_custom_fields

    remove_custom_fields()
