frappe.ui.form.on("ConnectTeam Settings", {
    refresh: function (frm) {
        // Test Connection button
        frm.add_custom_button(__("Test Connection"), function () {
            frappe.call({
                method: "test_connection",
                doc: frm.doc,
                freeze: true,
                freeze_message: __("Testing connection..."),
                callback: function (r) {
                    if (r.message && r.message.status === "success") {
                        frappe.show_alert({ message: __("Connection successful!"), indicator: "green" });
                    } else {
                        frappe.show_alert({
                            message: __("Connection failed: ") + (r.message ? r.message.message : "Unknown error"),
                            indicator: "red",
                        });
                    }
                    frm.reload_doc();
                },
            });
        }, __("Actions"));

        // Sync Now button
        frm.add_custom_button(__("Sync Now"), function () {
            var d = new frappe.ui.Dialog({
                title: __("Sync from ConnectTeam API"),
                fields: [
                    {
                        fieldname: "from_date",
                        fieldtype: "Date",
                        label: __("From Date"),
                        default: frappe.datetime.add_days(frappe.datetime.nowdate(), -7),
                    },
                    {
                        fieldname: "to_date",
                        fieldtype: "Date",
                        label: __("To Date"),
                        default: frappe.datetime.nowdate(),
                    },
                ],
                primary_action_label: __("Start Sync"),
                primary_action: function (values) {
                    frappe.call({
                        method: "sync_now",
                        doc: frm.doc,
                        args: {
                            from_date: values.from_date,
                            to_date: values.to_date,
                        },
                        freeze: true,
                        freeze_message: __("Queuing sync..."),
                        callback: function () {
                            d.hide();
                        },
                    });
                },
            });
            d.show();
        }, __("Actions"));

        // Import CSV/Excel button
        if (frm.doc.csv_import_file) {
            frm.add_custom_button(__("Import CSV/Excel"), function () {
                frappe.confirm(
                    __("Import data from the attached file?"),
                    function () {
                        frappe.call({
                            method: "import_csv",
                            doc: frm.doc,
                            freeze: true,
                            freeze_message: __("Queuing CSV import..."),
                        });
                    }
                );
            }, __("Actions"));
        }

        // Map to Timesheets button
        frm.add_custom_button(__("Map to Timesheets"), function () {
            frappe.confirm(
                __("Convert all pending CT Logs (with mapped employees) to ERPNext Timesheets?"),
                function () {
                    frappe.call({
                        method: "map_to_timesheets",
                        doc: frm.doc,
                        freeze: true,
                        freeze_message: __("Queuing timesheet mapping..."),
                    });
                }
            );
        }, __("Actions"));

        // Create Invoices button
        frm.add_custom_button(__("Create Invoices"), function () {
            frappe.call({
                method: "switchedon.switchedon.mapper.invoice_helper.get_unbilled_timesheet_summary",
                freeze: true,
                freeze_message: __("Loading unbilled summary..."),
                callback: function (r) {
                    if (!r.message || r.message.length === 0) {
                        frappe.msgprint(__("No unbilled timesheets found."));
                        return;
                    }

                    var summary = r.message;
                    var msg = "<table class='table table-bordered'>";
                    msg += "<thead><tr><th>Customer</th><th>Project</th><th>Hours</th><th>Amount</th><th>Timesheets</th></tr></thead><tbody>";

                    var esc = frappe.utils.escape_html;
                    summary.forEach(function (row) {
                        msg += "<tr>";
                        msg += "<td>" + esc(row.customer) + "</td>";
                        msg += "<td>" + esc(row.project || "-") + "</td>";
                        msg += "<td>" + row.total_hours.toFixed(2) + "</td>";
                        msg += "<td>" + row.total_amount.toFixed(2) + "</td>";
                        msg += "<td>" + row.timesheet_count + "</td>";
                        msg += "</tr>";
                    });
                    msg += "</tbody></table>";

                    frappe.confirm(
                        msg + "<br>" + __("Create draft Sales Invoices for the above?"),
                        function () {
                            var all_timesheets = [];
                            summary.forEach(function (row) {
                                all_timesheets = all_timesheets.concat(row.timesheets);
                            });

                            frappe.call({
                                method: "switchedon.switchedon.mapper.invoice_helper.create_invoices_from_timesheets",
                                args: {
                                    timesheets: all_timesheets.join(","),
                                },
                                freeze: true,
                                freeze_message: __("Creating invoices..."),
                                callback: function (r) {
                                    if (r.message && r.message.length) {
                                        frappe.show_alert({
                                            message: __("Created {0} invoice(s)", [r.message.length]),
                                            indicator: "green",
                                        });
                                    }
                                },
                            });
                        }
                    );
                },
            });
        }, __("Actions"));

        // Fetch CT Jobs button
        frm.add_custom_button(__("Fetch CT Jobs"), function () {
            frappe.call({
                method: "fetch_ct_jobs",
                doc: frm.doc,
                freeze: true,
                freeze_message: __("Fetching jobs from ConnectTeam..."),
                callback: function (r) {
                    if (r.message) {
                        frappe.show_alert({
                            message: __("Added {0} new job(s) out of {1} total", [r.message.added, r.message.total]),
                            indicator: "green",
                        });
                        frm.reload_doc();
                    }
                },
            });
        }, __("Fetch"));

        // Fetch CT Users button
        frm.add_custom_button(__("Fetch CT Users"), function () {
            frappe.call({
                method: "fetch_ct_users",
                doc: frm.doc,
                freeze: true,
                freeze_message: __("Fetching users from ConnectTeam..."),
                callback: function (r) {
                    if (r.message) {
                        var msg = __("Matched {0} user(s) to employees.", [r.message.matched]);
                        if (r.message.unmatched && r.message.unmatched.length) {
                            msg += "<br><br><b>" + __("Unmatched users:") + "</b><ul>";
                            r.message.unmatched.forEach(function (u) {
                                msg += "<li>" + u.name + " (" + (u.email || "no email") + ") - ID: " + u.id + "</li>";
                            });
                            msg += "</ul>";
                        }
                        frappe.msgprint(msg);
                    }
                },
            });
        }, __("Fetch"));
    },
});
