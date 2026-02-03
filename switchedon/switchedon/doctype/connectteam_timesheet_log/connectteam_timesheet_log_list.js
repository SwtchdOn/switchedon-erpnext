frappe.listview_settings["ConnectTeam Timesheet Log"] = {
    get_indicator: function (doc) {
        var colors = {
            Pending: "orange",
            Mapped: "green",
            Error: "red",
            Skipped: "grey",
        };
        return [__(doc.sync_status), colors[doc.sync_status] || "grey", "sync_status,=," + doc.sync_status];
    },
};
