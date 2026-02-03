frappe.ui.form.on("ConnectTeam Timesheet Log", {
    refresh: function (frm) {
        // Create Timesheet button for individual mapping
        if (frm.doc.sync_status === "Pending" && frm.doc.employee) {
            frm.add_custom_button(__("Create Timesheet"), function () {
                frappe.call({
                    method: "create_timesheet",
                    doc: frm.doc,
                    freeze: true,
                    freeze_message: __("Creating Timesheet..."),
                    callback: function (r) {
                        if (r.message) {
                            frappe.show_alert({
                                message: __("Timesheet {0} created", [r.message]),
                                indicator: "green",
                            });
                            frm.reload_doc();
                        }
                    },
                });
            }).addClass("btn-primary");
        }

        // Retry button for error status
        if (frm.doc.sync_status === "Error") {
            frm.add_custom_button(__("Retry Mapping"), function () {
                frappe.call({
                    method: "retry_mapping",
                    doc: frm.doc,
                    freeze: true,
                    callback: function () {
                        frm.reload_doc();
                    },
                });
            });
        }

        // Link to Timesheet
        if (frm.doc.erp_timesheet) {
            frm.add_custom_button(__("View Timesheet"), function () {
                frappe.set_route("Form", "Timesheet", frm.doc.erp_timesheet);
            });
        }
    },
});
