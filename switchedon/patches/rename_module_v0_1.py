"""Rename module from 'ConnectTeam ERP' to 'SwitchedOn'.

Migrates existing Frappe site data after the app package was renamed from
``connectteam_erp`` to ``switchedon``.
"""

import frappe


def execute():
    # Update module name in Module Def
    if frappe.db.exists("Module Def", "ConnectTeam ERP"):
        frappe.rename_doc("Module Def", "ConnectTeam ERP", "SwitchedOn", force=True)

    # Update module field on all doctypes that belonged to the old module
    frappe.db.sql(
        """UPDATE `tabDocType` SET module = 'SwitchedOn' WHERE module = 'ConnectTeam ERP'"""
    )

    frappe.db.commit()
