"""Sotuvchi kabineti sxemalari."""

from rest_framework import serializers

from apps.support.constants import TicketCategory


class NotificationSerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    kind = serializers.CharField()
    title = serializers.CharField()
    body = serializers.CharField()
    link = serializers.JSONField()
    created_at = serializers.DateTimeField()
    read_at = serializers.DateTimeField(allow_null=True)
    is_read = serializers.BooleanField()


class SupportTicketCreateSerializer(serializers.Serializer):
    category = serializers.ChoiceField(choices=TicketCategory.choices)
    subject = serializers.CharField(max_length=160)
    body = serializers.CharField(max_length=4000)
    contract = serializers.UUIDField(required=False, allow_null=True)
    attach_shop = serializers.BooleanField(default=False)


class SupportMessageCreateSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=4000)


class SupportMessageSerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    author_role = serializers.CharField()
    author_label = serializers.CharField()
    body = serializers.CharField()
    created_at = serializers.DateTimeField()


class SupportTicketListSerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    reference = serializers.CharField()
    category = serializers.CharField()
    subject = serializers.CharField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()
    last_message_at = serializers.DateTimeField()
    market_place_code = serializers.SerializerMethodField()

    def get_market_place_code(self, obj) -> str | None:
        return obj.market_place.code if obj.market_place_id else None


class SupportTicketDetailSerializer(SupportTicketListSerializer):
    messages = serializers.SerializerMethodField()
    is_open = serializers.BooleanField(read_only=True)

    def get_messages(self, obj) -> list[dict]:
        return SupportMessageSerializer(obj.messages.all(), many=True).data
