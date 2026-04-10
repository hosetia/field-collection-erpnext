"""
field_collection/additions/closure_report_hooks.py
"""
import frappe
from frappe.utils import flt


def before_save(doc, method):
    """إعادة حساب الإجماليات من صفوف المراكز"""
    total_r = total_a = total_t = 0
    for row in (doc.center_rows or []):
        total_r += (row.total_receipts or 0)
        total_a += flt(row.total_amount)
        total_t += flt(row.total_transferred)

    doc.total_receipts    = total_r
    doc.total_amount      = total_a
    doc.total_transferred = total_t
    doc.balance           = total_a - total_t
