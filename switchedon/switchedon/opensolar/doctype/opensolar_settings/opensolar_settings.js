frappe.ui.form.on("OpenSolar Settings", {
    refresh(frm) {
        frm.add_custom_button(__("Test Connection"), function () {
            frappe.call({
                method: "test_connection",
                doc: frm.doc,
                freeze: true,
                freeze_message: __("Testing connection..."),
                callback(r) {
                    if (r.message && r.message.success) {
                        frappe.msgprint(r.message.message);
                    }
                    frm.reload_doc();
                },
            });
        });

        frm.add_custom_button(
            __("Sync Projects Now"),
            function () {
                frappe.call({
                    method: "sync_projects_now",
                    doc: frm.doc,
                    freeze: true,
                    freeze_message: __("Queuing project sync..."),
                    callback() {
                        frm.reload_doc();
                    },
                });
            },
            __("Sync")
        );

        frm.add_custom_button(
            __("Sync Contacts Now"),
            function () {
                frappe.call({
                    method: "sync_contacts_now",
                    doc: frm.doc,
                    freeze: true,
                    freeze_message: __("Queuing contact sync..."),
                    callback() {
                        frm.reload_doc();
                    },
                });
            },
            __("Sync")
        );
    },
});
