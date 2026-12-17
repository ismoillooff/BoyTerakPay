"""Foydalanuvchi va autentifikatsiya sxemalari."""

from rest_framework import serializers

from core.money import MAX_AMOUNT_TIYIN


class BotStartSerializer(serializers.Serializer):
    telegram_user_id = serializers.IntegerField(min_value=1)


class TelegramProfileSerializer(serializers.Serializer):
    username = serializers.CharField(required=False, allow_blank=True, max_length=64)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=128)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=128)


class BotLinkContactSerializer(serializers.Serializer):
    """
    Bot yuboradigan kontakt ma'lumoti.

    `contact_user_id` ataylab majburiy emas: Telegram uni bermasligi mumkin va
    aynan o'sha holat rad etilishi kerak (servis qatlamida tekshiriladi).
    """

    from_user_id = serializers.IntegerField(min_value=1)
    contact_user_id = serializers.IntegerField(required=False, allow_null=True)
    contact_phone = serializers.CharField(max_length=32)
    telegram_profile = TelegramProfileSerializer(required=False)


class MiniAppAuthSerializer(serializers.Serializer):
    init_data = serializers.CharField(max_length=4096, trim_whitespace=False)


class MiniAppPasswordLoginSerializer(serializers.Serializer):
    """Telegram'siz kirish. Telefon istalgan ko'rinishda — servis normallashtiradi."""

    phone = serializers.CharField(max_length=32)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class SetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class UserSummarySerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    full_name = serializers.CharField()


class AdminLoginSerializer(serializers.Serializer):
    """Login identifikatori — telefon raqami (USERNAME_FIELD)."""

    login = serializers.CharField(max_length=64)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class AdminRefreshSerializer(serializers.Serializer):
    refresh_token = serializers.CharField(max_length=2048)


class AdminSessionUserSerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    full_name = serializers.CharField()
    phone_normalized = serializers.CharField()
    is_superuser = serializers.BooleanField()


class AdminUserListSerializer(serializers.Serializer):
    """
    Ro'yxatdagi foydalanuvchi.

    Telefon TO'LIQ ko'rsatiladi — admin unga qo'ng'iroq qilishi kerak va bu
    endpoint `user.view` ruxsati bilan himoyalangan. Audit jurnalida esa
    telefon niqoblanadi (34-bo'lim).
    """

    public_id = serializers.UUIDField()
    full_name = serializers.CharField()
    phone_normalized = serializers.CharField()
    status = serializers.CharField()
    telegram_link_status = serializers.CharField()
    telegram_user_id = serializers.IntegerField(allow_null=True)
    telegram_linked_at = serializers.DateTimeField(allow_null=True)
    roles = serializers.ListField(child=serializers.CharField())
    places = serializers.ListField(child=serializers.CharField())
    # Brauzerda (Telegram'siz) Mini App'ga kira oladimi.
    has_password = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class SellerCreateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200)
    phone = serializers.CharField(max_length=32)
    market_place_id = serializers.IntegerField()
    daily_rate_tiyin = serializers.IntegerField(min_value=1, max_value=MAX_AMOUNT_TIYIN)
    start_date = serializers.DateField()
    collector_id = serializers.IntegerField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class CollectorCreateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200)
    phone = serializers.CharField(max_length=32)
    market_id = serializers.IntegerField()
    sector_ids = serializers.ListField(child=serializers.IntegerField(), min_length=1)
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, allow_blank=False)


class AuditLogSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    action = serializers.CharField()
    outcome = serializers.CharField()
    actor_label = serializers.CharField()
    actor_role = serializers.CharField()
    telegram_user_id = serializers.IntegerField(allow_null=True)
    entity_type = serializers.CharField()
    entity_id = serializers.CharField()
    metadata = serializers.JSONField()
    request_id = serializers.CharField()
    # Diff ko'rinishi uchun: yozuv paytidagi holat (telefonlar allaqachon niqoblangan).
    before = serializers.JSONField(allow_null=True)
    after = serializers.JSONField(allow_null=True)
    ip_address = serializers.CharField(allow_null=True)
    # Kanal: admin / miniapp / telegram_bot / provider / system. Eski yozuvlarda
    # `metadata.channel` yo'q — `metadata.audience` dan taxmin qilinadi.
    channel = serializers.SerializerMethodField()

    def get_channel(self, obj) -> str | None:
        metadata = getattr(obj, "metadata", None) or {}
        if metadata.get("channel"):
            return str(metadata["channel"])
        legacy = {"admin": "admin", "miniapp": "miniapp", "bot": "telegram_bot"}
        return legacy.get(str(metadata.get("audience", ""))) or None
