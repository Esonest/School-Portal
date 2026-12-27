
from decimal import Decimal
from uuid import uuid4

from django.db import transaction
from django.core.exceptions import ValidationError

from finance.models import (
    RuachSMSProviderWallet,
    RuachSMSProviderTransaction,
)


ZERO = Decimal("0.00")


def get_ruach_wallet():
    wallet, _ = RuachSMSProviderWallet.objects.get_or_create(
        pk=1,
        defaults={
            "balance": ZERO,
            "reserved_balance": ZERO,
        },
    )
    return wallet


@transaction.atomic
def fund_ruach_wallet(
    amount,
    reference=None,
    description="Manual Ruach funding",
):
    amount = Decimal(str(amount))

    if amount <= ZERO:
        raise ValidationError(
            "Funding amount must be greater than zero."
        )

    reference = str(
        reference or f"RUACH-FUND-{uuid4().hex}"
    ).strip()

    if not reference or len(reference) > 100:
        raise ValidationError("Invalid funding reference.")

    wallet, _ = RuachSMSProviderWallet.objects.get_or_create(
        pk=1,
        defaults={
            "balance": ZERO,
            "reserved_balance": ZERO,
        },
    )

    wallet = RuachSMSProviderWallet.objects.select_for_update().get(
        pk=wallet.pk
    )

    existing = RuachSMSProviderTransaction.objects.filter(
        reference=reference
    ).first()

    if existing:
        if (
            existing.transaction_type == "funding"
            and existing.amount == amount
        ):
            return wallet

        raise ValidationError(
            "This provider wallet reference already exists."
        )

    before = wallet.balance

    wallet.balance += amount
    wallet.save(update_fields=["balance", "updated_at"])

    RuachSMSProviderTransaction.objects.create(
        wallet=wallet,
        transaction_type="funding",
        amount=amount,
        balance_before=before,
        balance_after=wallet.balance,
        reserved_before=wallet.reserved_balance,
        reserved_after=wallet.reserved_balance,
        reference=reference,
        description=description,
    )

    return wallet


@transaction.atomic
def reserve_ruach_sms_cost(
    amount,
    reference,
    school=None,
    sms_recipient_log_id=None,
):
    amount = Decimal(str(amount))
    reference = str(reference).strip()

    if amount <= ZERO:
        raise ValidationError(
            "Reservation must be greater than zero."
        )

    if not reference or len(reference) > 100:
        raise ValidationError("Invalid provider reservation reference.")

    wallet = RuachSMSProviderWallet.objects.select_for_update().get(
        pk=1
    )

    existing = RuachSMSProviderTransaction.objects.filter(
        reference=reference,
        transaction_type__in=["reserve", "debit", "release"],
    ).first()

    if existing:
        if (
            existing.transaction_type == "reserve"
            and existing.amount == amount
            and existing.school_id == getattr(school, "pk", None)
        ):
            return wallet

        raise ValidationError(
            "Provider reservation reference already exists."
        )

    if wallet.available_balance < amount:
        raise ValidationError(
            "TECHCENTER Ruach provider wallet has insufficient available balance."
        )

    before_balance = wallet.balance
    before_reserved = wallet.reserved_balance

    wallet.reserved_balance += amount

    wallet.save(
        update_fields=["reserved_balance", "updated_at"]
    )

    RuachSMSProviderTransaction.objects.create(
        wallet=wallet,
        transaction_type="reserve",
        amount=amount,
        balance_before=before_balance,
        balance_after=wallet.balance,
        reserved_before=before_reserved,
        reserved_after=wallet.reserved_balance,
        reference=reference,
        school=school,
        sms_recipient_log_id=sms_recipient_log_id,
        description="SMS provider cost reserved before submission",
    )

    return wallet


@transaction.atomic
def settle_ruach_sms_cost(
    amount,
    reference,
    school=None,
    sms_recipient_log_id=None,
):
    amount = Decimal(str(amount))
    reference = str(reference).strip()

    if amount <= ZERO:
        raise ValidationError("Charge must be greater than zero.")

    wallet = RuachSMSProviderWallet.objects.select_for_update().get(
        pk=1
    )

    reservation = RuachSMSProviderTransaction.objects.filter(
        reference=reference,
        transaction_type="reserve",
    ).first()

    if not reservation:
        raise ValidationError(
            "Original provider reservation was not found."
        )

    if reservation.amount != amount:
        raise ValidationError(
            "Provider settlement amount does not match reservation."
        )

    if reservation.school_id != getattr(school, "pk", None):
        raise ValidationError(
            "Provider reservation school does not match."
        )

    if (
        RuachSMSProviderTransaction.objects.filter(
            reference=reference,
            transaction_type="debit",
        ).exists()
    ):
        return wallet

    if RuachSMSProviderTransaction.objects.filter(
        reference=reference,
        transaction_type="release",
    ).exists():
        raise ValidationError(
            "A released provider reservation cannot be charged."
        )

    if wallet.reserved_balance < amount:
        raise ValidationError(
            "Insufficient reserved provider balance."
        )

    if wallet.balance < amount:
        raise ValidationError(
            "Provider wallet balance is insufficient."
        )

    before_balance = wallet.balance
    before_reserved = wallet.reserved_balance

    wallet.balance -= amount
    wallet.reserved_balance -= amount

    wallet.save(
        update_fields=[
            "balance",
            "reserved_balance",
            "updated_at",
        ]
    )

    RuachSMSProviderTransaction.objects.create(
        wallet=wallet,
        transaction_type="debit",
        amount=amount,
        balance_before=before_balance,
        balance_after=wallet.balance,
        reserved_before=before_reserved,
        reserved_after=wallet.reserved_balance,
        reference=reference,
        school=school,
        sms_recipient_log_id=sms_recipient_log_id,
        description="Ruach SMS provider charge",
    )

    return wallet


@transaction.atomic
def release_ruach_sms_reservation(
    amount,
    reference,
    school=None,
    sms_recipient_log_id=None,
):
    amount = Decimal(str(amount))
    reference = str(reference).strip()

    if amount <= ZERO:
        raise ValidationError(
            "Release amount must be greater than zero."
        )

    wallet = RuachSMSProviderWallet.objects.select_for_update().get(
        pk=1
    )

    reservation = RuachSMSProviderTransaction.objects.filter(
        reference=reference,
        transaction_type="reserve",
    ).first()

    if not reservation:
        raise ValidationError(
            "Original provider reservation was not found."
        )

    if reservation.amount != amount:
        raise ValidationError(
            "Provider release amount does not match reservation."
        )

    if reservation.school_id != getattr(school, "pk", None):
        raise ValidationError(
            "Provider reservation school does not match."
        )

    if RuachSMSProviderTransaction.objects.filter(
        reference=reference,
        transaction_type="debit",
    ).exists():
        raise ValidationError(
            "A charged provider reservation cannot be released."
        )

    if RuachSMSProviderTransaction.objects.filter(
        reference=reference,
        transaction_type="release",
    ).exists():
        return wallet

    if wallet.reserved_balance < amount:
        raise ValidationError(
            "Insufficient reserved balance to release."
        )

    before_balance = wallet.balance
    before_reserved = wallet.reserved_balance

    wallet.reserved_balance -= amount

    wallet.save(
        update_fields=["reserved_balance", "updated_at"]
    )

    RuachSMSProviderTransaction.objects.create(
        wallet=wallet,
        transaction_type="release",
        amount=amount,
        balance_before=before_balance,
        balance_after=wallet.balance,
        reserved_before=before_reserved,
        reserved_after=wallet.reserved_balance,
        reference=reference,
        school=school,
        sms_recipient_log_id=sms_recipient_log_id,
        description="Released SMS provider cost reservation",
    )

    return wallet
