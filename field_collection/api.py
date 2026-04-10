# -*- coding: utf-8 -*-
"""
field_collection/api.py
API مع نظام صلاحيات كامل مبني على Field Collection Settings و Device Registration
"""
import frappe, json, hmac, hashlib, random, string
from frappe import _
from frappe.utils import now_datetime, today, cint, flt


# ════════════════════════════════════════════════════════════════
# SETTINGS HELPER
# ════════════════════════════════════════════════════════════════
def get_settings():
    """جلب إعدادات النظام مع cache"""
    return frappe.get_cached_doc("Field Collection Settings")


def get_device_permissions(user):
    """جلب صلاحيات الجهاز المخصصة لهذا المستخدم"""
    device = frappe.db.get_value(
        "Device Registration",
        {"assigned_user": user, "is_activated": 1},
        ["can_create_receipts","can_create_transfers","can_view_reports",
         "can_close_daily","max_daily_receipts","max_single_receipt_amount",
         "name"],
        as_dict=True
    )
    if not device:
        return None
    return device


def check_permission(user, permission_field, amount=None):
    """التحقق من صلاحية معينة"""
    settings = get_settings()
    device   = get_device_permissions(user)

    if not device:
        frappe.throw(_("الجهاز غير مفعّل أو غير مرتبط بحساب"), frappe.PermissionError)

    if permission_field == "can_create_transfers":
        if not settings.enable_transfers:
            frappe.throw(_("التحويلات المالية معطّلة في النظام"), frappe.PermissionError)
        if not device.can_create_transfers:
            frappe.throw(_("ليس لديك صلاحية إجراء التحويلات المالية"), frappe.PermissionError)
        if amount and settings.max_transfer_amount > 0 and flt(amount) > settings.max_transfer_amount:
            frappe.throw(
                _("المبلغ {0} يتجاوز الحد الأقصى المسموح {1}").format(amount, settings.max_transfer_amount),
                frappe.ValidationError
            )

    elif permission_field == "can_create_receipts":
        if not device.can_create_receipts:
            frappe.throw(_("ليس لديك صلاحية إصدار السندات"), frappe.PermissionError)
        if amount and device.max_single_receipt_amount > 0 and flt(amount) > device.max_single_receipt_amount:
            frappe.throw(
                _("قيمة السند {0} تتجاوز الحد المسموح لك {1}").format(amount, device.max_single_receipt_amount),
                frappe.ValidationError
            )
        # حد السندات اليومية
        if device.max_daily_receipts > 0:
            today_count = frappe.db.count("Collection Receipt", {
                "collector": user, "posting_date": today()
            })
            if today_count >= device.max_daily_receipts:
                frappe.throw(
                    _("وصلت للحد الأقصى من السندات اليومية ({0})").format(device.max_daily_receipts),
                    frappe.ValidationError
                )

    elif permission_field == "can_view_reports":
        if not device.can_view_reports:
            frappe.throw(_("ليس لديك صلاحية عرض التقارير"), frappe.PermissionError)

    elif permission_field == "can_close_daily":
        if not device.can_close_daily:
            frappe.throw(_("ليس لديك صلاحية إغلاق اليومية"), frappe.PermissionError)


# ════════════════════════════════════════════════════════════════
# 1. تفعيل الجهاز
# ════════════════════════════════════════════════════════════════
@frappe.whitelist(allow_guest=True)
def activate_device(activation_code, device_id, device_model="",
                    serial_number="", mac_address="", android_version=""):
    settings = get_settings()
    if not settings.require_device_activation:
        frappe.throw(_("التفعيل معطّل في النظام الحالي"))

    record = frappe.db.get_value(
        "Device Registration",
        {"activation_code": activation_code, "is_activated": 0},
        ["name","center","center_name","assigned_user","device_code",
         "center_lat","center_lng","center_radius",
         "can_create_receipts","can_create_transfers",
         "can_view_reports","can_close_daily",
         "max_daily_receipts","max_single_receipt_amount"],
        as_dict=True
    )
    if not record:
        frappe.throw(_("كود التفعيل غير صحيح أو مستخدم مسبقاً"), frappe.ValidationError)

    frappe.db.set_value("Device Registration", record.name, {
        "device_id": device_id, "device_model": device_model,
        "serial_number": serial_number, "mac_address": mac_address,
        "android_version": android_version,
        "is_activated": 1, "activated_at": now_datetime(),
    })
    frappe.db.commit()

    return {
        "status": "success",
        "center": record.center,
        "center_name": record.center_name,
        "user": record.assigned_user,
        "device_code": record.device_code or "A",
        "center_lat": record.center_lat,
        "center_lng": record.center_lng,
        "center_radius": record.center_radius or settings.default_geofence_radius or 500,
        # صلاحيات الجهاز
        "permissions": {
            "can_create_receipts":  cint(record.can_create_receipts),
            "can_create_transfers": cint(record.can_create_transfers),
            "can_view_reports":     cint(record.can_view_reports),
            "can_close_daily":      cint(record.can_close_daily),
            "max_daily_receipts":   cint(record.max_daily_receipts),
            "max_single_amount":    flt(record.max_single_receipt_amount),
        },
        # إعدادات النظام للتطبيق
        "app_settings": {
            "sync_interval":       cint(settings.sync_interval_seconds) or 30,
            "otp_expiry":          cint(settings.otp_expiry_seconds) or 180,
            "qr_expiry":           cint(settings.qr_expiry_seconds) or 300,
            "session_timeout":     cint(settings.session_timeout_minutes) or 30,
            "geofence_enabled":    cint(settings.geofence_enabled),
            "enable_transfers":    cint(settings.enable_transfers),
            "enable_penalties":    cint(settings.enable_penalties),
            "max_transfer_amount": flt(settings.max_transfer_amount),
            "block_rooted":        cint(settings.block_rooted_devices),
        }
    }


# ════════════════════════════════════════════════════════════════
# 2. تسجيل الدخول
# ════════════════════════════════════════════════════════════════
@frappe.whitelist(allow_guest=True)
def collector_login(usr, pwd):
    from frappe.auth import LoginManager
    lm = LoginManager()
    lm.authenticate(usr, pwd)
    lm.post_login()

    user = frappe.get_doc("User", usr)
    if not user.api_key:
        user.api_key = frappe.generate_hash(length=15)
    if not user.api_secret:
        user.api_secret = frappe.generate_hash(length=15)
        user.save(ignore_permissions=True)

    device = frappe.db.get_value(
        "Device Registration",
        {"assigned_user": usr, "is_activated": 1},
        ["center","center_name","center_lat","center_lng","center_radius","device_code",
         "can_create_receipts","can_create_transfers","can_view_reports",
         "can_close_daily","max_daily_receipts","max_single_receipt_amount"],
        as_dict=True
    )
    roles  = [r.role for r in user.roles]
    settings = get_settings()

    return {
        "status": "success",
        "full_name": user.full_name,
        "api_key": user.api_key,
        "api_secret": user.api_secret,
        "role": "مشرف" if "Field Collection Manager" in roles else "محصّل",
        "center":        device.center      if device else None,
        "center_name":   device.center_name if device else None,
        "center_lat":    device.center_lat  if device else None,
        "center_lng":    device.center_lng  if device else None,
        "center_radius": device.center_radius if device else 500,
        "device_code":   device.device_code if device else "A",
        "permissions": {
            "can_create_receipts":  cint(device.can_create_receipts)  if device else 1,
            "can_create_transfers": cint(device.can_create_transfers) if device else 1,
            "can_view_reports":     cint(device.can_view_reports)     if device else 1,
            "can_close_daily":      cint(device.can_close_daily)      if device else 1,
            "max_daily_receipts":   cint(device.max_daily_receipts)   if device else 0,
            "max_single_amount":    flt(device.max_single_receipt_amount) if device else 0,
        } if device else {},
        "app_settings": {
            "sync_interval":    cint(settings.sync_interval_seconds) or 30,
            "otp_expiry":       cint(settings.otp_expiry_seconds) or 180,
            "qr_expiry":        cint(settings.qr_expiry_seconds) or 300,
            "session_timeout":  cint(settings.session_timeout_minutes) or 30,
            "enable_transfers": cint(settings.enable_transfers),
            "enable_penalties": cint(settings.enable_penalties),
            "max_transfer_amount": flt(settings.max_transfer_amount),
        }
    }


# ════════════════════════════════════════════════════════════════
# 3. تسجيل الخروج
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def collector_logout():
    frappe.local.login_manager.logout()
    return {"status": "success"}


# ════════════════════════════════════════════════════════════════
# 4. البيانات الديناميكية
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def get_master_data(center=None):
    vehicle_types = frappe.get_all("Vehicle Category",
        filters={"is_active": 1},
        fields=["name","category_name","category_name_en","description"],
        order_by="category_name")

    cargo_types = frappe.get_all("Cargo Type",
        filters={"is_active": 1},
        fields=["name","cargo_name","cargo_name_en"],
        order_by="cargo_name")

    cities = frappe.get_all("City",
        filters={"is_active": 1},
        fields=["name","city_name","city_name_en","governorate"],
        order_by="city_name")

    centers = frappe.get_all("Collection Center",
        filters={"is_active": 1},
        fields=["name","center_name","center_name_en","latitude","longitude","geofence_radius"],
        order_by="center_name")

    filters = {"is_active": 1}
    if center:
        filters["center"] = center
    fee_table = frappe.get_all("Route Fee",
        filters=filters,
        fields=["name","vehicle_type","route_from","route_to","fee_amount"],
        order_by="vehicle_type")

    return {
        "vehicle_types": vehicle_types,
        "cargo_types":   cargo_types,
        "cities":        cities,
        "centers":       centers,
        "fee_table":     fee_table,
        "versions":      _get_versions(),
    }


@frappe.whitelist()
def get_data_version():
    return _get_versions()


def _get_versions():
    tables = {
        "vehicle_types": "Vehicle Category",
        "cargo_types": "Cargo Type",
        "cities": "City",
        "centers": "Collection Center",
        "fee_table": "Route Fee",
    }
    versions = {}
    for key, dt in tables.items():
        try:
            v = frappe.db.sql(f"SELECT COUNT(*) + UNIX_TIMESTAMP(MAX(modified)) FROM `tab{dt}`")
            versions[key] = int(v[0][0] or 0)
        except Exception:
            versions[key] = 0
    return versions


# ════════════════════════════════════════════════════════════════
# 5. إنشاء سند تحصيل
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def create_receipt(**kwargs):
    data = kwargs
    _validate_receipt(data)

    # صلاحية إصدار سند
    check_permission(frappe.session.user, "can_create_receipts",
                     amount=flt(data.get("total_amount", 0)))

    # Geofence check
    settings = get_settings()
    outside  = cint(data.get("outside_geofence", 0))
    if outside and settings.block_outside_geofence:
        frappe.throw(_("السند خارج النطاق الجغرافي المسموح"), frappe.ValidationError)

    if frappe.db.exists("Collection Receipt", {"client_receipt_id": data["client_receipt_id"]}):
        existing = frappe.db.get_value(
            "Collection Receipt", {"client_receipt_id": data["client_receipt_id"]}, "name")
        return {"status": "exists", "name": existing,
                "client_receipt_id": data["client_receipt_id"]}

    doc = frappe.new_doc("Collection Receipt")
    doc.update({
        "client_receipt_id": data["client_receipt_id"],
        "local_receipt_id":  data.get("local_receipt_id",""),
        "center":            data["center"],
        "driver_name":       data.get("driver_name",""),
        "vehicle_type":      data["vehicle_type"],
        "vehicle_number":    data.get("vehicle_number",""),
        "trailer_number":    data.get("trailer_number",""),
        "cargo_type":        data.get("cargo_type",""),
        "invoice_number":    data.get("invoice_number",""),
        "quantity":          flt(data.get("quantity", 0)),
        "additional_data":   data.get("additional_data",""),
        "route_from":        data.get("route_from",""),
        "route_to":          data.get("route_to",""),
        "route_fee":         flt(data.get("route_fee", 0)),
        "penalty_amount":    flt(data.get("penalty_amount", 0)) if settings.enable_penalties else 0,
        "penalty_reason":    data.get("penalty_reason",""),
        "total_amount":      flt(data["total_amount"]),
        "cash_received":     flt(data.get("cash_received", 0)),
        "office_amount":     flt(data.get("office_amount", 0)),
        "collector":         data["collector"],
        "collector_name":    data.get("collector_name",""),
        "notes":             data.get("notes",""),
        "posting_date":      data.get("posting_date", today()),
        "posting_time":      data.get("posting_time",""),
        "latitude":          flt(data.get("latitude") or 0) or None,
        "longitude":         flt(data.get("longitude") or 0) or None,
        "gps_accuracy":      flt(data.get("gps_accuracy") or 0) or None,
        "outside_geofence":  outside,
        "sync_status":       "يحتاج مراجعة" if outside else "تم المزامنة",
        "is_synced_mobile":  1,
    })
    doc.insert(ignore_permissions=True)
    frappe.db.commit()
    return {"status": "created", "name": doc.name,
            "client_receipt_id": data["client_receipt_id"]}


# ════════════════════════════════════════════════════════════════
# 6. مزامنة دفعية
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def sync_receipts(receipts):
    if isinstance(receipts, str):
        receipts = json.loads(receipts)
    synced, failed = [], []
    for data in receipts:
        try:
            _validate_receipt(data)
            if frappe.db.exists("Collection Receipt",
                                {"client_receipt_id": data["client_receipt_id"]}):
                existing = frappe.db.get_value(
                    "Collection Receipt",
                    {"client_receipt_id": data["client_receipt_id"]}, "name")
                synced.append({"client_receipt_id": data["client_receipt_id"],
                               "name": existing, "status": "exists"})
                continue
            result = create_receipt(**data)
            synced.append({"client_receipt_id": data["client_receipt_id"],
                           "name": result["name"], "status": "created"})
        except Exception as e:
            failed.append({"client_receipt_id": data.get("client_receipt_id",""),
                           "error": str(e)})
    frappe.db.commit()
    return {"synced": synced, "failed": failed,
            "total": len(receipts), "synced_count": len(synced)}


# ════════════════════════════════════════════════════════════════
# 7. التقارير
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def get_daily_summary(center, date=None):
    check_permission(frappe.session.user, "can_view_reports")
    if not date:
        date = today()
    result = frappe.db.sql("""
        SELECT COUNT(*) total_receipts,
               COALESCE(SUM(total_amount),0) total_amount,
               COALESCE(SUM(route_fee),0) route_fees,
               COALESCE(SUM(penalty_amount),0) penalties,
               SUM(CASE WHEN docstatus=1 THEN 1 ELSE 0 END) submitted,
               SUM(CASE WHEN outside_geofence=1 THEN 1 ELSE 0 END) outside_geofence_count
        FROM `tabCollection Receipt`
        WHERE center=%s AND posting_date=%s
    """, (center, date), as_dict=True)
    is_closed = frappe.db.exists("Daily Closure", {"center": center, "closure_date": date})
    summary   = result[0] if result else {}
    summary["is_closed"] = bool(is_closed)
    summary["date"]      = date
    return summary


@frappe.whitelist()
def get_period_report(center, date_from, date_to):
    check_permission(frappe.session.user, "can_view_reports")
    result = frappe.db.sql("""
        SELECT COUNT(*) total_receipts,
               COALESCE(SUM(total_amount),0) total_amount,
               COALESCE(SUM(route_fee),0) route_fees,
               COALESCE(SUM(penalty_amount),0) penalties,
               COUNT(DISTINCT posting_date) working_days
        FROM `tabCollection Receipt`
        WHERE center=%s AND posting_date BETWEEN %s AND %s
    """, (center, date_from, date_to), as_dict=True)
    transfers = frappe.db.sql("""
        SELECT COALESCE(SUM(amount),0) total_transferred
        FROM `tabCash Transfer`
        WHERE from_user=%s AND transfer_date BETWEEN %s AND %s AND status='completed'
    """, (frappe.session.user, date_from, date_to), as_dict=True)
    summary = result[0] if result else {}
    summary["total_transferred"] = transfers[0].total_transferred if transfers else 0
    summary["balance"] = flt(summary.get("total_amount",0)) - flt(summary.get("total_transferred",0))
    return summary


# ════════════════════════════════════════════════════════════════
# 8. إغلاق اليومية
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def close_daily(center, closure_date, total_receipts, total_amount):
    check_permission(frappe.session.user, "can_close_daily")
    settings = get_settings()

    if settings.require_full_sync_before_closure:
        unsynced = frappe.db.count("Collection Receipt", {
            "center": center, "posting_date": closure_date,
            "is_synced_mobile": 0
        })
        if unsynced:
            frappe.throw(
                _("يوجد {0} سندات غير متزامنة. أكمل المزامنة أولاً").format(unsynced),
                frappe.ValidationError
            )

    if frappe.db.exists("Daily Closure", {"center": center, "closure_date": closure_date}):
        frappe.throw(_("اليومية مغلقة بالفعل لهذا التاريخ"), frappe.ValidationError)

    doc = frappe.new_doc("Daily Closure")
    doc.update({
        "center": center, "closure_date": closure_date,
        "total_receipts": cint(total_receipts),
        "total_amount": flt(total_amount),
        "collector": frappe.session.user,
        "closed_at": now_datetime(),
    })
    doc.insert(ignore_permissions=True)
    doc.submit()
    frappe.db.commit()
    return {"status": "closed", "name": doc.name, "closure_date": closure_date}


# ════════════════════════════════════════════════════════════════
# 9. التحويل المالي
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def initiate_transfer(to_user, amount, from_device_id="", from_lat=None, from_lng=None):
    amount = flt(amount)
    check_permission(frappe.session.user, "can_create_transfers", amount=amount)

    balance = _get_balance(frappe.session.user)
    if amount <= 0:
        frappe.throw(_("المبلغ يجب أن يكون أكبر من صفر"), frappe.ValidationError)
    if amount > balance:
        frappe.throw(_("المبلغ {0} أكبر من رصيدك المتاح {1}").format(amount, balance), frappe.ValidationError)

    settings = get_settings()
    digits   = cint(settings.transfer_otp_digits) or 4

    transfer_id  = frappe.generate_hash(length=20)
    sender_otp   = _gen_otp(digits)
    receiver_otp = _gen_otp(digits)

    frappe.db.sql("""
        INSERT INTO `tabTransfer OTP`
        (name, transfer_id, from_user, to_user, amount,
         sender_otp_hash, receiver_otp_hash, expires_at, is_used,
         creation, modified, owner, modified_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,
                DATE_ADD(NOW(), INTERVAL %s SECOND),
                0, NOW(), NOW(), %s, %s)
    """, (transfer_id, transfer_id, frappe.session.user, to_user, amount,
          _hash_otp(sender_otp), _hash_otp(receiver_otp),
          cint(settings.otp_expiry_seconds) or 180,
          frappe.session.user, frappe.session.user))
    frappe.db.commit()
    return {
        "transfer_id": transfer_id,
        "sender_otp":  sender_otp,
        "amount":      amount,
        "expires_in":  cint(settings.otp_expiry_seconds) or 180,
    }


@frappe.whitelist()
def confirm_transfer(transfer_id, sender_otp, receiver_otp):
    rows = frappe.db.sql("""
        SELECT * FROM `tabTransfer OTP`
        WHERE transfer_id=%s AND is_used=0 AND expires_at > NOW()
    """, transfer_id, as_dict=True)

    if not rows:
        frappe.throw(_("العملية منتهية الصلاحية أو غير موجودة"), frappe.ValidationError)
    r = rows[0]

    if not _verify_otp(sender_otp, r.sender_otp_hash):
        frappe.throw(_("كود المرسل غير صحيح"), frappe.ValidationError)
    if not _verify_otp(receiver_otp, r.receiver_otp_hash):
        frappe.throw(_("كود المستلم غير صحيح"), frappe.ValidationError)

    doc = frappe.new_doc("Cash Transfer")
    doc.update({
        "from_user": r.from_user, "to_user": r.to_user,
        "amount": r.amount, "transfer_date": today(),
        "status": "completed", "collector": frappe.session.user,
    })
    doc.insert(ignore_permissions=True)
    doc.submit()
    frappe.db.sql(
        "UPDATE `tabTransfer OTP` SET is_used=1 WHERE transfer_id=%s", transfer_id)
    frappe.db.commit()
    return {"status": "completed", "name": doc.name,
            "amount": r.amount, "transfer_name": doc.name}


@frappe.whitelist()
def get_balance():
    return {"balance": _get_balance(frappe.session.user),
            "user": frappe.session.user}


@frappe.whitelist()
def get_transfers(limit=50):
    user = frappe.session.user
    return frappe.db.sql("""
        SELECT name, from_user, to_user, amount, transfer_date, status,
               (SELECT full_name FROM `tabUser` WHERE name=from_user) as from_name,
               (SELECT full_name FROM `tabUser` WHERE name=to_user)   as to_name
        FROM `tabCash Transfer`
        WHERE from_user=%s OR to_user=%s
        ORDER BY transfer_date DESC LIMIT %s
    """, (user, user, cint(limit)), as_dict=True)


# ════════════════════════════════════════════════════════════════
# 10. التنبيهات
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def get_notifications(limit=50):
    user = frappe.session.user
    return frappe.db.sql("""
        SELECT name, title, body, notification_type,
               is_mandatory, blocks_receipts, sent_at, is_read
        FROM `tabApp Notification`
        WHERE target='all' OR target=%s OR target_user=%s
        ORDER BY sent_at DESC LIMIT %s
    """, (user, user, cint(limit)), as_dict=True)


@frappe.whitelist()
def mark_notification_read(notification_id):
    frappe.db.set_value("App Notification", notification_id, "is_read", 1)
    frappe.db.commit()
    return {"status": "ok"}


# ════════════════════════════════════════════════════════════════
# 11. إعدادات النظام للتطبيق
# ════════════════════════════════════════════════════════════════
@frappe.whitelist()
def get_app_settings():
    """جلب الإعدادات العامة للتطبيق — يُستدعى بعد تسجيل الدخول"""
    settings = get_settings()
    return {
        "system_name":     settings.system_name,
        "system_name_ar":  settings.system_name_ar,
        "logo_url":        settings.logo_url,
        "sync_interval":   cint(settings.sync_interval_seconds) or 30,
        "otp_expiry":      cint(settings.otp_expiry_seconds) or 180,
        "qr_expiry":       cint(settings.qr_expiry_seconds) or 300,
        "session_timeout": cint(settings.session_timeout_minutes) or 30,
        "enable_transfers":cint(settings.enable_transfers),
        "enable_penalties":cint(settings.enable_penalties),
        "enable_geofence": cint(settings.geofence_enabled),
        "block_outside":   cint(settings.block_outside_geofence),
        "allow_editing":   cint(settings.allow_receipt_editing),
        "max_transfer":    flt(settings.max_transfer_amount),
        "block_rooted":    cint(settings.block_rooted_devices),
    }


# ════════════════════════════════════════════════════════════════
# Hooks — تنبيه عند تغيير البيانات
# ════════════════════════════════════════════════════════════════
def notify_data_update(doc, method):
    settings = get_settings()
    if not settings.notify_on_fee_change and doc.doctype == "Route Fee":
        return
    _send_fcm_to_all(
        title="تحديث البيانات الأساسية",
        body=f"تم تعديل {doc.doctype} — يرجى تحديث البيانات",
        data={"type": "data_update", "doctype": doc.doctype},
    )


def notify_fee_update(doc, method):
    _send_fcm_to_all(
        title="تحديث جدول الرسوم",
        body="تم تعديل جدول رسوم المسارات — التحديث إلزامي",
        data={"type": "fee_update", "mandatory": "1", "blocks_receipts": "1"},
    )


def _send_fcm_to_all(title, body, data=None, is_mandatory=False):
    tokens = frappe.db.sql(
        "SELECT fcm_token FROM `tabDevice Registration` WHERE is_activated=1 AND fcm_token IS NOT NULL",
        as_list=True)
    if not tokens:
        return
    # TODO: Integrate Firebase Admin SDK here
    # import firebase_admin; from firebase_admin import messaging
    pass


# ════════════════════════════════════════════════════════════════
# Helpers
# ════════════════════════════════════════════════════════════════
def _validate_receipt(data):
    for f in ["client_receipt_id","center","vehicle_type","total_amount","collector"]:
        if not data.get(f):
            frappe.throw(_("الحقل {0} مطلوب").format(f), frappe.MandatoryError)


def _gen_otp(length=4):
    return ''.join(random.choices(string.digits, k=length))


def _hash_otp(otp):
    secret = frappe.conf.get("otp_secret", "CHANGE_ME_IN_PRODUCTION_USE_STRONG_KEY")
    return hmac.new(secret.encode(), otp.encode(), hashlib.sha256).hexdigest()


def _verify_otp(otp, stored_hash):
    return hmac.compare_digest(_hash_otp(otp), stored_hash)


def _get_balance(user):
    collected   = frappe.db.sql(
        "SELECT COALESCE(SUM(total_amount),0) FROM `tabCollection Receipt` WHERE collector=%s AND docstatus=1", user)
    transferred = frappe.db.sql(
        "SELECT COALESCE(SUM(amount),0) FROM `tabCash Transfer` WHERE from_user=%s AND status='completed'", user)
    return flt(collected[0][0]) - flt(transferred[0][0])
