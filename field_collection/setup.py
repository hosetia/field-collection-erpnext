import frappe
from frappe.permissions import add_permission, update_permission_property


def after_install():
    _create_roles()
    _setup_permissions()
    _create_settings()
    _create_workspace()
    frappe.db.commit()
    print("✅ Field Collection System installed successfully!")
    print("📋 Next steps:")
    print("   1. Go to Field Collection Settings and configure")
    print("   2. Create Collection Centers with GPS coordinates")
    print("   3. Create Vehicle Categories and Cargo Types")
    print("   4. Create Route Fee table")
    print("   5. Create Device Registrations for each device")


def after_migrate():
    _setup_permissions()
    frappe.db.commit()


def _create_roles():
    for role in ["Field Collector", "Field Collection Manager"]:
        if not frappe.db.exists("Role", role):
            frappe.get_doc({"doctype":"Role","role_name":role,"desk_access":1}).insert(ignore_permissions=True)
    print("✅ Roles created")


def _setup_permissions():
    perms = {
        "Collection Receipt": {
            "Field Collector":         {"read":1,"write":1,"create":1,"submit":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1,"submit":1,"cancel":1,"amend":1},
        },
        "Cash Transfer": {
            "Field Collector":         {"read":1,"create":1,"submit":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1,"submit":1,"cancel":1},
        },
        "Daily Closure": {
            "Field Collector":         {"read":1,"create":1,"submit":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"submit":1,"cancel":1},
        },
        "Device Registration": {
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1},
        },
        "Vehicle Category": {
            "Field Collector":         {"read":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1},
        },
        "Cargo Type": {
            "Field Collector":         {"read":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1},
        },
        "City": {
            "Field Collector":         {"read":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1},
        },
        "Collection Center": {
            "Field Collector":         {"read":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1},
        },
        "Route Fee": {
            "Field Collector":         {"read":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1},
        },
        "App Notification": {
            "Field Collector":         {"read":1},
            "Field Collection Manager":{"read":1,"write":1,"create":1,"delete":1},
        },
        "Field Collection Settings": {
            "Field Collection Manager":{"read":1,"write":1},
        },
    }
    for dt, roles in perms.items():
        for role, p in roles.items():
            try:
                add_permission(dt, role, 0)
                for perm, val in p.items():
                    update_permission_property(dt, role, 0, perm, val)
            except Exception:
                pass
    print("✅ Permissions configured")


def _create_settings():
    if not frappe.db.exists("Field Collection Settings", "Field Collection Settings"):
        doc = frappe.new_doc("Field Collection Settings")
        doc.system_name      = "Field Collection System"
        doc.system_name_ar   = "نظام التحصيل الميداني"
        doc.allow_offline_receipts   = 1
        doc.require_gps              = 1
        doc.geofence_enabled         = 1
        doc.default_geofence_radius  = 500
        doc.sync_interval_seconds    = 30
        doc.max_sync_attempts        = 10
        doc.otp_expiry_seconds       = 180
        doc.qr_expiry_seconds        = 300
        doc.enable_transfers         = 1
        doc.max_transfer_amount      = 0
        doc.enable_penalties         = 1
        doc.enable_geofence_check    = 1
        doc.block_outside_geofence   = 0
        doc.allow_receipt_editing    = 1
        doc.editing_time_limit_hours = 24
        doc.require_full_sync_before_closure = 1
        doc.session_timeout_minutes  = 30
        doc.max_login_attempts       = 5
        doc.block_rooted_devices     = 1
        doc.require_device_activation = 1
        doc.insert(ignore_permissions=True)
    print("✅ Default settings created")


def _create_workspace():
    """إنشاء Workspace لنظام التحصيل"""
    if frappe.db.exists("Workspace", "Field Collection"):
        return
    try:
        ws = frappe.new_doc("Workspace")
        ws.name         = "Field Collection"
        ws.label        = "Field Collection"
        ws.title        = "نظام التحصيل الميداني"
        ws.icon         = "octicon octicon-file-text"
        ws.module       = "Field Collection"
        ws.is_standard  = 0
        ws.insert(ignore_permissions=True)
    except Exception:
        pass
    print("✅ Workspace created")
