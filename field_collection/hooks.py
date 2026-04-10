app_name        = "field_collection"
app_title       = "Field Collection"
app_publisher   = "Your Company"
app_description = "نظام التحصيل الميداني — Field Collection System"
app_version     = "1.0.0"
app_email       = "dev@yourcompany.com"
app_license     = "MIT"
app_icon        = "octicon octicon-file-text"
app_color       = "#1565C0"

fixtures = [
    {"dt": "Role", "filters": [["name","in",
        ["Field Collector","Field Collection Manager"]]]},
    {"dt": "Field Collection Settings"},
]

doc_events = {
    "Vehicle Category":    {"after_save": "field_collection.api.notify_data_update"},
    "Cargo Type":          {"after_save": "field_collection.api.notify_data_update"},
    "City":                {"after_save": "field_collection.api.notify_data_update"},
    "Collection Center":   {"after_save": "field_collection.api.notify_data_update"},
    "Route Fee":           {"after_save": "field_collection.api.notify_fee_update"},
    "Device Registration": {
        "before_save": "field_collection.device_hooks.generate_activation_code",
    },
}

scheduler_events = {
    "daily": [
        "field_collection.tasks.cleanup_expired_otps",
        "field_collection.tasks.send_closure_reminders",
    ],
    "hourly": [
        "field_collection.tasks.check_unsynced_alerts",
    ],
}

after_install   = "field_collection.setup.after_install"
after_migrate   = "field_collection.setup.after_migrate"

website_route_rules = [
    {"from_route": "/verify", "to_route": "verify_receipt"},
]
