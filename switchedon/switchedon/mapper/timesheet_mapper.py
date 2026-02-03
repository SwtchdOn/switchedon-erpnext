from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import getdate, get_datetime, flt


class TimesheetMapper:
    """Converts ConnectTeam Timesheet Logs into ERPNext Timesheets.

    Groups logs by (employee, date) and creates one Timesheet per group,
    with each shift as a separate time_log row.
    """

    @staticmethod
    def map_pending_logs():
        """Process all pending CT Logs that have an employee mapped."""
        logs = frappe.get_all(
            "ConnectTeam Timesheet Log",
            filters={"sync_status": "Pending", "employee": ["is", "set"]},
            fields=["name"],
            order_by="clock_in_time asc",
        )

        if not logs:
            frappe.msgprint(_("No pending logs with mapped employees found."))
            return

        log_docs = [frappe.get_doc("ConnectTeam Timesheet Log", l.name) for l in logs]
        mapper = TimesheetMapper()
        result = mapper.create_timesheets_from_logs(log_docs)
        frappe.db.commit()
        return result

    def create_timesheets_from_logs(self, logs):
        """Create ERPNext Timesheets from a list of CT Log documents.

        Groups by (employee, date) and creates one Timesheet per group.

        Args:
            logs: List of ConnectTeam Timesheet Log documents

        Returns:
            Dict with created count, error count, and timesheet names
        """
        settings = frappe.get_single("ConnectTeam Settings")
        grouped = self._group_logs(logs)

        result = {"created": 0, "errors": 0, "timesheets": []}

        for (employee, date), group_logs in grouped.items():
            try:
                timesheet = self._create_timesheet(employee, date, group_logs, settings)
                if timesheet:
                    result["created"] += 1
                    result["timesheets"].append(timesheet.name)
            except Exception as e:
                result["errors"] += 1
                for log in group_logs:
                    log.sync_status = "Error"
                    log.error_message = str(e)
                    log.save(ignore_permissions=True)

        return result

    def create_timesheet_for_logs(self, logs):
        """Create a single Timesheet from a list of logs (same employee/date).

        Used for individual mapping from the CT Log form view.
        """
        if not logs:
            return None

        settings = frappe.get_single("ConnectTeam Settings")
        employee = logs[0].employee
        date = getdate(logs[0].clock_in_time) if logs[0].clock_in_time else frappe.utils.today()

        return self._create_timesheet(employee, date, logs, settings)

    def _group_logs(self, logs):
        """Group logs by (employee, date).

        Args:
            logs: List of CT Log documents

        Returns:
            Dict of (employee, date_str) -> list of log docs
        """
        grouped = defaultdict(list)
        for log in logs:
            if not log.employee:
                continue
            date = getdate(log.clock_in_time) if log.clock_in_time else frappe.utils.today()
            grouped[(log.employee, str(date))].append(log)
        return grouped

    def _create_timesheet(self, employee, date, logs, settings):
        """Create a single ERPNext Timesheet for an employee on a given date.

        Args:
            employee: Employee ID
            date: Date string
            logs: List of CT Log documents for this employee/date
            settings: ConnectTeam Settings document

        Returns:
            Created Timesheet document
        """
        billing_rate, billing_currency = self._resolve_billing_rate(employee, date, settings)
        company = settings.default_company

        timesheet = frappe.new_doc("Timesheet")
        timesheet.employee = employee
        timesheet.company = company

        for log in logs:
            customer = self._resolve_customer(log, settings)
            is_billable = self._is_billable(log, settings)

            time_log = {
                "activity_type": settings.default_activity_type,
                "from_time": log.clock_in_time,
                "to_time": log.clock_out_time,
                "hours": flt(log.net_hours) or flt(log.total_hours),
                "project": log.project,
                "task": log.task,
                "is_billable": is_billable,
                "billing_rate": billing_rate if is_billable else 0,
            }

            # Set billing amount
            if is_billable and billing_rate:
                time_log["billing_amount"] = flt(time_log["hours"]) * flt(billing_rate)

            timesheet.append("time_logs", time_log)

        # Set customer on the Timesheet if consistent across all logs
        customers = list({self._resolve_customer(l, settings) for l in logs if self._resolve_customer(l, settings)})
        if len(customers) == 1:
            timesheet.customer = customers[0]

        if billing_currency:
            timesheet.currency = billing_currency

        timesheet.insert(ignore_permissions=True)

        if settings.auto_submit_timesheets:
            try:
                timesheet.submit()
            except Exception as e:
                frappe.log_error(
                    title="ConnectTeam Timesheet Submit Error",
                    message=f"Timesheet {timesheet.name}: {str(e)}",
                )

        # Update CT Logs
        for log in logs:
            log.sync_status = "Mapped"
            log.erp_timesheet = timesheet.name
            log.save(ignore_permissions=True)

        return timesheet

    def _resolve_billing_rate(self, employee, date, settings):
        """Resolve the billing rate for an employee.

        Resolution order:
        1. Employee.connectteam_billing_rate custom field
        2. Employee Billing Rate child table in Settings (date-range aware)
        3. 0.0 with warning

        Returns:
            Tuple of (rate, currency)
        """
        # 1. Check Employee custom field
        emp = frappe.get_doc("Employee", employee)
        if flt(emp.get("connectteam_billing_rate")):
            return (
                flt(emp.connectteam_billing_rate),
                emp.get("connectteam_billing_currency") or settings.default_currency,
            )

        # 2. Check billing rate table in Settings
        date_obj = getdate(date)
        for row in settings.employee_billing_rates:
            if row.employee != employee:
                continue
            if row.effective_from and getdate(row.effective_from) > date_obj:
                continue
            if row.effective_to and getdate(row.effective_to) < date_obj:
                continue
            return flt(row.billing_rate), row.currency or settings.default_currency

        # 3. Fallback
        return 0.0, settings.default_currency

    def _resolve_customer(self, log, settings):
        """Resolve the customer for a CT Log entry.

        Resolution order:
        1. Job mapping customer field
        2. Project.customer (standard ERPNext field)
        3. ConnectTeam Settings.default_customer
        """
        # 1. Job mapping
        if log.connectteam_job_id:
            for row in settings.job_mappings:
                if row.connectteam_job_id == log.connectteam_job_id and row.customer:
                    return row.customer

        # 2. Project customer
        if log.project:
            project_customer = frappe.db.get_value("Project", log.project, "customer")
            if project_customer:
                return project_customer

        # 3. Default
        return settings.default_customer

    def _is_billable(self, log, settings):
        """Determine if a log entry is billable based on job mapping."""
        if log.connectteam_job_id:
            for row in settings.job_mappings:
                if row.connectteam_job_id == log.connectteam_job_id:
                    return bool(row.is_billable)
        # Default to billable
        return True
