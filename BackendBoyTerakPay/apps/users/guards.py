"""
Foydalanuvchi ustidagi admin amallari uchun obyekt darajasidagi darvozalar.

Ruxsat (`Permission`) «bu turdagi amalni qila olasanmi» degan savolga javob
beradi. Bu modul esa «AYNAN SHU odamga nisbatan» degan savolga javob beradi.
Ikki xavf yopiladi:

1. **Ierarxiya.** Bozor administratori `user.suspend` ruxsatiga ega, lekin
   u OWNER yoki SUPER_ADMIN ni bloklay olmasligi, sessiyasini yopa olmasligi
   va Telegram'ini uza olmasligi kerak. Qoida: aktorning eng yuqori roli
   nishonnikidan QAT'IY baland bo'lishi shart (tengdosh ham bir-birini
   bloklay olmaydi — bu yuqoriroq darajaning ishi).

2. **Mavjud hisobni «tortib olish».** Sotuvchi/pattachi/kassir yaratishda
   telefon mavjud hisobga tegishli bo'lsa, u qayta ishlatiladi. Aks holda
   admin begona (boshqa bozordagi yoki yuqori darajadagi) hisobga o'z
   qamrovida rol berib, uni o'z ko'rinishiga «tortib» olishi va keyin
   bloklashi mumkin edi. Qoida: mavjud hisob faqat aktorga ALLAQACHON
   ko'rinadigan bo'lsa yoki hech qanday faol roli/ijarasi bo'lmasa qayta
   ishlatiladi — va baribir ierarxiya darvozasidan o'tadi.
"""

from __future__ import annotations

from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from core.exceptions import ConflictError, PermissionDeniedError

#: Nisbiy daraja. Faqat taqqoslash uchun — ruxsatlar baribir
#: `ROLE_PERMISSIONS` dan keladi.
ROLE_RANK: dict[str, int] = {
    Role.OWNER: 100,
    Role.SUPER_ADMIN: 90,
    Role.AUDITOR: 80,
    Role.FINANCE_ADMIN: 70,
    Role.MARKET_ADMIN: 70,
    Role.SECTOR_MANAGER: 50,
    Role.CASHIER: 30,
    Role.COLLECTOR: 20,
    Role.SELLER: 10,
}
SUPERUSER_RANK = 100


def rank_of_roles(roles, *, is_superuser: bool = False) -> int:
    rank = max((ROLE_RANK.get(str(r), 0) for r in roles), default=0)
    return max(rank, SUPERUSER_RANK) if is_superuser else rank


def rank_of_user(user) -> int:
    roles = RoleAssignment.objects.active().filter(user=user).values_list("role", flat=True)
    return rank_of_roles(roles, is_superuser=bool(getattr(user, "is_superuser", False)))


def ensure_can_manage(access, actor, target) -> None:
    """
    Aktor nishon hisob ustida boshqaruv amalini bajara oladimi.

    O'z-o'ziga nisbatan amallar bu yerda tekshirilmaydi (ular alohida
    qoidalar bilan cheklangan).
    """
    if target.id == actor.id:
        return
    actor_rank = rank_of_roles(access.roles, is_superuser=bool(actor.is_superuser))
    if rank_of_user(target) >= actor_rank:
        # 403: nishon ko'rinadi (aks holda bu yerga yetib kelmasdi), lekin
        # uning darajasi aktornikidan past emas.
        raise PermissionDeniedError(
            "Bu hisob sizniki bilan teng yoki yuqori darajada — amalni yuqoriroq "
            "administrator bajarishi kerak."
        )


def ensure_existing_user_attachable(access, actor, user) -> None:
    """Yaratish formasida topilgan MAVJUD hisobga rol/shartnoma qo'shish mumkinmi."""
    from apps.tenants.models import Tenant
    from apps.users.views_admin import _visible_users

    has_footprint = (
        RoleAssignment.objects.active().filter(user=user).exists()
        or Tenant.objects.filter(user=user).exists()
        or user.is_superuser
    )
    if has_footprint and not _visible_users(access).filter(pk=user.pk).exists():
        # Obyekt borligini oshkor qilmaymiz: ism/rol qaytarilmaydi.
        raise ConflictError(
            "Bu telefon raqami sizning qamrovingizdan tashqaridagi hisobga tegishli. "
            "Tashkilot administratoriga murojaat qiling."
        )
    ensure_can_manage(access, actor, user)
