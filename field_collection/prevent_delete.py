"""
field_collection/additions/prevent_delete.py
منع حذف أي مستند مالي نهائياً — حتى System Manager
"""
import frappe
from frappe import _

# المستندات التي لا يمكن حذفها أبداً
PROTECTED_DOCTYPES = [
    "Collection Receipt",
    "Cash Transfer",
    "Supply Record",
    "Daily Closure",
    "Daily Closure Report",
    "Expenditure Order",
    "FC Audit Log",
]


def before_delete(doc, method):
    """يُستدعى قبل حذف أي مستند محمي"""
    if doc.doctype in PROTECTED_DOCTYPES:
        frappe.throw(
            _("لا يمكن حذف {0} رقم {1}. المستندات المالية محمية من الحذف نهائياً.").format(
                doc.doctype, doc.name
            ),
            frappe.PermissionError
        )
