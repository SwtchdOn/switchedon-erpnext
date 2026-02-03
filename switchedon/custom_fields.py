import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


CUSTOM_FIELDS = {
    "Employee": [
        {
            "fieldname": "connectteam_section",
            "fieldtype": "Section Break",
            "label": "ConnectTeam",
            "insert_after": "attendance_device_id",
            "collapsible": 1,
        },
        {
            "fieldname": "connectteam_user_id",
            "fieldtype": "Data",
            "label": "ConnectTeam User ID",
            "insert_after": "connectteam_section",
            "unique": 1,
            "no_copy": 1,
        },
        {
            "fieldname": "connectteam_billing_rate",
            "fieldtype": "Currency",
            "label": "ConnectTeam Billing Rate",
            "insert_after": "connectteam_user_id",
            "description": "Per-hour billing rate for this employee",
        },
        {
            "fieldname": "connectteam_billing_currency",
            "fieldtype": "Link",
            "label": "Billing Currency",
            "options": "Currency",
            "insert_after": "connectteam_billing_rate",
        },
    ],
    "Project": [
        {
            "fieldname": "connectteam_job_id",
            "fieldtype": "Data",
            "label": "ConnectTeam Job ID",
            "insert_after": "project_name",
            "description": "Maps to a ConnectTeam Job",
        },
        {
            "fieldname": "opensolar_project_id",
            "fieldtype": "Data",
            "label": "OpenSolar Project ID",
            "insert_after": "connectteam_job_id",
            "unique": 1,
            "no_copy": 1,
        },
    ],
    "Customer": [
        {
            "fieldname": "opensolar_section",
            "fieldtype": "Section Break",
            "label": "OpenSolar",
            "insert_after": "default_commission_rate",
            "collapsible": 1,
        },
        {
            "fieldname": "opensolar_contact_id",
            "fieldtype": "Data",
            "label": "OpenSolar Contact ID",
            "insert_after": "opensolar_section",
            "unique": 1,
            "no_copy": 1,
        },
    ],
    "Lead": [
        {
            "fieldname": "opensolar_contact_id",
            "fieldtype": "Data",
            "label": "OpenSolar Contact ID",
            "insert_after": "lead_name",
            "unique": 1,
            "no_copy": 1,
        },
    ],
}


def setup_custom_fields():
    """Create custom fields on Employee and Project doctypes."""
    create_custom_fields(CUSTOM_FIELDS, update=True)


def remove_custom_fields():
    """Remove custom fields added by this app."""
    for doctype, fields in CUSTOM_FIELDS.items():
        for field in fields:
            fieldname = field.get("fieldname")
            if frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": fieldname}):
                frappe.delete_doc("Custom Field", f"{doctype}-{fieldname}")
    frappe.db.commit()
