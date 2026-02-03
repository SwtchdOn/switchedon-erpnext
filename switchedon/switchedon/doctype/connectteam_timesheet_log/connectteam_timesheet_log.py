import frappe
from frappe import _
from frappe.model.document import Document


class ConnectTeamTimesheetLog(Document):
    def validate(self):
        self.calculate_net_hours()

    def calculate_net_hours(self):
        """Calculate net hours from total hours minus break duration."""
        if self.total_hours:
            break_hours = (self.break_duration_minutes or 0) / 60
            self.net_hours = max(self.total_hours - break_hours, 0)

    @frappe.whitelist()
    def create_timesheet(self):
        """Create an ERPNext Timesheet from this single log entry."""
        from switchedon.switchedon.mapper.timesheet_mapper import TimesheetMapper

        if not self.employee:
            frappe.throw(_("Employee must be mapped before creating a Timesheet."))

        mapper = TimesheetMapper()
        timesheet = mapper.create_timesheet_for_logs([self])

        if timesheet:
            self.sync_status = "Mapped"
            self.erp_timesheet = timesheet.name
            self.save()
            return timesheet.name

        frappe.throw(_("Failed to create Timesheet."))

    @frappe.whitelist()
    def retry_mapping(self):
        """Reset error status and attempt re-mapping."""
        self.sync_status = "Pending"
        self.error_message = ""
        self.save()
