import frappe
import random, string


def generate_activation_code(doc, method):
    """توليد كود تفعيل تلقائي إذا لم يكن موجوداً"""
    if not doc.activation_code:
        # توليد كود بصيغة XXXX-XXXX-XXXX
        def seg():
            return ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
        code = f"{seg()}-{seg()}-{seg()}"
        # التأكد من عدم التكرار
        while frappe.db.exists("Device Registration", {"activation_code": code}):
            code = f"{seg()}-{seg()}-{seg()}"
        doc.activation_code = code
