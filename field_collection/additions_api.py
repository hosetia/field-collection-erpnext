# -*- coding: utf-8 -*-
"""
field_collection/additions_api.py
API endpoints للأجزاء الجديدة — تُضاف إلى hooks.py:

في hooks.py أضف:
    from field_collection.additions_api import *   (أو استدعاء كل endpoint بشكل منفصل)
"""
import frappe, json, re
from frappe import _
from frappe.utils import now_datetime, today, cint, flt, date_diff
from .api import check_permission, get_settings, _get_balance, create_audit_log


# ════════════════════════════════════════════════════════════════
# AUDIT LOG HELPER  (أضفها في api.py الأصلي أيضاً)
# ════════════════════════════════════════════════════════════════
def create_audit_log(user, action, doctype_ref="", doc_name="",
                     center="", old_value="", new_value="",
                     extra_info="", device_id=""):
    """تسجيل كل إجراء في سجل التدقيق — لا يمكن حذفه"""
    try:
        log = frappe.new_doc("FC Audit Log")
        log.log_time     = now_datetime()
        log.user         = user
        log.user_full_name = frappe.db.get_value("User", user, "full_name") or user
        log.action       = action
        log.doctype_ref  = doctype_ref
        log.doc_name     = doc_name
        log.center       = center or ""
        log.old_value    = old_value
        log.new_value    = new_value
        log.ip_address   = frappe.local.request_ip if hasattr(frappe.local, 'request_ip') else ""
        log.device_id    = device_id
        log.extra_info   = extra_info
        log.insert(ignore_permissions=True)
        # لا نعمل commit هنا — يتم مع العملية الرئيسية
    except Exception as e:
        frappe.log_error(str(e), "Audit Log Error")


# Hook — يُضاف في doc_events لكل DocType مهم
def audit_on_submit(doc, method):
    create_audit_log(
        user=frappe.session.user,
        action="اعتماد",
        doctype_ref=doc.doctype,
        doc_name=doc.name,
        new_value=f"Status: {getattr(doc, 'status', 'Submitted')}",
    )

def audit_on_save(doc, method):
    if doc.is_new():
        create_audit_log(
            user=frappe.session.user,
            action="إنشاء",
            doctype_ref=doc.doctype,
            doc_name=doc.name,
        )

def audit_on_cancel(doc, method):
    create_audit_log(
        user=frappe.session.user,
        action="إلغاء",
        doctype_ref=doc.doctype,
        doc_name=doc.name,
    )


# ════════════════════════════════════════════════════════════════
# 1. نظام التوريد
# ════════════════════════════════════════════════════════════════

@frappe.whitelist()
def create_supply_record(center, collector, collection_period_from, collection_period_to,
                         total_collected, amount_supplied, receipt_count=0,
                         related_transfer=None, notes=""):
    """تسجيل توريد جديد مع حساب الفرق تلقائياً"""
    total_collected = flt(total_collected)
    amount_supplied = flt(amount_supplied)
    difference      = total_collected - amount_supplied

    doc = frappe.new_doc("Supply Record")
    doc.update({
        "supply_date":            today(),
        "center":                 center,
        "collector":              collector,
        "collection_period_from": collection_period_from,
        "collection_period_to":   collection_period_to,
        "total_collected":        total_collected,
        "amount_supplied":        amount_supplied,
        "difference":             difference,
        "is_reconciled":          1 if difference == 0 else 0,
        "receipt_count":          cint(receipt_count),
        "related_transfer":       related_transfer,
        "notes":                  notes,
    })
    doc.insert(ignore_permissions=True)
    doc.submit()

    create_audit_log(frappe.session.user, "إنشاء", "Supply Record", doc.name,
                     center=center, new_value=f"مورَّد: {amount_supplied}, فرق: {difference}")
    frappe.db.commit()

    return {
        "status":      "created",
        "name":        doc.name,
        "difference":  difference,
        "reconciled":  difference == 0,
    }


@frappe.whitelist()
def get_supply_summary(center, date_from, date_to):
    """ملخص التوريد لمركز وفترة"""
    result = frappe.db.sql("""
        SELECT
            COUNT(*) supply_count,
            COALESCE(SUM(total_collected),0) total_collected,
            COALESCE(SUM(amount_supplied),0)  total_supplied,
            COALESCE(SUM(difference),0)        total_difference,
            SUM(CASE WHEN is_reconciled=1 THEN 1 ELSE 0 END) reconciled_count
        FROM `tabSupply Record`
        WHERE center=%s
          AND supply_date BETWEEN %s AND %s
          AND docstatus=1
    """, (center, date_from, date_to), as_dict=True)
    return result[0] if result else {}


@frappe.whitelist()
def get_reconciliation_report(center=None, date_from=None, date_to=None):
    """تقرير المطابقة: التحصيل مقابل التوريد مع الفروقات"""
    if not date_from: date_from = today()
    if not date_to:   date_to   = today()

    conditions = "AND cr.posting_date BETWEEN %s AND %s"
    params     = [date_from, date_to]
    if center:
        conditions += " AND cr.center=%s"
        params.append(center)

    result = frappe.db.sql(f"""
        SELECT
            cr.center,
            cc.center_name,
            COUNT(cr.name)            receipt_count,
            COALESCE(SUM(cr.total_amount),0) total_collected,
            COALESCE((
                SELECT SUM(sr.amount_supplied)
                FROM `tabSupply Record` sr
                WHERE sr.center=cr.center
                  AND sr.supply_date BETWEEN %s AND %s
                  AND sr.docstatus=1
            ),0) total_supplied,
            COALESCE(SUM(cr.total_amount),0) -
            COALESCE((
                SELECT SUM(sr.amount_supplied)
                FROM `tabSupply Record` sr
                WHERE sr.center=cr.center
                  AND sr.supply_date BETWEEN %s AND %s
                  AND sr.docstatus=1
            ),0) difference
        FROM `tabCollection Receipt` cr
        LEFT JOIN `tabCollection Center` cc ON cc.name=cr.center
        WHERE cr.docstatus=1 {conditions}
        GROUP BY cr.center
        ORDER BY difference DESC
    """, [date_from, date_to, date_from, date_to] + params, as_dict=True)
    return result


# ════════════════════════════════════════════════════════════════
# 2. نظام الصرف
# ════════════════════════════════════════════════════════════════

@frappe.whitelist()
def create_expenditure_order(beneficiary, amount, purpose, center=None,
                              beneficiary_account=None, reference_receipts=None, notes=None):
    """إنشاء أمر صرف جديد — يبدأ كمسودة"""
    # الحد الأدنى: فقط مسؤول الصرف أو أعلى
    roles = [r.role for r in frappe.get_doc("User", frappe.session.user).roles]
    allowed = ["مسؤول الصرف","المدير المالي","مدير الصندوق","System Manager","Field Collection Manager"]
    if not any(r in allowed for r in roles):
        frappe.throw(_("ليس لديك صلاحية إنشاء أوامر الصرف"), frappe.PermissionError)

    amount = flt(amount)
    # المبلغ كتابةً
    amount_words = _amount_to_words(amount)

    doc = frappe.new_doc("Expenditure Order")
    doc.update({
        "order_date":          today(),
        "center":              center,
        "beneficiary":         beneficiary,
        "beneficiary_account": beneficiary_account or "",
        "amount":              amount,
        "amount_in_words":     amount_words,
        "purpose":             purpose,
        "reference_receipts":  reference_receipts or "",
        "status":              "مسودة",
        "requested_by":        frappe.session.user,
        "notes":               notes or "",
    })
    doc.insert(ignore_permissions=True)
    create_audit_log(frappe.session.user, "إنشاء", "Expenditure Order", doc.name,
                     center=center or "", new_value=f"المبلغ: {amount}")
    frappe.db.commit()
    return {"status": "created", "name": doc.name, "amount": amount}


@frappe.whitelist()
def approve_expenditure(order_name, action, note=None):
    """اعتماد أو رفض أمر الصرف — يحدد الإجراء بناءً على دور المعتمد"""
    doc   = frappe.get_doc("Expenditure Order", order_name)
    user  = frappe.session.user
    roles = [r.role for r in frappe.get_doc("User", user).roles]

    if "المدير المالي" in roles or "System Manager" in roles:
        if action == "approve":
            doc.financial_manager_approval = "موافق"
            doc.financial_manager_note     = note or ""
            doc.status = "بانتظار اعتماد المدير العام"
        else:
            doc.financial_manager_approval = "مرفوض"
            doc.financial_manager_note     = note or ""
            doc.status = "مرفوض"
        _append_audit_trail(doc, user, action, "المدير المالي", note)

    elif "مدير الصندوق" in roles:
        if doc.status != "بانتظار اعتماد المدير العام":
            frappe.throw(_("لم يتم الاعتماد المالي بعد"))
        if action == "approve":
            doc.general_manager_approval = "موافق"
            doc.general_manager_note     = note or ""
            doc.status = "معتمد"
        else:
            doc.general_manager_approval = "مرفوض"
            doc.general_manager_note     = note or ""
            doc.status = "مرفوض"
        _append_audit_trail(doc, user, action, "مدير الصندوق", note)
    else:
        frappe.throw(_("ليس لديك صلاحية الاعتماد"), frappe.PermissionError)

    doc.save(ignore_permissions=True)
    if doc.status == "معتمد":
        doc.submit()

    create_audit_log(user, "اعتماد" if action=="approve" else "رفض",
                     "Expenditure Order", order_name,
                     new_value=f"الحالة: {doc.status}")
    frappe.db.commit()
    return {"status": doc.status, "name": order_name}


@frappe.whitelist()
def register_payment(order_name, payment_date, payment_reference):
    """تسجيل الدفع الفعلي"""
    doc = frappe.get_doc("Expenditure Order", order_name)
    if doc.status != "معتمد":
        frappe.throw(_("يجب أن يكون الأمر معتمداً قبل تسجيل الدفع"))
    doc.payment_date      = payment_date
    doc.payment_reference = payment_reference
    doc.paid_by           = frappe.session.user
    doc.status            = "مدفوع"
    _append_audit_trail(doc, frappe.session.user, "دفع", "مسؤول الصرف", payment_reference)
    doc.save(ignore_permissions=True)
    create_audit_log(frappe.session.user, "تسجيل الدخول", "Expenditure Order", order_name)
    frappe.db.commit()
    return {"status": "paid"}


@frappe.whitelist()
def get_expenditure_orders(status=None, center=None, date_from=None, date_to=None):
    filters = {"docstatus": ["!=", 2]}
    if status: filters["status"] = status
    if center: filters["center"] = center
    orders = frappe.get_all("Expenditure Order",
        filters=filters,
        fields=["name","order_date","beneficiary","amount","status","center","purpose"],
        order_by="order_date desc",
        limit=200)
    return orders


# ════════════════════════════════════════════════════════════════
# 3. تقرير الإغلاق الشامل
# ════════════════════════════════════════════════════════════════

@frappe.whitelist()
def generate_daily_closure_report(report_date=None, period_label=None):
    """توليد تقرير الإغلاق الشامل بكل المراكز"""
    if not report_date: report_date = today()

    centers = frappe.get_all("Collection Center",
        filters={"is_active": 1},
        fields=["name","center_name"],
        order_by="center_name")

    rows = []
    total_receipts = 0
    total_amount   = 0
    total_transferred = 0

    for center in centers:
        # سندات اليوم
        receipts = frappe.db.sql("""
            SELECT COUNT(*) cnt, COALESCE(SUM(total_amount),0) amount
            FROM `tabCollection Receipt`
            WHERE center=%s AND posting_date=%s AND docstatus=1
        """, (center.name, report_date), as_dict=True)

        # تحويلات اليوم
        transferred = frappe.db.sql("""
            SELECT COALESCE(SUM(amount),0) amt
            FROM `tabCash Transfer`
            WHERE (from_user IN (
                SELECT assigned_user FROM `tabDevice Registration` WHERE center=%s AND is_activated=1
            )) AND transfer_date=%s AND status='completed'
        """, (center.name, report_date), as_dict=True)

        # تفصيل أنواع السيارات
        veh_detail = frappe.db.sql("""
            SELECT vehicle_type, COUNT(*) cnt
            FROM `tabCollection Receipt`
            WHERE center=%s AND posting_date=%s AND docstatus=1
            GROUP BY vehicle_type
        """, (center.name, report_date), as_dict=True)

        veh_map = {v.vehicle_type: v.cnt for v in veh_detail}

        cnt  = receipts[0].cnt if receipts else 0
        amt  = flt(receipts[0].amount) if receipts else 0
        tran = flt(transferred[0].amt) if transferred else 0

        total_receipts    += cnt
        total_amount      += amt
        total_transferred += tran

        rows.append({
            "center":            center.name,
            "center_name":       center.center_name,
            "total_receipts":    cnt,
            "total_amount":      amt,
            "dina_small":        veh_map.get("دينا صغير", 0),
            "dina_medium":       veh_map.get("دينا وسط", 0),
            "dina_large":        veh_map.get("دينا كبير", 0),
            "dina_khadar":       veh_map.get("دينا خضار", 0),
            "qatira_inside":     veh_map.get("قاطرة داخل المحافظة", 0),
            "qatira_outside":    veh_map.get("قاطرة خارج المحافظة", 0),
            "sks":               veh_map.get("سكس", 0),
            "nafta":             veh_map.get("نفطة", 0),
            "total_transferred": tran,
            "balance":           amt - tran,
            "notes":             "",
        })

    # إنشاء التقرير
    doc = frappe.new_doc("Daily Closure Report")
    doc.report_date      = report_date
    doc.period_label     = period_label or report_date
    doc.prepared_by      = frappe.session.user
    doc.total_receipts   = total_receipts
    doc.total_amount     = total_amount
    doc.total_transferred= total_transferred
    doc.balance          = total_amount - total_transferred
    for row in rows:
        doc.append("center_rows", row)
    doc.insert(ignore_permissions=True)
    frappe.db.commit()

    return {
        "status":      "created",
        "name":        doc.name,
        "rows":        rows,
        "totals": {
            "total_receipts":    total_receipts,
            "total_amount":      total_amount,
            "total_transferred": total_transferred,
            "balance":           total_amount - total_transferred,
        }
    }


# ════════════════════════════════════════════════════════════════
# 4. التعاميم الإدارية
# ════════════════════════════════════════════════════════════════

@frappe.whitelist()
def get_circulars(limit=20):
    """جلب التعاميم النشطة للمستخدم الحالي"""
    user  = frappe.session.user
    roles = [r.role for r in frappe.get_doc("User", user).roles]

    target_map = {
        "Field Collector":         "محصلون",
        "Field Collection Manager":"مشرفون",
        "المحاسب":                 "محاسبون",
        "مدير الصندوق":           "مدراء",
        "المدير المالي":          "مدراء",
        "مدير المركز":            "مشرفون",
    }
    user_targets = set(["الكل"])
    for r in roles:
        if r in target_map:
            user_targets.add(target_map[r])

    circulars = frappe.db.sql("""
        SELECT name, title, circular_number, issued_date,
               priority, content, attachment, read_count
        FROM `tabAdmin Circular`
        WHERE is_active=1
          AND (expiry_date IS NULL OR expiry_date >= %s)
          AND target_audience IN ({})
        ORDER BY issued_date DESC LIMIT %s
    """.format(",".join(["%s"] * len(user_targets))),
        [today()] + list(user_targets) + [cint(limit)],
        as_dict=True)

    # تحديث عداد القراءة
    if circulars:
        for c in circulars:
            frappe.db.sql(
                "UPDATE `tabAdmin Circular` SET read_count=read_count+1 WHERE name=%s",
                c.name)
        frappe.db.commit()

    return circulars


@frappe.whitelist()
def create_circular(title, content, target_audience="الكل",
                    priority="عادي", circular_number=None, expiry_date=None):
    """إنشاء تعميم جديد"""
    roles = [r.role for r in frappe.get_doc("User", frappe.session.user).roles]
    allowed = ["مدير الصندوق","المدير المالي","System Manager","Field Collection Manager"]
    if not any(r in allowed for r in roles):
        frappe.throw(_("ليس لديك صلاحية إنشاء التعاميم"), frappe.PermissionError)

    doc = frappe.new_doc("Admin Circular")
    doc.update({
        "title":           title,
        "content":         content,
        "target_audience": target_audience,
        "priority":        priority,
        "circular_number": circular_number or "",
        "issued_by":       frappe.session.user,
        "issued_date":     today(),
        "expiry_date":     expiry_date,
        "is_active":       1,
    })
    doc.insert(ignore_permissions=True)
    frappe.db.commit()
    return {"status": "created", "name": doc.name}


# ════════════════════════════════════════════════════════════════
# 5. التقارير المالية الإضافية
# ════════════════════════════════════════════════════════════════

@frappe.whitelist()
def get_financial_overview(date_from=None, date_to=None, center=None):
    """نظرة عامة: إيرادات - صرف = رصيد"""
    if not date_from: date_from = today()
    if not date_to:   date_to   = today()

    cond  = ""
    extra = []
    if center:
        cond  = "AND center=%s"
        extra = [center]

    revenue = frappe.db.sql(f"""
        SELECT COALESCE(SUM(total_amount),0) total
        FROM `tabCollection Receipt`
        WHERE docstatus=1 AND posting_date BETWEEN %s AND %s {cond}
    """, [date_from, date_to] + extra, as_dict=True)

    expenditure = frappe.db.sql("""
        SELECT COALESCE(SUM(amount),0) total
        FROM `tabExpenditure Order`
        WHERE docstatus=1 AND status='مدفوع'
          AND payment_date BETWEEN %s AND %s
    """, [date_from, date_to], as_dict=True)

    supplied = frappe.db.sql(f"""
        SELECT COALESCE(SUM(amount_supplied),0) total
        FROM `tabSupply Record`
        WHERE docstatus=1 AND supply_date BETWEEN %s AND %s {cond}
    """, [date_from, date_to] + extra, as_dict=True)

    total_revenue     = flt(revenue[0].total)     if revenue     else 0
    total_expenditure = flt(expenditure[0].total) if expenditure else 0
    total_supplied    = flt(supplied[0].total)    if supplied    else 0

    return {
        "date_from":         date_from,
        "date_to":           date_to,
        "total_revenue":     total_revenue,
        "total_expenditure": total_expenditure,
        "total_supplied":    total_supplied,
        "net_balance":       total_revenue - total_expenditure,
        "undelivered":       total_revenue - total_supplied,
    }


@frappe.whitelist()
def get_collector_performance(date_from=None, date_to=None, center=None):
    """أداء المحصلين: عدد السندات + المبالغ + المتوسط"""
    if not date_from: date_from = today()
    if not date_to:   date_to   = today()

    cond  = ""
    extra = []
    if center:
        cond  = "AND center=%s"
        extra = [center]

    result = frappe.db.sql(f"""
        SELECT
            cr.collector,
            cr.collector_name,
            cr.center,
            cc.center_name,
            COUNT(cr.name)               receipt_count,
            COALESCE(SUM(cr.total_amount),0)  total_amount,
            COALESCE(AVG(cr.total_amount),0)  avg_amount,
            COALESCE(SUM(cr.penalty_amount),0) total_penalties,
            COUNT(DISTINCT cr.posting_date)  working_days
        FROM `tabCollection Receipt` cr
        LEFT JOIN `tabCollection Center` cc ON cc.name=cr.center
        WHERE cr.docstatus=1
          AND cr.posting_date BETWEEN %s AND %s {cond}
        GROUP BY cr.collector
        ORDER BY total_amount DESC
    """, [date_from, date_to] + extra, as_dict=True)
    return result


@frappe.whitelist()
def get_center_performance(date_from=None, date_to=None):
    """أداء المراكز: مقارنة كاملة"""
    if not date_from: date_from = today()
    if not date_to:   date_to   = today()

    return frappe.db.sql("""
        SELECT
            cr.center,
            cc.center_name,
            COUNT(cr.name)               receipt_count,
            COALESCE(SUM(cr.total_amount),0)  total_amount,
            COALESCE(SUM(cr.route_fee),0)      route_fees,
            COALESCE(SUM(cr.penalty_amount),0) penalties,
            COUNT(DISTINCT cr.collector)  collector_count,
            COUNT(DISTINCT cr.posting_date) working_days
        FROM `tabCollection Receipt` cr
        LEFT JOIN `tabCollection Center` cc ON cc.name=cr.center
        WHERE cr.docstatus=1
          AND cr.posting_date BETWEEN %s AND %s
        GROUP BY cr.center
        ORDER BY total_amount DESC
    """, [date_from, date_to], as_dict=True)


# ════════════════════════════════════════════════════════════════
# 6. سجل التدقيق (قراءة)
# ════════════════════════════════════════════════════════════════

@frappe.whitelist()
def get_audit_logs(user=None, action=None, doctype_ref=None,
                   date_from=None, date_to=None, limit=100):
    """جلب سجل التدقيق — للرقابة والمدراء فقط"""
    roles = [r.role for r in frappe.get_doc("User", frappe.session.user).roles]
    allowed = ["System Manager","مدير الصندوق","الرقابة"]
    if not any(r in allowed for r in roles):
        frappe.throw(_("ليس لديك صلاحية عرض سجل التدقيق"), frappe.PermissionError)

    filters = {}
    if user:        filters["user"]        = user
    if action:      filters["action"]      = action
    if doctype_ref: filters["doctype_ref"] = doctype_ref
    if date_from:   filters["log_time"]    = [">=", date_from]
    if date_to:     filters["log_time"]    = ["<=", date_to]

    return frappe.get_all("FC Audit Log",
        filters=filters,
        fields=["name","log_time","user","user_full_name","action",
                "doctype_ref","doc_name","center","ip_address","device_id"],
        order_by="log_time desc",
        limit=cint(limit))


# ════════════════════════════════════════════════════════════════
# 7. مدير المركز
# ════════════════════════════════════════════════════════════════

@frappe.whitelist()
def get_center_collectors(center=None):
    """جلب قائمة المحصلين في مركز معين"""
    if not center:
        # جلب مركز المستخدم الحالي
        center = frappe.db.get_value(
            "Device Registration",
            {"assigned_user": frappe.session.user, "is_activated": 1},
            "center"
        )
    if not center:
        return []

    collectors = frappe.db.sql("""
        SELECT dr.assigned_user, u.full_name, dr.device_code,
               dr.is_activated, dr.activated_at,
               dr.can_create_receipts, dr.can_create_transfers,
               dr.can_view_reports, dr.can_close_daily,
               dr.max_daily_receipts, dr.max_single_receipt_amount
        FROM `tabDevice Registration` dr
        LEFT JOIN `tabUser` u ON u.name=dr.assigned_user
        WHERE dr.center=%s
        ORDER BY u.full_name
    """, center, as_dict=True)
    return collectors


@frappe.whitelist()
def get_center_daily_summary(center=None, date=None):
    """ملخص اليومية للمركز — لمدير المركز"""
    if not date: date = today()
    if not center:
        center = frappe.db.get_value(
            "Device Registration",
            {"assigned_user": frappe.session.user, "is_activated": 1},
            "center"
        )
    if not center:
        frappe.throw(_("لا يوجد مركز مرتبط بهذا الحساب"))

    summary = frappe.db.sql("""
        SELECT
            cr.collector, cr.collector_name,
            COUNT(cr.name) receipt_count,
            COALESCE(SUM(cr.total_amount),0) total_amount
        FROM `tabCollection Receipt` cr
        WHERE cr.center=%s AND cr.posting_date=%s AND cr.docstatus=1
        GROUP BY cr.collector
        ORDER BY total_amount DESC
    """, (center, date), as_dict=True)

    is_closed = frappe.db.exists("Daily Closure", {"center": center, "closure_date": date})

    return {
        "center": center, "date": date,
        "collectors": summary,
        "is_closed":  bool(is_closed),
        "grand_total": sum(r.total_amount for r in summary),
        "total_receipts": sum(r.receipt_count for r in summary),
    }


# ════════════════════════════════════════════════════════════════
# Helpers
# ════════════════════════════════════════════════════════════════

def _append_audit_trail(doc, user, action, role, note):
    """إضافة سطر لسجل مسار التدقيق داخل المستند"""
    user_name = frappe.db.get_value("User", user, "full_name") or user
    entry = f"[{now_datetime()}] {user_name} ({role}) — {action}"
    if note:
        entry += f": {note}"
    doc.audit_trail = (doc.audit_trail or "") + "\n" + entry


def _amount_to_words(amount):
    """تحويل المبلغ لكتابة عربية مبسّطة"""
    try:
        amount = int(flt(amount))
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
