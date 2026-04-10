"""
field_collection/additions/expenditure_hooks.py
"""
import frappe
from frappe.utils import flt


def before_save(doc, method):
    """حساب المبلغ كتابةً تلقائياً قبل الحفظ"""
    if doc.amount:
        doc.amount_in_words = _amount_to_words(flt(doc.amount))


def _amount_to_words(amount):
    try:
        amount = int(amount)
        billions  = amount // 1_000_000_000
        millions  = (amount % 1_000_000_000) // 1_000_000
        thousands = (amount % 1_000_000) // 1_000
        remainder = amount % 1_000
        parts = []
        if billions:  parts.append(f"{billions} مليار")
        if millions:  parts.append(f"{millions} مليون")
        if thousands: parts.append(f"{thousands} ألف")
        if remainder: parts.append(f"{remainder}")
        return " و ".join(parts) + " ريال فقط لا غير" if parts else "صفر ريال"
    except Exception:
        return f"{amount} ريال"
