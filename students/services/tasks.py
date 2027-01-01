
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from .recipient_utils import normalize_email, normalize_phone

from students.models import (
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

from .paynex_sms import (
    send_paynex_sms,
    PaynexSMSRejected,
    PaynexSMSUncertain,
)


def process_announcement(announcement):

    print("PROCESS ANNOUNCEMENT STARTED:", announcement.id)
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

        # =====================================================
        # SMS — PAYNEX
        # =====================================================

        if "sms" not in announcement.send_channels:
            continue

        if not school.sms_enabled:
            print("SMS SKIPPED: School SMS disabled.")
            continue

        if not school.sms_sender_id:
            print("SMS SKIPPED: Missing school Sender ID.")
            continue

        if not school.sms_sender_id_approved:
            print("SMS SKIPPED: Sender ID not approved.")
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

        if not getattr(settings, "PAYNEX_SMS_ENABLED", False):
            print("SMS SKIPPED: Paynex integration disabled.")
            continue

        # -----------------------------------------------------
        # CALCULATE SCHOOL SMS COST
        # -----------------------------------------------------

        segments, school_cost = calculate_sms_cost(
            announcement.message
        )

        if segments <= 0:
            print("SMS SKIPPED: Empty message.")
            continue

        credits_required = segments * 28

        # -----------------------------------------------------
        # CREATE RECIPIENT LOG
        # -----------------------------------------------------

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

        if not created:

            print(
                "SMS SKIPPED: Existing recipient log:",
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
            "| REFERENCE:",
            sms_log.reference,
        )

        # -----------------------------------------------------
        # RESERVE SCHOOL WALLET
        # -----------------------------------------------------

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

            print("SCHOOL WALLET RESERVATION FAILED:", school_message)
            continue

        # -----------------------------------------------------
        # SUBMIT TO PAYNEX
        # -----------------------------------------------------

        try:

            result = send_paynex_sms(
                recipient=phone,
                message=announcement.message,
                sender_id=school.sms_sender_id,
                reference=sms_log.reference,
            )

        except PaynexSMSRejected as exc:

            release_sms_wallet_reservation(
                sms_log.reference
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

            print("PAYNEX REJECTED:", exc)
            continue

        except PaynexSMSUncertain as exc:

            # Retain reservation. Do not automatically resend.

            sms_log.status = "pending"
            sms_log.failure_reason = (
                f"Paynex submission outcome uncertain: {exc}"
            )

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("PAYNEX OUTCOME UNCERTAIN:", exc)
            continue

        except Exception as exc:

            # Retain reservation because acceptance is unknown.

            sms_log.status = "pending"
            sms_log.failure_reason = (
                f"Unexpected Paynex submission error: {exc}"
            )

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("PAYNEX UNEXPECTED ERROR:", exc)
            continue

        # -----------------------------------------------------
        # VERIFY PROVIDER ACCEPTANCE
        # -----------------------------------------------------

        if not result.get("accepted"):

            sms_log.status = "pending"
            sms_log.failure_reason = (
                "Paynex acceptance was not confirmed. "
                "Manual reconciliation required."
            )

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("PAYNEX ACCEPTANCE UNCERTAIN:", result)
            continue

        # Use the SMS reference, e.g. SMS-36896.
        # The status endpoint requires this provider reference.

        provider_reference = result.get("provider_message_id")

        if not provider_reference:

            sms_log.status = "pending"
            sms_log.failure_reason = (
                "Paynex accepted the request but did not return "
                "a provider reference. Manual reconciliation required."
            )

            sms_log.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("PAYNEX REFERENCE MISSING:", result)
            continue

        sms_log.provider_message_id = str(provider_reference)
        sms_log.status = "submitted"
        sms_log.submitted_at = timezone.now()
        sms_log.failure_reason = ""

        sms_log.save(
            update_fields=[
                "provider_message_id",
                "status",
                "submitted_at",
                "failure_reason",
                "updated_at",
            ]
        )

        print(
            "PAYNEX ACCEPTED:",
            phone,
            "| PROVIDER REFERENCE:",
            provider_reference,
            "| COST:",
            result.get("cost"),
        )

        # -----------------------------------------------------
        # SETTLE SCHOOL WALLET
        # -----------------------------------------------------

        try:

            success, message, ledger = (
                settle_sms_wallet_reservation(
                    sms_log.reference
                )
            )

            if not success:
                raise ValidationError(message)

            sms_log.credits_charged = credits_required
            sms_log.failure_reason = ""

            sms_log.save(
                update_fields=[
                    "credits_charged",
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("SCHOOL SMS WALLET SETTLED:", message)

        except Exception as exc:

            # Provider accepted SMS. Keep submitted status.
            # Reconciliation will complete settlement.

            sms_log.failure_reason = (
                f"Paynex accepted SMS but school wallet "
                f"settlement requires reconciliation: {exc}"
            )

            sms_log.save(
                update_fields=[
                    "failure_reason",
                    "updated_at",
                ]
            )

            print("SCHOOL WALLET SETTLEMENT ERROR:", exc)

    print("PROCESS ANNOUNCEMENT COMPLETED:", announcement.id)


   