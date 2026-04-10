"""
field_collection/additions/supply_hooks.py
"""
import frappe
from frappe.utils import flt


def before_save(doc, method):
    """حساب الفرق تلقائياً"""
    doc.difference   = flt(doc.total_collected) - flt(doc.amount_supplied)
    doc.is_reconciled = 1 if doc.difference == 0 else 0
