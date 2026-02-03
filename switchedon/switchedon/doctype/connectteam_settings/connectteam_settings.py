import frappe
from frappe import _
from frappe.model.document import Document


class ConnectTeamSettings(Document):
    @frappe.whitelist()
    def test_connection(self):
        """Test the ConnectTeam API connection."""
        from switchedon.switchedon.api.client import ConnectTeamClient

        try:
            client = ConnectTeamClient()
            result = client.test_connection()
            self.connection_status = "Connected"
            self.save()
            return {"status": "success", "message": _("Connection successful")}
        except Exception as e:
            self.connection_status = "Failed"
            self.save()
            return {"status": "error", "message": str(e)}

    @frappe.whitelist()
    def sync_now(self, from_date=None, to_date=None):
        """Trigger a manual sync from the ConnectTeam API."""
        from switchedon.switchedon.sync.engine import SyncEngine

        frappe.enqueue(
            SyncEngine.sync_from_api,
            from_date=from_date,
            to_date=to_date,
            queue="default",
            timeout=600,
        )
        frappe.msgprint(_("Sync has been queued. Check Sync Log for progress."))

    @frappe.whitelist()
    def import_csv(self):
        """Import timesheet data from the attached CSV/Excel file."""
        if not self.csv_import_file:
            frappe.throw(_("Please attach a CSV or Excel file first."))

        from switchedon.switchedon.sync.engine import SyncEngine

        frappe.enqueue(
            SyncEngine.sync_from_csv,
            file_url=self.csv_import_file,
            date_format=self.csv_date_format,
            queue="default",
            timeout=600,
        )
        frappe.msgprint(_("CSV import has been queued. Check Sync Log for progress."))

    @frappe.whitelist()
    def map_to_timesheets(self):
        """Convert pending CT Logs to ERPNext Timesheets."""
        from switchedon.switchedon.mapper.timesheet_mapper import TimesheetMapper

        frappe.enqueue(
            TimesheetMapper.map_pending_logs,
            queue="default",
            timeout=600,
        )
        frappe.msgprint(_("Timesheet mapping has been queued."))

    @frappe.whitelist()
    def fetch_ct_jobs(self):
        """Fetch jobs from ConnectTeam API and populate the mapping table."""
        from switchedon.switchedon.api.client import ConnectTeamClient

        client = ConnectTeamClient()
        jobs = client.get_jobs()

        existing_ids = {row.connectteam_job_id for row in self.job_mappings}
        added = 0

        for job in jobs:
            job_id = str(job.get("id", ""))
            if job_id and job_id not in existing_ids:
                self.append("job_mappings", {
                    "connectteam_job_id": job_id,
                    "connectteam_job_name": job.get("name", ""),
                })
                added += 1

        if added:
            self.save()

        return {"added": added, "total": len(jobs)}

    @frappe.whitelist()
    def fetch_ct_users(self):
        """Fetch users from ConnectTeam API and attempt to match to Employees."""
        from switchedon.switchedon.api.client import ConnectTeamClient

        client = ConnectTeamClient()
        users = client.get_users()

        matched = 0
        unmatched = []

        for user in users:
            ct_user_id = str(user.get("id", ""))
            ct_name = user.get("name", "")
            ct_email = user.get("email", "")

            employee = None
            if ct_email:
                employee = frappe.db.get_value(
                    "Employee",
                    {"company_email": ct_email},
                    "name",
                )
                if not employee:
                    employee = frappe.db.get_value(
                        "Employee",
                        {"personal_email": ct_email},
                        "name",
                    )

            if employee:
                frappe.db.set_value("Employee", employee, "connectteam_user_id", ct_user_id)
                matched += 1
            else:
                unmatched.append({"id": ct_user_id, "name": ct_name, "email": ct_email})

        if matched:
            frappe.db.commit()

        return {"matched": matched, "unmatched": unmatched}
