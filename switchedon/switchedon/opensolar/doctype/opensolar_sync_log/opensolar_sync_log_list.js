frappe.listview_settings["OpenSolar Sync Log"] = {
    get_indicator(doc) {
        const colors = {
            Running: "orange",
            Success: "green",
            Partial: "yellow",
            Failed: "red",
        };
        return [__(doc.status), colors[doc.status] || "grey", "status,=," + doc.status];
    },
};
