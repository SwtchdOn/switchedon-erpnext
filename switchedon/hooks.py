app_name = "switchedon"
app_title = "SwitchedOn"
app_publisher = "William Luke"
app_description = "SwitchedOn company addon – ConnectTeam and OpenSolar integrations for ERPNext"
app_email = "william@switchedon.world"
app_license = "MIT"

required_apps = ["erpnext"]

after_install = "switchedon.install.after_install"
before_uninstall = "switchedon.uninstall.before_uninstall"

scheduler_events = {
    "hourly": [
        "switchedon.switchedon.tasks.sync_hourly",
        "switchedon.switchedon.opensolar.tasks.sync_opensolar_hourly",
    ],
    "daily": [
        "switchedon.switchedon.tasks.sync_daily",
        "switchedon.switchedon.opensolar.tasks.sync_opensolar_daily",
    ],
    "cron": {
        "0 */6 * * *": [
            "switchedon.switchedon.tasks.sync_six_hourly",
            "switchedon.switchedon.opensolar.tasks.sync_opensolar_six_hourly",
        ],
    },
}

doctype_js = {
    "Employee": "public/js/employee.js",
}
