import frappe
from frappe.utils import today, now_datetime, add_to_date, get_time


def cleanup_expired_otps():
    """حذف OTP منتهية يومياً"""
    frappe.db.sql(
        "DELETE FROM `tabTransfer OTP` WHERE expires_at < NOW() OR is_used=1")
    frappe.db.commit()
    frappe.logger().info("Field Collection: Cleaned expired OTPs")


def send_closure_reminders():
    """إرسال تذكير بإغلاق اليومية"""
    try:
        settings = frappe.get_cached_doc("Field Collection Settings")
        reminder_hour = int((settings.closure_notification_time or "21:00:00").split(":")[0])
        current_hour  = int(now_datetime().strftime("%H"))

        if current_hour != reminder_hour:
            return

        # المراكز التي لم تغلق اليومية
        open_centers = frappe.db.sql("""
            SELECT DISTINCT cc.name, cc.center_name
            FROM `tabCollection Center` cc
            WHERE cc.is_active=1
              AND NOT EXISTS (
                SELECT 1 FROM `tabDaily Closure` dc
                WHERE dc.center=cc.name AND dc.closure_date=%s
              )
        """, today(), as_dict=True)

        for center in open_centers:
            # إنشاء تنبيه
            notif = frappe.new_doc("App Notification")
            notif.title             = "تذكير: إغلاق اليومية"
            notif.body              = f"يُرجى إغلاق يومية مركز {center.center_name} قبل نهاية اليوم"
            notif.notification_type = "warning"
            notif.target            = "center"
            notif.target_center     = center.name
            notif.sent_at           = now_datetime()
            notif.insert(ignore_permissions=True)

        if open_centers:
            frappe.db.commit()
    except Exception as e:
        frappe.log_error(str(e), "send_closure_reminders")


def check_unsynced_alerts():
    """تنبيه عند وجود أجهزة بسندات غير متزامنة لفترة طويلة"""
    try:
        threshold = add_to_date(now_datetime(), hours=-2)
        unsynced = frappe.db.sql("""
            SELECT collector, COUNT(*) cnt, MAX(creation) last_time
            FROM `tabCollection Receipt`
            WHERE is_synced_mobile=0 AND creation < %s
            GROUP BY collector
        """, threshold, as_dict=True)

        for item in unsynced:
            if item.cnt >= 5:
                notif = frappe.new_doc("App Notification")
                notif.title             = "تحذير: سندات غير متزامنة"
                notif.body              = f"المحصّل {item.collector} لديه {item.cnt} سندات غير متزامنة منذ أكثر من ساعتين"
                notif.notification_type = "danger"
                notif.target            = "user"
                notif.target_user       = item.collector
                notif.sent_at           = now_datetime()
                notif.insert(ignore_permissions=True)

        if unsynced:
            frappe.db.commit()
    except Exception as e:
        frappe.log_error(str(e), "check_unsynced_alerts")
