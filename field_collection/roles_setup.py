"""
ADDITION — roles_setup.py
تُضاف إلى field_collection/setup.py (استدعِها من after_install أو شغّلها مرة واحدة يدوياً)

bench --site your-site execute field_collection.additions.roles_setup.install_new_roles
"""
import frappe
from frappe.permissions import add_permission, update_permission_property


ROLES = [
    "مدير الصندوق",
    "المدير المالي",
    "المحاسب",
    "مسؤول الإيرادات",
    "مسؤول الصرف",
    "مدير المركز",
    "الرقابة",
]

# ── صلاحيات كل دور على كل DocType ──────────────────────────────
PERMISSIONS = {
    # DocType                         : { Role: {perms} }
    "Collection Receipt": {
        "مدير الصندوق":      {"read":1},
        "المدير المالي":     {"read":1},
        "المحاسب":           {"read":1},
        "مسؤول الإيرادات":  {"read":1,"write":1},
        "مدير المركز":      {"read":1},
        "الرقابة":           {"read":1},
    },
    "Cash Transfer": {
        "مدير الصندوق":      {"read":1,"write":1,"create":1,"submit":1},
        "المدير المالي":     {"read":1,"write":1},
        "المحاسب":           {"read":1},
        "مسؤول الإيرادات":  {"read":1},
        "الرقابة":           {"read":1},
    },
    "Expenditure Order": {
        "مدير الصندوق":      {"read":1,"write":1,"create":1,"submit":1},
        "المدير المالي":     {"read":1,"write":1,"submit":1},
        "مسؤول الصرف":      {"read":1,"write":1,"create":1},
        "الرقابة":           {"read":1},
    },
    "Supply Record": {
        "مدير الصندوق":      {"read":1,"write":1,"create":1,"submit":1},
        "المدير المالي":     {"read":1,"write":1},
        "المحاسب":           {"read":1,"write":1,"create":1},
        "مسؤول الإيرادات":  {"read":1,"write":1,"create":1},
        "الرقابة":           {"read":1},
    },
    "Daily Closure": {
        "مدير الصندوق":      {"read":1,"write":1},
        "المدير المالي":     {"read":1},
        "المحاسب":           {"read":1},
        "مسؤول الإيرادات":  {"read":1},
        "مدير المركز":      {"read":1},
        "الرقابة":           {"read":1},
    },
    "Daily Closure Report": {
        "مدير الصندوق":      {"read":1,"write":1,"create":1,"submit":1},
        "المدير المالي":     {"read":1,"write":1},
        "المحاسب":           {"read":1,"write":1,"create":1},
        "مسؤول الإيرادات":  {"read":1,"write":1,"create":1},
        "الرقابة":           {"read":1},
    },
    "FC Audit Log": {
        "مدير الصندوق":      {"read":1},
        "الرقابة":           {"read":1},
    },
    "Admin Circular": {
        "مدير الصندوق":      {"read":1,"write":1,"create":1},
        "المدير المالي":     {"read":1,"write":1,"create":1},
        "مدير المركز":      {"read":1},
        "الرقابة":           {"read":1},
        "Field Collection Manager": {"read":1,"write":1,"create":1},
        "Field Collector":   {"read":1},
    },
    "Device Registration": {
        "مدير الصندوق":      {"read":1},
        "مدير المركز":      {"read":1},
        "الرقابة":           {"read":1},
    },
    "Vehicle Category": {
        "مدير الصندوق":      {"read":1},
        "مسؤول الإيرادات":  {"read":1},
        "الرقابة":           {"read":1},
    },
    "Collection Center": {
        "مدير الصندوق":      {"read":1,"write":1},
        "مدير المركز":      {"read":1},
        "الرقابة":           {"read":1},
    },
    "Field Collection Settings": {
        "مدير الصندوق":      {"read":1,"write":1},
    },
    "App Notification": {
        "مدير الصندوق":      {"read":1,"write":1,"create":1},
        "مدير المركز":      {"read":1},
    },
}


def install_new_roles():
    """أنشئ الأدوار الجديدة وطبّق صلاحياتها"""
    _create_roles()
    _apply_permissions()
    frappe.db.commit()
    print("✅ New roles installed and permissions applied")


def _create_roles():
    for role in ROLES:
        if not frappe.db.exists("Role", role):
            frappe.get_doc({
                "doctype": "Role",
                "role_name": role,
                "desk_access": 1,
            }).insert(ignore_permissions=True)
            print(f"  ✓ Created role: {role}")
        else:
            print(f"  ~ Role exists: {role}")


def _apply_permissions():
    for dt, roles in PERMISSIONS.items():
        for role, perms in roles.items():
            try:
                add_permission(dt, role, 0)
                for perm, val in perms.items():
                    update_permission_property(dt, role, 0, perm, val)
                print(f"  ✓ {dt} → {role}")
            except Exception as e:
                print(f"  ✗ {dt} → {role}: {e}")


# ── Workflow for Expenditure Order ─────────────────────────────

def create_expenditure_workflow():
    """إنشاء Workflow لاعتماد أوامر الصرف متعدد المراحل"""
    if frappe.db.exists("Workflow", "Expenditure Approval"):
        print("Workflow already exists")
        return

    wf = frappe.new_doc("Workflow")
    wf.workflow_name        = "Expenditure Approval"
    wf.document_type        = "Expenditure Order"
    wf.is_active            = 1
    wf.send_email_alert     = 1
    wf.workflow_state_field = "status"

    states = [
        ("مسودة",                   "Draft",   "مسؤول الصرف"),
        ("بانتظار الاعتماد المالي", "Pending", "المدير المالي"),
        ("بانتظار اعتماد المدير العام","Pending","مدير الصندوق"),
        ("معتمد",                   "Submitted","مدير الصندوق"),
        ("مرفوض",                   "Cancelled","المدير المالي"),
        ("مدفوع",                   "Submitted","مسؤول الصرف"),
    ]
    for state, style, role in states:
        wf.append("states", {
            "state": state,
            "doc_status": "0" if style=="Draft" else "1" if style=="Submitted" else "2",
            "allow_edit": role,
            "update_field": "status",
            "update_value": state,
        })

    transitions = [
        ("مسودة",                   "رفع للاعتماد المالي",    "مسؤول الصرف",   "بانتظار الاعتماد المالي"),
        ("بانتظار الاعتماد المالي", "اعتماد مالي",            "المدير المالي", "بانتظار اعتماد المدير العام"),
        ("بانتظار الاعتماد المالي", "رفض",                    "المدير المالي", "مرفوض"),
        ("بانتظار اعتماد المدير العام","اعتماد المدير العام", "مدير الصندوق",  "معتمد"),
        ("بانتظار اعتماد المدير العام","رفض",                 "مدير الصندوق",  "مرفوض"),
        ("معتمد",                   "تسجيل الدفع",            "مسؤول الصرف",   "مدفوع"),
    ]
    for state, action, role, next_state in transitions:
        wf.append("transitions", {
            "state": state,
            "action": action,
            "allowed": role,
            "next_state": next_state,
        })

    wf.insert(ignore_permissions=True)
    frappe.db.commit()
    print("✅ Expenditure Approval Workflow created")
