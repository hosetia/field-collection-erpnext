# This file documents the DocType JSON structures for all remaining doctypes.
# Each is saved to its own folder below.

ROUTE_FEE = {
  "name": "Route Fee",
  "module": "Field Collection",
  "fields": [
    {"fieldname":"vehicle_type","fieldtype":"Link","label":"نوع السيارة","options":"Vehicle Category","reqd":1,"in_list_view":1},
    {"fieldname":"route_from","fieldtype":"Link","label":"من","options":"City","reqd":1,"in_list_view":1},
    {"fieldname":"route_to","fieldtype":"Link","label":"إلى","options":"City","reqd":1,"in_list_view":1},
    {"fieldname":"fee_amount","fieldtype":"Currency","label":"مبلغ الرسوم","reqd":1,"in_list_view":1},
    {"fieldname":"center","fieldtype":"Link","label":"المركز (اختياري)","options":"Collection Center"},
    {"fieldname":"is_active","fieldtype":"Check","label":"نشط","default":1}
  ]
}
