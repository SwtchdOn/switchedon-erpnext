import frappe
from frappe import _
from frappe.utils import now_datetime


class ContactSync:
    """Syncs OpenSolar contacts into ERPNext Customer or Lead documents."""

    @staticmethod
    def sync_contacts():
        from switchedon.switchedon.opensolar.api.client import OpenSolarClient

        settings = frappe.get_single("OpenSolar Settings")
        sync_log = _create_sync_log("Contacts")

        try:
            client = OpenSolarClient()
            contacts = client.get_contacts()

            stats = {
                "fetched": len(contacts),
                "created": 0,
                "updated": 0,
                "errors": 0,
                "error_messages": [],
            }

            create_as = settings.contact_create_as or "Customer"

            for contact in contacts:
                try:
                    _upsert_contact(contact, create_as, stats)
                except Exception as e:
                    stats["errors"] += 1
                    stats["error_messages"].append(
                        f"Contact {contact.get('id', '?')}: {str(e)}"
                    )

            frappe.db.commit()
            _finalize_sync_log(sync_log, stats)

        except Exception as e:
            sync_log.status = "Failed"
            sync_log.error_log = str(e)
            sync_log.completed_at = now_datetime()
            sync_log.save(ignore_permissions=True)
            frappe.db.commit()
            frappe.log_error(title="OpenSolar Contact Sync Failed", message=str(e))


def _upsert_contact(contact_data, create_as, stats):
    """Create or update a Customer/Lead from OpenSolar contact data."""
    os_id = str(contact_data.get("id", ""))
    if not os_id:
        stats["errors"] += 1
        stats["error_messages"].append("Contact missing ID")
        return

    first_name = contact_data.get("first_name", "")
    family_name = contact_data.get("family_name", "")
    full_name = f"{first_name} {family_name}".strip() or f"OpenSolar Contact {os_id}"
    email = contact_data.get("email", "")
    phone = contact_data.get("phone", "")

    if create_as == "Customer":
        _upsert_customer(os_id, full_name, email, phone, stats)
    else:
        _upsert_lead(os_id, full_name, first_name, family_name, email, phone, stats)


def _upsert_customer(os_id, full_name, email, phone, stats):
    """Create or update an ERPNext Customer."""
    existing = frappe.db.get_value("Customer", {"opensolar_contact_id": os_id}, "name")

    if existing:
        doc = frappe.get_doc("Customer", existing)
        doc.customer_name = full_name
        if email:
            doc.email_id = email
        if phone:
            doc.mobile_no = phone
        doc.save(ignore_permissions=True)
        stats["updated"] += 1
    else:
        doc = frappe.new_doc("Customer")
        doc.customer_name = full_name
        doc.customer_type = "Individual"
        doc.opensolar_contact_id = os_id
        if email:
            doc.email_id = email
        if phone:
            doc.mobile_no = phone
        doc.insert(ignore_permissions=True)
        stats["created"] += 1


def _upsert_lead(os_id, full_name, first_name, family_name, email, phone, stats):
    """Create or update an ERPNext Lead."""
    existing = frappe.db.get_value("Lead", {"opensolar_contact_id": os_id}, "name")

    if existing:
        doc = frappe.get_doc("Lead", existing)
        doc.lead_name = full_name
        doc.first_name = first_name
        doc.last_name = family_name
        if email:
            doc.email_id = email
        if phone:
            doc.mobile_no = phone
        doc.save(ignore_permissions=True)
        stats["updated"] += 1
    else:
        doc = frappe.new_doc("Lead")
        doc.lead_name = full_name
        doc.first_name = first_name
        doc.last_name = family_name
        doc.opensolar_contact_id = os_id
        if email:
            doc.email_id = email
        if phone:
            doc.mobile_no = phone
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
