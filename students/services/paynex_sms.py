
import requests

from django.conf import settings


PAYNEX_SMS_ENDPOINT = "https://paynex.org/api/sms/send"
PAYNEX_BALANCE_ENDPOINT = "https://paynex.org/api/balance"


class PaynexSMSException(Exception):
    """Base exception for Paynex SMS errors."""


class PaynexSMSRejected(PaynexSMSException):
    """Paynex rejected the SMS request."""


class PaynexSMSUncertain(PaynexSMSException):
    """The SMS request outcome could not be confirmed."""


def _get_headers():
    api_token = getattr(settings, "PAYNEX_API_TOKEN", "")

    if not api_token:
        raise PaynexSMSRejected(
            "Paynex API token is missing."
        )

    return {
        "Authorization": f"Bearer {api_token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def get_paynex_balance():
    """Retrieve Paynex wallet balances without sending SMS."""

    try:
        response = requests.get(
            PAYNEX_BALANCE_ENDPOINT,
            headers=_get_headers(),
            timeout=(10, 30),
        )
    except requests.RequestException as exc:
        raise PaynexSMSUncertain(
            f"Paynex balance request failed: {exc}"
        ) from exc

    try:
        result = response.json()
    except ValueError as exc:
        raise PaynexSMSUncertain(
            "Paynex returned an invalid balance response."
        ) from exc

    if response.status_code >= 500:
        raise PaynexSMSUncertain(
            f"Paynex server error: HTTP {response.status_code}"
        )

    if response.status_code >= 400 or not result.get("status"):
        raise PaynexSMSRejected(
            f"Paynex balance request rejected: {result}"
        )

    return result.get("data", {})


def send_paynex_sms(
    recipient,
    message,
    sender_id,
    reference=None,
):
    """
    Send one SMS recipient per request.

    Paynex does not document an idempotency-key parameter.
    The local reference is retained for TECHCENTER logging.
    """

    enabled = getattr(
        settings,
        "PAYNEX_SMS_ENABLED",
        False,
    )

    if not enabled:
        raise PaynexSMSRejected(
            "Paynex SMS integration is disabled."
        )

    recipient = str(recipient).strip()
    message = str(message).strip()
    sender_id = str(sender_id).strip()

    if not recipient:
        raise PaynexSMSRejected(
            "SMS recipient is required."
        )

    if not recipient.replace("+", "").isdigit():
        raise PaynexSMSRejected(
            "Invalid SMS recipient phone number."
        )

    if not message:
        raise PaynexSMSRejected(
            "SMS message is empty."
        )

    if len(message) > 1000:
        raise PaynexSMSRejected(
            "Paynex SMS message cannot exceed 1000 characters."
        )

    if not sender_id:
        raise PaynexSMSRejected(
            "Sender ID is required."
        )

    if len(sender_id) > 11:
        raise PaynexSMSRejected(
            "Paynex Sender ID cannot exceed 11 characters."
        )

    payload = {
        "sender_id": sender_id,
        "recipients": recipient,
        "message": message,
    }

    route_id = getattr(
        settings,
        "PAYNEX_SMS_ROUTE_ID",
        None,
    )

    if route_id is not None:
        payload["route_id"] = int(route_id)

    try:
        response = requests.post(
            PAYNEX_SMS_ENDPOINT,
            json=payload,
            headers=_get_headers(),
            timeout=(10, 30),
        )

    except requests.RequestException as exc:
        raise PaynexSMSUncertain(
            f"Paynex request outcome is uncertain: {exc}"
        ) from exc

    try:
        data = response.json()
    except ValueError:
        if response.status_code >= 500:
            raise PaynexSMSUncertain(
                f"Paynex server error HTTP {response.status_code}."
            )

        raise PaynexSMSUncertain(
            "Paynex returned an invalid SMS response. "
            "Check the provider history before retrying."
        )

    if response.status_code >= 500:
        raise PaynexSMSUncertain(
            f"Paynex server error HTTP "
            f"{response.status_code}: {data}"
        )

    if response.status_code >= 400:
        raise PaynexSMSRejected(
            f"Paynex rejected SMS request HTTP "
            f"{response.status_code}: {data}"
        )

    if not data.get("status"):
        raise PaynexSMSRejected(
            f"Paynex rejected SMS request: {data}"
        )

    result = data.get("data") or {}

    provider_reference = result.get("reference")

    if not provider_reference:
        raise PaynexSMSUncertain(
            "Paynex accepted a response without a reference. "
            "Check provider history before retrying."
        )

    return {
        "accepted": result.get("status") in {
            "pending",
            "processing",
            "scheduled",
            "completed",
            "partially_completed",
        },
        "message_id": result.get("request_id"),
        "provider_message_id": provider_reference,
        "reference": provider_reference,
        "cost": result.get("cost"),
        "recipients_count": result.get("recipients_count"),
        "status": result.get("status"),
        "response": data,
    }


def reconcile_paynex_sms(log):
    """
    Reconcile one TECHCENTER SMSRecipientLog against Paynex delivery
    status and settle, release, or refund the school's SMS wallet.
    """

    from django.utils import timezone

    from finance.models import SMSWalletReservation
    from students.services.sms_billing import (
        settle_sms_wallet_reservation,
        release_sms_wallet_reservation,
        refund_sms_wallet_reservation,
    )

    provider_reference = getattr(
        log,
        "provider_message_id",
        None,
    )

    if not provider_reference:
        return False, "Paynex provider reference is missing."

    if log.status == "delivered":
        return True, "SMS has already been confirmed as delivered."

    try:
        response = requests.get(
            f"https://paynex.org/api/sms/status/{provider_reference}",
            headers=_get_headers(),
            timeout=(10, 30),
        )
    except requests.RequestException as exc:
        return False, f"Could not contact Paynex: {exc}"

    if response.status_code >= 500:
        return False, f"Paynex server error: HTTP {response.status_code}."

    try:
        result = response.json()
    except ValueError:
        return False, "Paynex returned an invalid status response."

    if response.status_code >= 400 or not result.get("status"):
        return False, f"Paynex status request failed: {result}"

    data = result.get("data") or {}

    if data.get("total_recipients") not in (None, 1):
        return False, (
            "Unexpected recipient count returned by Paynex. "
            "Manual review is required."
        )

    statistics = data.get("delivery_statistics") or []

    delivered_confirmed = False
    failed_confirmed = False

    for item in statistics:
        delivery_status = str(item.get("status", "")).lower()
        count = int(item.get("count") or 0)

        if count <= 0:
            continue

        if delivery_status == "delivered":
            delivered_confirmed = True

        elif delivery_status in {
            "failed",
            "undelivered",
            "rejected",
        }:
            failed_confirmed = True

    pending_count = int(data.get("pending_count") or 0)

    if delivered_confirmed and failed_confirmed:
        return False, (
            "Paynex returned conflicting delivery statistics. "
            "Manual review is required."
        )

    if not delivered_confirmed and failed_confirmed and pending_count > 0:
        return False, (
            "Paynex reports mixed delivery results. "
            "Waiting for final delivery confirmation."
        )

    if delivered_confirmed:

        if log.credits_charged == 0:
            settled, settlement_message, ledger = (
                settle_sms_wallet_reservation(log.reference)
            )

            if not settled:
                return False, (
                    "Delivery confirmed, but school wallet settlement "
                    f"failed: {settlement_message}"
                )

            log.credits_charged = log.credits_required

        log.status = "delivered"
        log.delivered_at = timezone.now()
        log.failure_reason = ""

        log.save(
            update_fields=[
                "status",
                "delivered_at",
                "credits_charged",
                "failure_reason",
                "updated_at",
            ]
        )

        return True, "SMS delivery confirmed by Paynex."

    if failed_confirmed:

        reservation = SMSWalletReservation.objects.filter(
            reference=log.reference
        ).first()

        if not reservation:
            return False, "School wallet reservation was not found."

        if reservation.status == "charged":

            refund_success, refund_message, refund_transaction = (
                refund_sms_wallet_reservation(log.reference)
            )

            if not refund_success:
                return False, (
                    "Paynex confirmed failure, but school wallet refund "
                    f"failed: {refund_message}"
                )

            log.credits_charged = 0

        elif reservation.status == "reserved":

            released, release_message = (
                release_sms_wallet_reservation(log.reference)
            )

            if not released:
                return False, (
                    "Could not release school wallet reservation: "
                    f"{release_message}"
                )

        elif reservation.status == "released":
            pass

        else:
            return False, (
                f"Unexpected reservation status: {reservation.status}"
            )

        log.status = "failed"
        log.failure_reason = (
            "Paynex confirmed SMS delivery failure. "
            "School wallet reservation refunded or released."
        )

        log.save(
            update_fields=[
                "status",
                "credits_charged",
                "failure_reason",
                "updated_at",
            ]
        )

        return True, "SMS failure confirmed and school wallet reconciled."

    return False, (
        "Paynex has not confirmed final delivery or failure. "
        "The school wallet has not been changed."
    )


