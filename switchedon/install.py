import frappe


def after_install():
    """Run after app installation."""
    from switchedon.custom_fields import setup_custom_fields

    setup_custom_fields()
    frappe.db.commit()
