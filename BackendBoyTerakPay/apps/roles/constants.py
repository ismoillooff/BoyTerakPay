"""
Rollar, ruxsatlar va ularning YAGONA bog'lanish jadvali.

Qoida: kod ichida `if role == "COLLECTOR"` kabi tekshiruvlar tarqalmasin.
Har bir tekshiruv `has_permission(user, Permission.X, scope)` orqali o'tadi,
manba esa faqat shu fayl (master spetsifikatsiya, 97-bo'lim).
"""

from django.db import models


class Role(models.TextChoices):
    OWNER = "OWNER", "Egasi"
    SUPER_ADMIN = "SUPER_ADMIN", "Bosh administrator"
    MARKET_ADMIN = "MARKET_ADMIN", "Bozor administratori"
    FINANCE_ADMIN = "FINANCE_ADMIN", "Moliya administratori"
    CASHIER = "CASHIER", "Kassir"
    SECTOR_MANAGER = "SECTOR_MANAGER", "Sektor boshqaruvchisi"
    COLLECTOR = "COLLECTOR", "Pattachi"
    SELLER = "SELLER", "Sotuvchi"
    AUDITOR = "AUDITOR", "Auditor"


class ScopeLevel(models.TextChoices):
    """Rol qaysi darajada beriladi."""

    ORGANIZATION = "ORGANIZATION", "Tashkilot"
    MARKET = "MARKET", "Bozor"
    SECTOR = "SECTOR", "Sektor"
    SELF = "SELF", "Faqat o'zi"


SCOPE_BY_ROLE: dict[str, str] = {
    Role.OWNER: ScopeLevel.ORGANIZATION,
    Role.SUPER_ADMIN: ScopeLevel.ORGANIZATION,
    Role.AUDITOR: ScopeLevel.ORGANIZATION,
    Role.MARKET_ADMIN: ScopeLevel.MARKET,
    Role.FINANCE_ADMIN: ScopeLevel.MARKET,
    Role.CASHIER: ScopeLevel.MARKET,
    Role.SECTOR_MANAGER: ScopeLevel.SECTOR,
    Role.COLLECTOR: ScopeLevel.SECTOR,
    Role.SELLER: ScopeLevel.SELF,
}


class Permission(models.TextChoices):
    # --- identity / boshqaruv
    USER_VIEW = "user.view", "Foydalanuvchilarni ko'rish"
    USER_CREATE = "user.create", "Foydalanuvchi yaratish"
    USER_UPDATE = "user.update", "Foydalanuvchini tahrirlash"
    USER_SUSPEND = "user.suspend", "Foydalanuvchini bloklash"
    USER_TELEGRAM_UNLINK = "user.telegram_unlink", "Telegram bog'lanishini uzish"
    ROLE_ASSIGN = "role.assign", "Rol berish/olib tashlash"

    # --- tuzilma
    STRUCTURE_VIEW = "structure.view", "Bozor tuzilmasini ko'rish"
    STRUCTURE_MANAGE = "structure.manage", "Bozor/sektor/savdo joyini boshqarish"

    # --- ijara
    TENANT_MANAGE = "tenant.manage", "Ijarachilarni boshqarish"
    CONTRACT_MANAGE = "contract.manage", "Shartnomalarni boshqarish"

    # --- hisoblash va qarz
    BILLING_VIEW = "billing.view", "Hisoblanmalarni ko'rish"
    BILLING_RUN = "billing.run", "Kunlik hisoblashni ishga tushirish"
    BILLING_CHARGE_MANUAL = "billing.charge_manual", "Qo'lda hisoblanma yaratish"
    BILLING_CHARGE_CANCEL = "billing.charge_cancel", "Hisoblanmani bekor qilish/ozod qilish"
    BILLING_RATE_MANAGE = "billing.rate_manage", "Stavka davrlarini boshqarish"
    BILLING_HEALTH_VIEW = "billing.health_view", "Hisoblash salomatligini ko'rish"

    # --- to'lovlar
    PAYMENT_VIEW = "payment.view", "To'lovlarni ko'rish"
    PAYMENT_INITIATE_ONLINE = "payment.initiate_online", "Online to'lov boshlash"
    PAYMENT_REVERSE = "payment.reverse", "To'lovni bekor qilish (reversal)"

    # --- naqd zanjiri
    CASH_DECLARE = "cash.declare", "Naqd berdim deb e'lon qilish"
    CASH_CONFIRM = "cash.confirm", "Naqd qabul qilinganini tasdiqlash"
    CASH_DISPUTE_RESOLVE = "cash.dispute_resolve", "Nizoni hal qilish"
    HANDOVER_CREATE = "handover.create", "Kassaga topshirish yaratish"
    HANDOVER_CONFIRM = "handover.confirm", "Topshiriqni tasdiqlash"
    CASHBOX_VIEW = "cashbox.view", "Kassa qoldig'ini ko'rish"
    CASHBOX_ADJUST = "cashbox.adjust", "Kassaga tuzatish kiritish"
    CASHBOX_DEPOSIT = "cashbox.deposit", "Kassadan bankka topshirish kiritish"

    # --- QR
    QR_CREATE = "qr.create", "QR to'lov sessiyasini yaratish"

    # --- ko'ndalang
    REPORT_VIEW = "report.view", "Hisobotlarni ko'rish"
    AUDIT_VIEW = "audit.view", "Audit jurnalini ko'rish"
    SELF_VIEW = "self.view", "O'z ma'lumotlarini ko'rish"


P = Permission

# Har bir rolga BEVOSITA berilgan ruxsatlar.
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    Role.OWNER: frozenset(P.values),
    Role.SUPER_ADMIN: frozenset(P.values) - {P.PAYMENT_REVERSE, P.CASHBOX_ADJUST},
    Role.MARKET_ADMIN: frozenset({
        P.USER_VIEW, P.USER_CREATE, P.USER_UPDATE, P.USER_SUSPEND,
        P.USER_TELEGRAM_UNLINK, P.ROLE_ASSIGN,
        P.STRUCTURE_VIEW, P.STRUCTURE_MANAGE,
        P.TENANT_MANAGE, P.CONTRACT_MANAGE,
        P.BILLING_VIEW, P.BILLING_HEALTH_VIEW, P.PAYMENT_VIEW,
        P.CASH_DISPUTE_RESOLVE, P.CASHBOX_VIEW,
        P.REPORT_VIEW, P.AUDIT_VIEW, P.SELF_VIEW,
    }),
    Role.FINANCE_ADMIN: frozenset({
        P.USER_VIEW, P.STRUCTURE_VIEW,
        P.BILLING_VIEW, P.BILLING_RUN,
        P.BILLING_CHARGE_MANUAL, P.BILLING_CHARGE_CANCEL,
        P.BILLING_RATE_MANAGE, P.BILLING_HEALTH_VIEW,
        P.PAYMENT_VIEW, P.PAYMENT_REVERSE,
        P.CASH_DISPUTE_RESOLVE, P.CASHBOX_VIEW, P.CASHBOX_ADJUST,
        P.REPORT_VIEW, P.AUDIT_VIEW, P.SELF_VIEW,
    }),
    Role.CASHIER: frozenset({
        P.STRUCTURE_VIEW, P.PAYMENT_VIEW,
        P.HANDOVER_CONFIRM, P.CASHBOX_VIEW, P.CASHBOX_DEPOSIT,
        P.REPORT_VIEW, P.SELF_VIEW,
    }),
    Role.SECTOR_MANAGER: frozenset({
        P.USER_VIEW, P.STRUCTURE_VIEW,
        P.TENANT_MANAGE, P.BILLING_VIEW, P.PAYMENT_VIEW,
        P.REPORT_VIEW, P.SELF_VIEW,
    }),
    Role.COLLECTOR: frozenset({
        P.STRUCTURE_VIEW, P.BILLING_VIEW, P.PAYMENT_VIEW,
        P.QR_CREATE, P.CASH_CONFIRM, P.HANDOVER_CREATE,
        P.SELF_VIEW,
    }),
    Role.SELLER: frozenset({
        P.SELF_VIEW, P.PAYMENT_INITIATE_ONLINE, P.CASH_DECLARE,
    }),
    Role.AUDITOR: frozenset({
        P.USER_VIEW, P.STRUCTURE_VIEW, P.BILLING_VIEW, P.BILLING_HEALTH_VIEW,
        P.PAYMENT_VIEW,
        P.CASHBOX_VIEW, P.REPORT_VIEW, P.AUDIT_VIEW, P.SELF_VIEW,
    }),
}

# Telegram Mini App'ga kira oladigan rollar va ular ochadigan panel.
MINI_APP_PANEL_BY_ROLE: dict[str, str] = {
    Role.SELLER: "seller",
    Role.COLLECTOR: "collector",
    Role.CASHIER: "cashier",
}
