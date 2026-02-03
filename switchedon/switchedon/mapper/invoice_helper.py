from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt, getdate


@frappe.whitelist()
def get_unbilled_timesheet_summary(customer=None, project=None, from_date=None, to_date=None):
    """Get a summary of unbilled timesheet hours grouped by customer.

    Args:
        customer: Optional customer filter
        project: Optional project filter
        from_date: Optional start date filter
        to_date: Optional end date filter

    Returns:
        List of dicts with customer, project, total_hours, total_amount, timesheet_count
    """
    frappe.only_for(["System Manager", "Accounts Manager", "HR Manager"])
    filters = {
        "docstatus": 1,
        "per_billed": ["<", 100],
    }

    time_log_filters = {
        "is_billable": 1,
    }

    if customer:
        filters["customer"] = customer
    if project:
        time_log_filters["project"] = project

    timesheets = frappe.get_all(
        "Timesheet",
        filters=filters,
        fields=["name", "employee", "employee_name", "customer", "total_billable_hours",
                "total_billed_hours", "total_billable_amount", "total_billed_amount"],
    )

    if not timesheets:
        return []

    summary = defaultdict(lambda: {
        "customer": "",
        "project": "",
        "total_hours": 0,
        "total_amount": 0,
        "timesheet_count": 0,
        "timesheets": [],
    })

    for ts in timesheets:
        time_logs = frappe.get_all(
            "Timesheet Detail",
            filters={
                "parent": ts.name,
                "is_billable": 1,
                **({} if not project else {"project": project}),
            },
            fields=["hours", "billing_rate", "billing_amount", "project", "from_time"],
        )

        for tl in time_logs:
            if from_date and getdate(tl.from_time) < getdate(from_date):
                continue
            if to_date and getdate(tl.from_time) > getdate(to_date):
                continue

            key = (ts.customer or "No Customer", tl.project or "No Project")
            entry = summary[key]
            entry["customer"] = ts.customer or "No Customer"
            entry["project"] = tl.project or ""
            entry["total_hours"] += flt(tl.hours)
            entry["total_amount"] += flt(tl.billing_amount)

            if ts.name not in entry["timesheets"]:
                entry["timesheets"].append(ts.name)
                entry["timesheet_count"] += 1

    return list(summary.values())


@frappe.whitelist()
def create_invoices_from_timesheets(timesheets=None, customer=None, project=None,
                                     from_date=None, to_date=None):
    """Create draft Sales Invoices from submitted Timesheets.

    Groups timesheets by customer and creates one Sales Invoice per customer.

    Args:
        timesheets: Optional comma-separated list of Timesheet names
        customer: Optional customer to filter by
        project: Optional project to filter by
        from_date: Optional start date
        to_date: Optional end date

    Returns:
        List of created Sales Invoice names
    """
    frappe.only_for(["System Manager", "Accounts Manager"])

    if isinstance(timesheets, str):
        timesheets = [t.strip() for t in timesheets.split(",") if t.strip()]

    if not timesheets:
        filters = {"docstatus": 1, "per_billed": ["<", 100]}
        if customer:
            filters["customer"] = customer

        ts_list = frappe.get_all("Timesheet", filters=filters, fields=["name", "customer"])
        timesheets = [t.name for t in ts_list]

    if not timesheets:
        frappe.throw(_("No unbilled Timesheets found."))

    # Group by customer
    grouped = defaultdict(list)
    for ts_name in timesheets:
        ts = frappe.get_doc("Timesheet", ts_name)
        if ts.docstatus != 1:
            continue
        if flt(ts.per_billed) >= 100:
            continue
        ts_customer = ts.customer or frappe.get_single("ConnectTeam Settings").default_customer
        if not ts_customer:
            frappe.log_error(
                title="ConnectTeam Invoice Error",
                message=f"Timesheet {ts_name} has no customer. Skipping.",
            )
            continue
        grouped[ts_customer].append(ts)

    created_invoices = []
    settings = frappe.get_single("ConnectTeam Settings")

    for inv_customer, customer_timesheets in grouped.items():
        try:
            invoice = _create_sales_invoice(inv_customer, customer_timesheets, settings, project)
            created_invoices.append(invoice.name)
        except Exception as e:
            frappe.log_error(
                title="ConnectTeam Invoice Creation Error",
                message=f"Customer: {inv_customer}, Error: {str(e)}",
            )

    frappe.db.commit()
    return created_invoices


def _create_sales_invoice(customer, timesheets, settings, project_filter=None):
    """Create a single draft Sales Invoice for a customer from their timesheets.

    Args:
        customer: Customer name
        timesheets: List of Timesheet documents
        settings: ConnectTeam Settings document
        project_filter: Optional project to limit items

    Returns:
        Created Sales Invoice document
    """
    invoice = frappe.new_doc("Sales Invoice")
    invoice.customer = customer
    invoice.company = settings.default_company
    if settings.default_currency:
        invoice.currency = settings.default_currency

    for ts in timesheets:
        for tl in ts.time_logs:
            if not tl.is_billable:
                continue
            if project_filter and tl.project != project_filter:
                continue
            if flt(tl.billing_amount) <= 0:
                continue

            invoice.append("timesheets", {
                "time_sheet": ts.name,
                "billing_hours": flt(tl.hours),
                "billing_amount": flt(tl.billing_amount),
                "timesheet_detail": tl.name,
                "project_name": tl.project,
                "activity_type": tl.activity_type,
            })

    if not invoice.timesheets:
        frappe.throw(_("No billable time log entries found for customer {0}.").format(customer))

    # Add a single item for the invoice
    total_amount = sum(flt(row.billing_amount) for row in invoice.timesheets)

    service_item = settings.default_service_item
    if not service_item:
        frappe.throw(_(
            "Default Service Item is not configured in ConnectTeam Settings. "
            "Please set an Item to use on Sales Invoices."
        ))

    invoice.append("items", {
        "item_code": service_item,
        "description": f"Professional services - {len(timesheets)} timesheet(s)",
        "qty": 1,
        "rate": total_amount,
        "amount": total_amount,
    })

    invoice.insert(ignore_permissions=True)
    return invoice
