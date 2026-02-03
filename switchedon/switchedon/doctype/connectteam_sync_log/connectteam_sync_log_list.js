frappe.listview_settings["ConnectTeam Sync Log"] = {
    get_indicator: function (doc) {
        var colors = {
            Running: "orange",
            Success: "green",
            Partial: "yellow",
            Failed: "red",
        };
        return [__(doc.status), colors[doc.status] || "grey", "status,=," + doc.status];
    },
};
