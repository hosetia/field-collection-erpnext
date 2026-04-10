"""
additions_hooks.py
══════════════════════════════════════════════════════════════════
أضف هذه الإضافات إلى hooks.py الموجود فقط — لا تبدّل الأصلي

الطريقة:
    افتح hooks.py ثم:
    1. أضف الـ fixtures الجديدة
    2. أضف doc_events الجديدة
    3. أضف scheduler_events الجديدة
══════════════════════════════════════════════════════════════════
"""

# ── أضف للـ fixtures الموجودة ─────────────────────────────────
FIXTURES_TO_ADD = [
    {"dt": "Role", "filters": [["name","in",[
        "مدير الصندوق","المدير المالي","المحاسب",
        "مسؤول الإيرادات","مسؤول الصرف","مدير المركز","الرقابة"
    ]]]},
]

# ── أضف للـ doc_events الموجودة ──────────────────────────────
DOC_EVENTS_TO_ADD = {
    # منع حذف المستندات المالية
    "Collection Receipt": {
        "before_delete": "field_collection.additions.prevent_delete.before_delete",
        "after_save":    "field_collection.additions_api.audit_on_save",
        "on_submit":     "field_collection.additions_api.audit_on_submit",
        "on_cancel":     "field_collection.additions_api.audit_on_cancel",
    },
    "Cash Transfer": {
        "before_delete": "field_collection.additions.prevent_delete.before_delete",
        "after_save":    "field_collection.additions_api.audit_on_save",
        "on_submit":     "field_collection.additions_api.audit_on_submit",
    },
    "Expenditure Order": {
        "after_save":    "field_collection.additions_api.audit_on_save",
        "on_submit":     "field_collection.additions_api.audit_on_submit",
        "on_cancel":     "field_collection.additions_api.audit_on_cancel",
        "before_save":   "field_collection.additions.expenditure_hooks.before_save",
    },
    "Supply Record": {
        "before_save":   "field_collection.additions.supply_hooks.before_save",
        "after_save":    "field_collection.additions_api.audit_on_save",
    },
    "Daily Closure Report": {
        "before_save":   "field_collection.additions.closure_report_hooks.before_save",
    },
}

# ── أضف للـ scheduler_events الموجودة ──────────────────────────
SCHEDULER_EVENTS_TO_ADD = {
    "daily": [
        "field_collection.additions.tasks.generate_daily_reports",
        "field_collection.additions.tasks.backup_database",
    ],
    "weekly": [
        "field_collection.additions.tasks.weekly_reconciliation_check",
    ],
}
