
from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError

from .recipient_utils import normalize_email, normalize_phone

from students.models import (
    Announcement,
    MessageLog,
    SMSRecipientLog,
)

from .announcement_service import get_announcement_recipients
from .email_service import send_brevo_email
from .whatsapp_service import send_whatsapp_logged
from .sms_billing import (
    calculate_sms_cost,
    reserve_sms_wallet,
    settle_sms_wallet_reservation,
    release_sms_wallet_reservation,
)

from .ruach_sms import (
    send_ruach_sms,
    RuachSMSRejected,
    RuachSMSUncertain,
)

from finance.services.ruach_wallet import (
    get_ruach_wallet,
    reserve_ruach_sms_cost,
    settle_ruach_sms_cost,
    release_ruach_sms_reservation,
)


# Ruach confirmed pricing, VAT included.
RUACH_SMS_PRICE_PER_SEGMENT = Decimal("6.02")


def process_announcement(announcement):

    print("🚀 PROCESS ANNOUNCEMENT STARTED")
    print("PROCESSING:", announcement.id)
    print("CHANNELS:", announcement.send_channels)

    students = get_announcement_recipients(announcement)

    sent_emails = set()
    sent_whatsapp_numbers = set()
    processed_sms_numbers = set()

    school = announcement.school
    school_name = school.name

    subject = f"{school_name} Announcement"

    html_content = f"""
        <h2>{school_name}</h2>
        <p>via TECHCENTER School Portal</p>
        <hr>
        <p>{announcement.message}</p>
    """

    for student in students:

        print("=" * 60)
        print("STUDENT:", student)
        print("EMAIL:", student.parent_email)
        print("PHONE:", student.parent_phone)
        print("=" * 60)

        # =====================================================
        # EMAIL
        # =====================================================

        email = normalize_email(student.parent_email)

        if (
            "email" in announcement.send_channels
            and email
            and email not in sent_emails
            and school.email_enabled
        ):

            sent_emails.add(email)

            success, response = send_brevo_email(
                email,
                student.parent_name or "Parent",
                subject,
                html_content,
                school,
            )

            print("EMAIL:", success, response)

            MessageLog.objects.create(
                school=school,
                announcement=announcement,
                recipient=email,
                channel="email",
                status="sent" if success else "failed",
                response=str(response),
            )

        # =====================================================
        # WHATSAPP
        # =====================================================

        phone = normalize_phone(student.parent_phone)

        if (
            "whatsapp" in announcement.send_channels
            and phone
            and phone not in sent_whatsapp_numbers
            and student.parent_whatsapp_opt_in
        ):

            sent_whatsapp_numbers.add(phone)

            success, response, message_log = send_whatsapp_logged(
                school=school,
                announcement=announcement,
                recipient=phone,
                phone=phone,
                template_name="school_announcement",
                template_parameters=[
                    school_name,
                    "Announcement",
                    announcement.message,
                ],
            )

            print("WHATSAPP:", success, response)

            if success:
                print(
                    "WHATSAPP ACCEPTED:",
                    message_log.whatsapp_message_id,
                )
            else:
                print("WHATSAPP FAILED:", response)

        # =====================================================
        # SMS — RUACH PROVIDER
        # =====================================================

        if "sms" not in announcement.send_channels:
            continue

        # ---------------------------------------------
        # CHECK SCHOOL SMS SETTINGS
        # ---------------------------------------------

        if not school.sms_enabled:
            print("SMS SKIPPED: SMS is disabled for this school.")
            continue

        if not school.sms_sender_id:
            print("SMS SKIPPED: School has no Sender ID.")
            continue

        if not school.sms_sender_id_approved:
            print("SMS SKIPPED: Sender ID has not been approved.")
            continue

        phone = normalize_phone(student.parent_phone)

        if not phone:
            print("SMS SKIPPED: Invalid parent phone:", student.id)
            continue

        if not student.parent_sms_opt_in:
            print("SMS SKIPPED: No SMS consent:", student.id)
            continue

        if phone in processed_sms_numbers:
            print("SMS SKIPPED: Duplicate phone:", phone)
            continue

        processed_sms_numbers.add(phone)

        # ---------------------------------------------
        # CALCULATE SCHOOL AND PROVIDER COST
        # ---------------------------------------------

        segments, school_cost = calculate_sms_cost(
            announcement.message
        )

        if segments <= 0:
            print("SMS SKIPPED: Empty message.")
            continue

        provider_cost = (
            RUACH_SMS_PRICE_PER_SEGMENT * segments
        ).quantize(Decimal("0.01"))

        credits_required = segments * 28

        # ---------------------------------------------
        # CREATE RECIPIENT LOG
        # ---------------------------------------------

        reference = f"SMS-{uuid4().hex}"

        sms_log, created = SMSRecipientLog.objects.get_or_create(
            announcement=announcement,
            recipient_phone=phone,
            defaults={
                "school": school,
                "student": student,
                "sms_segments": segments,
                "credits_required": credits_required,
                "credits_charged": 0,
                "reference": reference,
                "status": "pending",
            },
        )

        # Do not resend existing logs automatically.
        # A pending log may represent a previous uncertain submission.
        if not created:

            print(
                "SMS SKIPPED: Recipient log already exists.",
                sms_log.id,
                sms_log.status,
            )

            continue

        print(
            "SMS PREPARED:",
            phone,
            "| SEGMENTS:",
            segments,
            "| SCHOOL COST:",
            school_cost,
            "| PROVIDER COST:",
            provider_cost,
            "| REFERENCE:",
            sms_log.reference,
        )

        # ---------------------------------------------
        # RESERVE SCHOOL SMS WALLET
        # ---------------------------------------------

        school_reserved, school_message, school_reservation = (
            reserve_sms_wallet(
                school=school,
                message=announcement.message,
                reference=sms_log.reference,
            )
        )

        if not school_reserved:

            sms_log.status = "failed"
            sms_log.failure_reason = school_message

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("SMS FAILED: SCHOOL WALLET:", school_message)
            continue

        # ---------------------------------------------
        # RESERVE CENTRAL RUACH PROVIDER WALLET
        # ---------------------------------------------

        try:

            get_ruach_wallet()

            reserve_ruach_sms_cost(
                amount=provider_cost,
                reference=sms_log.reference,
                school=school,
                sms_recipient_log_id=sms_log.id,
            )

        except Exception as exc:

            release_sms_wallet_reservation(
                sms_log.reference
            )

            sms_log.status = "failed"
            sms_log.failure_reason = (
                f"Ruach provider wallet reservation failed: {exc}"
            )

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("SMS FAILED: PROVIDER WALLET:", exc)
            continue

        # ---------------------------------------------
        # SUBMIT SMS TO RUACH
        # ---------------------------------------------

        try:

            result = send_ruach_sms(
                phone=phone,
                message=announcement.message,
                sender_id=school.sms_sender_id,
            )

        except RuachSMSRejected as exc:

            # Provider explicitly rejected this submission.
            # Both reservations can safely be released.

            release_sms_wallet_reservation(
                sms_log.reference
            )

            release_ruach_sms_reservation(
                amount=provider_cost,
                reference=sms_log.reference,
                school=school,
                sms_recipient_log_id=sms_log.id,
            )

            sms_log.status = "failed"
            sms_log.failure_reason = str(exc)

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("SMS REJECTED BY RUACH:", exc)
            continue

        except RuachSMSUncertain as exc:

            # Ruach may have accepted the SMS despite the
            # connection or response problem.
            #
            # Keep reservations and pending status.
            # Do not automatically resend or refund.

            sms_log.status = "pending"
            sms_log.failure_reason = (
                f"Ruach submission outcome uncertain: {exc}"
            )

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("SMS OUTCOME UNCERTAIN:", exc)
            continue

        except Exception as exc:

            # Unexpected failure after submission attempt.
            # Keep reservations for manual reconciliation.

            sms_log.status = "pending"
            sms_log.failure_reason = (
                f"Unexpected SMS submission error: {exc}"
            )

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("SMS UNEXPECTED ERROR:", exc)
            continue

        # ---------------------------------------------
        # RUACH ACCEPTED THE SMS
        # ---------------------------------------------

        message_id = result["message_id"]

        sms_log.provider_message_id = message_id
        sms_log.status = "submitted"
        sms_log.failure_reason = ""

        sms_log.save(
            update_fields=[
                "provider_message_id",
                "status",
                "failure_reason",
                "updated_at",
            ]
        )

        print(
            "RUACH ACCEPTED SMS:",
            phone,
            "| MESSAGE ID:",
            message_id,
        )

        # ---------------------------------------------
        # SETTLE SCHOOL WALLET
        # ---------------------------------------------

        try:

            success, message, ledger = (
                settle_sms_wallet_reservation(
                    sms_log.reference
                )
            )

            if not success:
                raise ValidationError(message)

            sms_log.credits_charged = credits_required

            sms_log.save(
                update_fields=[
                    "credits_charged",
                    "updated_at",
                ]
            )

            print("SCHOOL SMS WALLET SETTLED:", message)

        except Exception as exc:

            # Provider accepted SMS.
            # Do not release provider reservation.
            # Log the billing issue for reconciliation.

            sms_log.failure_reason = (
                f"Ruach accepted SMS but school wallet settlement "
                f"needs reconciliation: {exc}"
            )

            sms_log.save(
                update_fields=[
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("SCHOOL WALLET SETTLEMENT ERROR:", exc)

        # ---------------------------------------------
        # SETTLE CENTRAL RUACH PROVIDER WALLET
        # ---------------------------------------------

        try:

            settle_ruach_sms_cost(
                amount=provider_cost,
                reference=sms_log.reference,
                school=school,
                sms_recipient_log_id=sms_log.id,
            )

            print(
                "RUACH PROVIDER WALLET SETTLED:",
                provider_cost,
            )

        except Exception as exc:

            # Ruach accepted SMS.
            # Provider cost remains reserved pending reconciliation.

            sms_log.failure_reason = (
                f"Ruach accepted SMS but provider wallet settlement "
                f"needs reconciliation: {exc}"
            )

            sms_log.save(
                update_fields=[
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("PROVIDER WALLET SETTLEMENT ERROR:", exc)

    print("✅ PROCESS ANNOUNCEMENT COMPLETED:", announcement.id)
