import frappe
from frappe import _
from frappe.model.document import Document


class OpenSolarSettings(Document):
    def validate(self):
        if self.enable_auto_sync and not self.sync_frequency:
            frappe.throw(_("Please select a Sync Frequency when auto sync is enabled."))

    @frappe.whitelist()
    def test_connection(self):
        from switchedon.switchedon.opensolar.api.client import OpenSolarClient

        try:
            client = OpenSolarClient()
            result = client.test_connection()
            self.connection_status = "Connected"
            self.save(ignore_permissions=True)
            frappe.db.commit()
            return {"success": True, "message": _("Successfully connected to OpenSolar API.")}
        except Exception as e:
            self.connection_status = f"Failed: {str(e)[:100]}"
            self.save(ignore_permissions=True)
            frappe.db.commit()
            frappe.throw(_("Connection failed: {0}").format(str(e)))

    @frappe.whitelist()
    def sync_projects_now(self):
        from switchedon.switchedon.opensolar.sync.project_sync import ProjectSync

        frappe.enqueue(
            ProjectSync.sync_projects,
            queue="long",
            timeout=600,
        )
        frappe.msgprint(_("Project sync has been queued."))

    @frappe.whitelist()
    def sync_contacts_now(self):
        from switchedon.switchedon.opensolar.sync.contact_sync import ContactSync

        frappe.enqueue(
            ContactSync.sync_contacts,
            queue="long",
            timeout=600,
        )
        frappe.msgprint(_("Contact sync has been queued."))
