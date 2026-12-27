
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from django.db import transaction
from django.core.exceptions import ValidationError

from finance.models import (
    SMSWallet,
    SMSWalletTransaction,
    SMSWalletReservation,
)


SMS_PRICE_PER_SEGMENT = Decimal("7.00")


# ==========================================================
# GSM-7 CHARACTER SET
# ==========================================================

GSM7_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ"
    "ÆæßÉ !\"#¤%&'()*+,-./"
    "0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§"
    "¿abcdefghijklmnopqrstuvwxyzäöñüà"
)

GSM7_EXTENSION = set("\f^{}\\[~]|€")


# ==========================================================
# SMS SEGMENT CALCULATION
# ==========================================================

def calculate_sms_segments(message):

    if not message:
        return 0

    message = str(message)

    is_gsm7 = all(
        char in GSM7_BASIC or char in GSM7_EXTENSION
        for char in message
    )

    if is_gsm7:

        units = sum(
            2 if char in GSM7_EXTENSION else 1
            for char in message
        )

        if units <= 160:
            return 1

        return (units + 152) // 153

    # Unicode / UCS-2
    units = sum(
        2 if ord(char) > 0xFFFF else 1
        for char in message
    )

    if units <= 70:
        return 1

    return (units + 66) // 67


def calculate_sms_cost(message):

    segments = calculate_sms_segments(message)

    cost = (
        SMS_PRICE_PER_SEGMENT * segments
    ).quantize(Decimal("0.01"))

    return segments, cost


# ==========================================================
# RESERVE SMS WALLET BALANCE
# ==========================================================

@transaction.atomic
def reserve_sms_wallet(school, message, reference=None):

    segments, cost = calculate_sms_cost(message)

    if segments <= 0:
        return False, "SMS message is empty.", None

    reference = str(
        reference or f"SMS-{uuid4().hex}"
    ).strip()

    if not reference or len(reference) > 100:
        return False, "Invalid SMS reference.", None

    existing = SMSWalletReservation.objects.filter(
        reference=reference
    ).first()

    if existing:

        if (
            existing.wallet.school_id == school.id
            and existing.amount == cost
            and existing.segments == segments
        ):
            return (
                existing.status == "reserved",
                f"Reservation already exists: {existing.status}.",
                existing,
            )

        return False, "SMS reference already exists.", None

    wallet, _ = SMSWallet.objects.get_or_create(
        school=school
    )

    wallet = SMSWallet.objects.select_for_update().get(
        pk=wallet.pk
    )

    if wallet.available_balance < cost:
        return False, "Insufficient available SMS wallet balance.", None

    wallet.reserved_balance += cost

    wallet.save(
        update_fields=["reserved_balance", "updated_at"]
    )

    reservation = SMSWalletReservation.objects.create(
        wallet=wallet,
        reference=reference,
        amount=cost,
        segments=segments,
        status="reserved",
    )

    return (
        True,
        "SMS wallet balance reserved successfully.",
        reservation,
    )


# ==========================================================
# SETTLE RESERVATION AFTER PROVIDER ACCEPTANCE
# ==========================================================

@transaction.atomic
def settle_sms_wallet_reservation(reference):

    reservation = (
        SMSWalletReservation.objects
        .select_for_update()
        .filter(reference=reference)
        .first()
    )

    if not reservation:
        return False, "SMS reservation not found.", None

    if reservation.status == "charged":

        ledger = SMSWalletTransaction.objects.filter(
            reference=reservation.reference
        ).first()

        return (
            True,
            "SMS reservation was already charged.",
            ledger,
        )

    if reservation.status != "reserved":
        return False, "SMS reservation is not active.", None

    wallet = SMSWallet.objects.select_for_update().get(
        pk=reservation.wallet_id
    )

    if (
        wallet.reserved_balance < reservation.amount
        or wallet.balance < reservation.amount
    ):
        raise ValidationError(
            "SMS wallet reservation or balance is inconsistent."
        )

    balance_before = wallet.balance
    balance_after = balance_before - reservation.amount

    wallet.balance = balance_after
    wallet.reserved_balance -= reservation.amount

    wallet.save(
        update_fields=[
            "balance",
            "reserved_balance",
            "updated_at",
        ]
    )

    ledger = SMSWalletTransaction.objects.create(
        wallet=wallet,
        transaction_type="debit",
        amount=reservation.amount,
        balance_before=balance_before,
        balance_after=balance_after,
        reference=reservation.reference,
        description=(
            f"SMS usage: {reservation.segments} segment(s) "
            f"at ₦{SMS_PRICE_PER_SEGMENT} per segment"
        ),
    )

    reservation.status = "charged"

    reservation.save(
        update_fields=["status", "updated_at"]
    )

    return True, "SMS wallet charged successfully.", ledger


# ==========================================================
# RELEASE RESERVATION AFTER DEFINITIVE REJECTION
# ==========================================================

@transaction.atomic
def release_sms_wallet_reservation(reference):

    reservation = (
        SMSWalletReservation.objects
        .select_for_update()
        .filter(reference=reference)
        .first()
    )

    if not reservation:
        return False, "SMS reservation not found."

    if reservation.status == "released":
        return True, "SMS reservation was already released."

    if reservation.status == "charged":
        return False, "A charged SMS reservation cannot be released."

    wallet = SMSWallet.objects.select_for_update().get(
        pk=reservation.wallet_id
    )

    if wallet.reserved_balance < reservation.amount:
        raise ValidationError(
            "SMS wallet reserved balance is inconsistent."
        )

    wallet.reserved_balance -= reservation.amount

    wallet.save(
        update_fields=["reserved_balance", "updated_at"]
    )

    reservation.status = "released"

    reservation.save(
        update_fields=["status", "updated_at"]
    )

    return True, "Reserved SMS funds released successfully."
