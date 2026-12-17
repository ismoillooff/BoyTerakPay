"""To'lov domeni xatolari."""

from core.exceptions import ConflictError, InvalidStateTransition, ValidationError


class PaymentTransitionNotAllowed(InvalidStateTransition):
    code = "payment_transition_not_allowed"
    message = "To'lov holatining bu o'tishi ruxsat etilmagan."


class DuplicatePayment(ConflictError):
    code = "duplicate_payment"
    message = "Bu amal allaqachon bajarilgan."


class NothingToPay(ValidationError):
    code = "nothing_to_pay"
    message = "Yopilishi kerak bo'lgan qarz topilmadi."
