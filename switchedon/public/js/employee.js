frappe.ui.form.on("Employee", {
    refresh: function (frm) {
        if (frm.doc.connectteam_user_id) {
            frm.add_custom_button(__("View CT Logs"), function () {
                frappe.set_route("List", "ConnectTeam Timesheet Log", {
                    employee: frm.doc.name,
                });
            }, __("ConnectTeam"));
        }
    },
});
