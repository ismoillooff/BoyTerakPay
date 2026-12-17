"""Murojaatlar: egalik, holat mashinasi, bildirishnoma."""

import pytest

from apps.notifications.models import Notification
from apps.support.constants import MessageAuthorRole, TicketCategory, TicketStatus
from apps.support.models import SupportTicket
from apps.support import services
from apps.tenants.models import Tenant
from apps.users.models import User
from core.exceptions import ConflictError, InvalidStateTransition, ValidationError

pytestmark = pytest.mark.django_db


@pytest.fixture
def ticket(seller, contract):
    return services.create_ticket(
        tenant=contract.tenant,
        author=seller,
        category=TicketCategory.PAYMENT,
        subject="30 avgust to'lovim ko'rinmayapti",
        body="Kecha naqd berdim, lekin holat o'zgarmadi.",
    )


# ---------------------------------------------------------------- yaratish
def test_create_ticket_makes_reference_and_first_message(ticket, seller):
    assert ticket.reference.startswith("REQ-")
    assert ticket.status == TicketStatus.SUBMITTED
    assert ticket.messages.count() == 1

    first = ticket.messages.first()
    assert first.author_role == MessageAuthorRole.SELLER
    assert first.author_label == seller.full_name


def test_references_are_unique(seller, contract):
    made = [
        services.create_ticket(
            tenant=contract.tenant, author=seller,
            category=TicketCategory.OTHER, subject=f"Savol {i}", body="Matn",
        )
        for i in range(5)
    ]
    assert len({t.reference for t in made}) == 5


@pytest.mark.parametrize("field", ["subject", "body"])
def test_empty_fields_rejected(seller, contract, field):
    kwargs = {
        "tenant": contract.tenant, "author": seller,
        "category": TicketCategory.OTHER, "subject": "Mavzu", "body": "Matn",
    }
    kwargs[field] = "   "
    with pytest.raises(ValidationError):
        services.create_ticket(**kwargs)


def test_cannot_attach_foreign_market_place(seller, contract, other_place):
    """Begona savdo joyini murojaatga biriktirib bo'lmaydi."""
    with pytest.raises(ValidationError):
        services.create_ticket(
            tenant=contract.tenant, author=seller,
            category=TicketCategory.MARKET_PLACE, subject="Savol", body="Matn",
            market_place=other_place,
        )


# ---------------------------------------------------------------- xabarlar
def test_seller_reply_moves_answered_back_to_review(ticket, seller, finance_admin):
    services.add_message(
        ticket=ticket, author=finance_admin, body="Tekshirdik.",
        role=MessageAuthorRole.STAFF,
    )
    ticket.refresh_from_db()
    assert ticket.status == TicketStatus.ANSWERED

    services.add_message(
        ticket=ticket, author=seller, body="Rahmat, lekin hali ko'rinmayapti.",
        role=MessageAuthorRole.SELLER,
    )
    ticket.refresh_from_db()
    assert ticket.status == TicketStatus.IN_REVIEW


def test_staff_reply_notifies_the_seller(ticket, seller, finance_admin):
    services.add_message(
        ticket=ticket, author=finance_admin, body="Javob.",
        role=MessageAuthorRole.STAFF,
    )
    notification = Notification.objects.get(recipient=seller)
    assert notification.kind == "SUPPORT"
    assert notification.link["screen"] == "ticket"
    assert notification.link["public_id"] == str(ticket.public_id)


def test_cannot_write_to_closed_ticket(ticket, seller, finance_admin):
    services.transition(ticket=ticket, to_status=TicketStatus.CLOSED, actor=finance_admin)

    with pytest.raises(ConflictError):
        services.add_message(
            ticket=ticket, author=seller, body="Yana savol",
            role=MessageAuthorRole.SELLER,
        )


def test_empty_message_rejected(ticket, seller):
    with pytest.raises(ValidationError):
        services.add_message(
            ticket=ticket, author=seller, body="  ", role=MessageAuthorRole.SELLER
        )


# ---------------------------------------------------------------- holat mashinasi
def test_closed_ticket_cannot_be_reopened(ticket, finance_admin):
    services.transition(ticket=ticket, to_status=TicketStatus.CLOSED, actor=finance_admin)

    with pytest.raises(InvalidStateTransition):
        services.transition(
            ticket=ticket, to_status=TicketStatus.IN_REVIEW, actor=finance_admin
        )


def test_closing_records_who_and_when(ticket, finance_admin):
    services.transition(ticket=ticket, to_status=TicketStatus.CLOSED, actor=finance_admin)
    ticket.refresh_from_db()

    assert ticket.closed_at is not None
    assert ticket.closed_by_id == finance_admin.id


def test_message_cannot_be_deleted(ticket):
    with pytest.raises(RuntimeError):
        ticket.messages.first().delete()


# ---------------------------------------------------------------- API egalik
def test_seller_sees_only_own_tickets(miniapp_client, seller, contract, ticket, market):
    """Boshqa ijarachining murojaati ro'yxatga TUSHMAYDI."""
    stranger = User.objects.create_user(phone="+998905559999", full_name="Begona")
    stranger_tenant = Tenant.objects.create(user=stranger, market=market)
    services.create_ticket(
        tenant=stranger_tenant, author=stranger,
        category=TicketCategory.OTHER, subject="Begona murojaat", body="Matn",
    )

    body = miniapp_client(seller).get("/api/v1/seller/support/").json()

    assert body["count"] == 1
    assert body["results"][0]["reference"] == ticket.reference


def test_seller_cannot_open_foreign_ticket(miniapp_client, seller, contract, market):
    stranger = User.objects.create_user(phone="+998905558888", full_name="Begona")
    stranger_tenant = Tenant.objects.create(user=stranger, market=market)
    foreign = services.create_ticket(
        tenant=stranger_tenant, author=stranger,
        category=TicketCategory.OTHER, subject="Begona", body="Matn",
    )

    response = miniapp_client(seller).get(
        f"/api/v1/seller/support/{foreign.public_id}/"
    )
    assert response.status_code == 404


def test_create_ticket_via_api(miniapp_client, seller, contract):
    response = miniapp_client(seller).post(
        "/api/v1/seller/support/",
        {
            "category": "DEBT",
            "subject": "Qarzim noto'g'ri",
            "body": "27-avgust uchun ikki marta hisoblangan.",
        },
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "SUBMITTED"
    assert len(body["messages"]) == 1
    assert SupportTicket.objects.count() == 1


def test_reply_via_api(miniapp_client, seller, contract, ticket):
    response = miniapp_client(seller).post(
        f"/api/v1/seller/support/{ticket.public_id}/messages/",
        {"body": "Qo'shimcha ma'lumot"},
        format="json",
    )

    assert response.status_code == 201
    assert len(response.json()["messages"]) == 2
