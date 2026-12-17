"""Audit hodisalari lug'ati."""

from django.db import models


class AuditAction(models.TextChoices):
    # --- Telegram / autentifikatsiya (34-bo'lim)
    BOT_START = "BOT_START", "Bot ishga tushirildi"
    CONTACT_RECEIVED = "CONTACT_RECEIVED", "Kontakt qabul qilindi"
    CONTACT_REJECTED_FOREIGN = "CONTACT_REJECTED_FOREIGN", "Begona kontakt rad etildi"
    PHONE_MATCHED = "PHONE_MATCHED", "Telefon topildi"
    PHONE_NOT_FOUND = "PHONE_NOT_FOUND", "Telefon topilmadi"
    TELEGRAM_LINKED = "TELEGRAM_LINKED", "Telegram ulandi"
    TELEGRAM_LINK_FAILED = "TELEGRAM_LINK_FAILED", "Telegram ulanmadi"
    TELEGRAM_UNLINKED = "TELEGRAM_UNLINKED", "Telegram uzildi"
    ACCOUNT_REBIND_ATTEMPT = "ACCOUNT_REBIND_ATTEMPT", "Qayta ulanishga urinish"
    ROLE_RESOLVED = "ROLE_RESOLVED", "Rol aniqlandi"
    MINI_APP_OPEN_REQUEST = "MINI_APP_OPEN_REQUEST", "Mini App ochishga so'rov"
    MINI_APP_AUTH_OK = "MINI_APP_AUTH_OK", "Mini App autentifikatsiyasi"
    MINI_APP_AUTH_FAILED = "MINI_APP_AUTH_FAILED", "Mini App autentifikatsiyasi rad etildi"
    ACCESS_DENIED_SUSPENDED = "ACCESS_DENIED_SUSPENDED", "Bloklangan hisobga kirish urinishi"
    ADMIN_LOGIN_OK = "ADMIN_LOGIN_OK", "Admin kirdi"
    ADMIN_LOGIN_FAILED = "ADMIN_LOGIN_FAILED", "Admin kirishi rad etildi"
    ADMIN_LOGOUT = "ADMIN_LOGOUT", "Admin chiqdi"
    ADMIN_SESSION_REFRESHED = "ADMIN_SESSION_REFRESHED", "Sessiya yangilandi"
    ADMIN_SESSION_REVOKED = "ADMIN_SESSION_REVOKED", "Sessiya bekor qilindi"
    ADMIN_LOGIN_LOCKED = "ADMIN_LOGIN_LOCKED", "Admin hisobi vaqtincha qulflandi"
    SELLER_CREATED = "SELLER_CREATED", "Sotuvchi yaratildi"
    COLLECTOR_CREATED = "COLLECTOR_CREATED", "Pattachi yaratildi"

    # --- boshqaruv
    USER_CREATED = "USER_CREATED", "Foydalanuvchi yaratildi"
    USER_UPDATED = "USER_UPDATED", "Foydalanuvchi tahrirlandi"
    USER_SUSPENDED = "USER_SUSPENDED", "Foydalanuvchi bloklandi"
    USER_REACTIVATED = "USER_REACTIVATED", "Foydalanuvchi tiklandi"
    ROLE_GRANTED = "ROLE_GRANTED", "Rol berildi"
    ROLE_REVOKED = "ROLE_REVOKED", "Rol bekor qilindi"
    CONTRACT_CREATED = "CONTRACT_CREATED", "Shartnoma yaratildi"
    CONTRACT_ENDED = "CONTRACT_ENDED", "Shartnoma tugatildi"
    CONTRACT_UPDATED = "CONTRACT_UPDATED", "Shartnoma tahrirlandi"
    STRUCTURE_CREATED = "STRUCTURE_CREATED", "Bozor tuzilmasi yaratildi"
    STRUCTURE_UPDATED = "STRUCTURE_UPDATED", "Bozor tuzilmasi tahrirlandi"
    CASHIER_CREATED = "CASHIER_CREATED", "Kassir yaratildi"
    COLLECTOR_ASSIGNED = "COLLECTOR_ASSIGNED", "Pattachi sektorga biriktirildi"
    COLLECTOR_UNASSIGNED = "COLLECTOR_UNASSIGNED", "Pattachi sektordan olindi"
    PLACE_COLLECTOR_ASSIGNED = "PLACE_COLLECTOR_ASSIGNED", "Pattachi savdo joyiga biriktirildi"
    PLACE_COLLECTOR_UNASSIGNED = "PLACE_COLLECTOR_UNASSIGNED", "Pattachi savdo joyidan olindi"

    # --- sotuvchi kabineti
    SELLER_SUPPORT_CREATED = "SELLER_SUPPORT_CREATED", "Murojaat yaratildi"
    SELLER_SUPPORT_MESSAGE_SENT = "SELLER_SUPPORT_MESSAGE_SENT", "Murojaatga xabar yozildi"
    SUPPORT_STAFF_REPLY_SENT = "SUPPORT_STAFF_REPLY_SENT", "Xodim murojaatga javob berdi"
    SUPPORT_TICKET_STATUS_CHANGED = "SUPPORT_TICKET_STATUS_CHANGED", "Murojaat holati o'zgardi"
    SUPPORT_TICKET_ASSIGNED = "SUPPORT_TICKET_ASSIGNED", "Murojaat operatorga biriktirildi"
    SUPPORT_TICKET_PRIORITY_CHANGED = "SUPPORT_TICKET_PRIORITY_CHANGED", "Murojaat muhimligi o'zgardi"

    # --- billing (PHASE 7)
    BILLING_RUN_STARTED = "BILLING_RUN_STARTED", "Hisoblash boshlandi"
    BILLING_RUN_COMPLETED = "BILLING_RUN_COMPLETED", "Hisoblash tugadi"
    BILLING_RUN_FAILED = "BILLING_RUN_FAILED", "Hisoblash muvaffaqiyatsiz"
    DAILY_CHARGE_CREATED = "DAILY_CHARGE_CREATED", "Kunlik hisoblanma yaratildi"
    DAILY_CHARGE_SKIPPED = "DAILY_CHARGE_SKIPPED", "Hisoblanma o'tkazib yuborildi"
    DAILY_CHARGE_CANCELLED = "DAILY_CHARGE_CANCELLED", "Hisoblanma bekor qilindi"
    DAILY_CHARGE_EXEMPTED = "DAILY_CHARGE_EXEMPTED", "Hisoblanmadan ozod qilindi"
    DAILY_CHARGE_MANUAL_CREATED = "DAILY_CHARGE_MANUAL_CREATED", "Qo'lda hisoblanma yaratildi"
    RENTAL_RATE_CREATED = "RENTAL_RATE_CREATED", "Stavka davri qo'shildi"
    RENTAL_RATE_CLOSED = "RENTAL_RATE_CLOSED", "Stavka davri yopildi"
    BILLING_PAUSE_CREATED = "BILLING_PAUSE_CREATED", "Hisoblash to'xtatildi"
    BILLING_PAUSE_ENDED = "BILLING_PAUSE_ENDED", "Hisoblash qayta yoqildi"
    BILLING_RECONCILE_RUN = "BILLING_RECONCILE_RUN", "Solishtirish o'tkazildi"

    # --- moliya (keyingi fazalarda ishlatiladi)
    CHARGE_GENERATED = "CHARGE_GENERATED", "Kunlik hisoblanma yaratildi (eskirgan)"
    PAYMENT_CREATED = "PAYMENT_CREATED", "To'lov yaratildi"
    PAYMENT_CONFIRMED = "PAYMENT_CONFIRMED", "To'lov tasdiqlandi"
    PAYMENT_REVERSED = "PAYMENT_REVERSED", "To'lov bekor qilindi"
    CASH_DECLARED = "CASH_DECLARED", "Naqd e'lon qilindi"
    CASH_CONFIRMED = "CASH_CONFIRMED", "Naqd tasdiqlandi"
    CASH_DISPUTED = "CASH_DISPUTED", "Naqd bo'yicha nizo"
    CASH_DECLARATION_REROUTED = "CASH_DECLARATION_REROUTED", "Naqd e'loni boshqa pattachiga o'tkazildi"
    CASH_DECLARATION_CANCELLED = "CASH_DECLARATION_CANCELLED", "Naqd e'lonini sotuvchi bekor qildi"
    HANDOVER_CREATED = "HANDOVER_CREATED", "Kassaga topshirish yaratildi"
    HANDOVER_CONFIRMED = "HANDOVER_CONFIRMED", "Topshiriq tasdiqlandi"
    HANDOVER_DISPUTED = "HANDOVER_DISPUTED", "Topshiriq nizoga o'tkazildi"
    HANDOVER_RESOLVED = "HANDOVER_RESOLVED", "Topshiriq nizosi hal qilindi"
    CASH_DISPUTE_RESOLVED = "CASH_DISPUTE_RESOLVED", "Naqd nizosi hal qilindi"
    CASHBOX_ADJUSTED = "CASHBOX_ADJUSTED", "Kassa tuzatildi"
    CASHBOX_DEPOSITED = "CASHBOX_DEPOSITED", "Kassadan bankka topshirildi"
    CASHIER_DAY_CLOSED = "CASHIER_DAY_CLOSED", "Kassir kunni yopdi"
    RISK_REVIEWED = "RISK_REVIEWED", "Risk hodisasi ko'rib chiqildi"
    MAINTENANCE_NOTE_ADDED = "MAINTENANCE_NOTE_ADDED", "Texnik xizmat izohi qo'shildi"
    MANUAL_BACKUP_CREATED = "MANUAL_BACKUP_CREATED", "Qo'lda zaxira nusxa yaratildi"
    CALENDAR_EXCEPTION_CREATED = "CALENDAR_EXCEPTION_CREATED", "Kalendar istisnosi qo'shildi"
    CALENDAR_EXCEPTION_REMOVED = "CALENDAR_EXCEPTION_REMOVED", "Kalendar istisnosi olib tashlandi"
    QR_SESSION_CREATED = "QR_SESSION_CREATED", "QR sessiya yaratildi"
    QR_SESSION_USED = "QR_SESSION_USED", "QR sessiya ishlatildi"

    # --- online to'lov provayderlari (PHASE 12)
    # Har bir provayder hodisasi ALOHIDA yoziladi: «Payme tranzaksiya
    # yaratdi» va «Payme to'lovni o'tkazdi» — bu ikki BOSHQA fakt, ularni
    # bitta hodisaga qo'shish tekshiruvni imkonsiz qilardi.
    PAYME_TRANSACTION_CREATED = "PAYME_TRANSACTION_CREATED", "Payme tranzaksiya yaratdi"
    PAYME_PAYMENT_PERFORMED = "PAYME_PAYMENT_PERFORMED", "Payme to'lovni o'tkazdi"
    PAYME_PAYMENT_CANCELLED = "PAYME_PAYMENT_CANCELLED", "Payme to'lovni bekor qildi"
    PAYME_FISCAL_DATA_RECEIVED = (
        "PAYME_FISCAL_DATA_RECEIVED", "Payme fiskal chek ma'lumotini yubordi"
    )
    CLICK_PREPARED = "CLICK_PREPARED", "Click Prepare qabul qilindi"
    CLICK_COMPLETED = "CLICK_COMPLETED", "Click Complete qabul qilindi"
    CLICK_FAILED = "CLICK_FAILED", "Click to'lovi muvaffaqiyatsiz"
    PAYMENT_ALLOCATED = "PAYMENT_ALLOCATED", "To'lov taqsimlandi"
    PAYMENT_RECONCILIATION_MISMATCH = (
        "PAYMENT_RECONCILIATION_MISMATCH", "Solishtirishda nomuvofiqlik"
    )
    PAYMENT_CORRECTION_APPLIED = (
        "PAYMENT_CORRECTION_APPLIED", "To'lovga qo'lda tuzatish kiritildi"
    )

    # --- pattachi operatsion hodisalari (64-bo'lim)
    # DIQQAT: har bir sahifa ochilishi auditga YOZILMAYDI. Faqat moliyaviy
    # amal va admin aralashuvini talab qiladigan hodisalar.
    COLLECTOR_ISSUE_CREATED = "COLLECTOR_ISSUE_CREATED", "Pattachi muammo bildirdi"
    COLLECTOR_ISSUE_REVIEWED = "COLLECTOR_ISSUE_REVIEWED", "Muammo ko'rib chiqishga olindi"
    COLLECTOR_ISSUE_RESOLVED = "COLLECTOR_ISSUE_RESOLVED", "Muammo hal qilindi"

    # --- bildirishnoma navbati (admin aralashuvi)
    NOTIFICATION_RETRY_REQUESTED = (
        "NOTIFICATION_RETRY_REQUESTED", "Bildirishnoma qayta yuborishga qo'yildi"
    )


class AuditOutcome(models.TextChoices):
    SUCCESS = "SUCCESS", "Muvaffaqiyatli"
    FAILURE = "FAILURE", "Muvaffaqiyatsiz"
