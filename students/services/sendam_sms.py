
import requests

from django.conf import settings


SENDAM_SMS_ENDPOINT = "https://sendam.africa/api/sms/send"


class SendamSMSException(Exception):
    """Base exception for Sendam SMS errors."""


class SendamSMSRejected(SendamSMSException):
    """Sendam rejected the request."""


class SendamSMSUncertain(SendamSMSException):
    """Request outcome could not be confirmed."""


def send_sendam_sms(
    recipient,
    message,
    sender_id,
    reference,
    message_type="promotional",
):
    api_key = getattr(settings, "SENDAM_API_KEY", "")
    enabled = getattr(settings, "SENDAM_SMS_ENABLED", False)

    if not enabled:
        raise SendamSMSRejected(
            "Sendam SMS integration is disabled."
        )

    if not api_key:
        raise SendamSMSRejected(
            "Sendam API key is missing."
        )

    recipient = str(recipient).strip()
    message = str(message).strip()
    sender_id = str(sender_id).strip()
    reference = str(reference).strip()

    if not recipient.startswith("+"):
        raise SendamSMSRejected(
            "Recipient must be in international E.164 format."
        )

    if not message:
        raise SendamSMSRejected("SMS message is empty.")

    if not sender_id:
        raise SendamSMSRejected("Sender ID is required.")

    if not 8 <= len(reference) <= 100:
        raise SendamSMSRejected(
            "Idempotency reference must be 8 to 100 characters."
        )

    if message_type not in {
        "otp",
        "transactional",
        "promotional",
    }:
        raise SendamSMSRejected(
            "Invalid Sendam message type."
        )

    payload = {
        "type": message_type,
        "senderId": sender_id,
        "body": message,
        "recipients": [
            {
                "e164": recipient,
                "country": "NG",
            }
        ],
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Idempotency-Key": reference,
    }

    try:
        response = requests.post(
            SENDAM_SMS_ENDPOINT,
            json=payload,
            headers=headers,
            timeout=(10, 30),
        )

    except requests.RequestException as exc:
        raise SendamSMSUncertain(
            f"Sendam request outcome is uncertain: {exc}"
        ) from exc

    try:
        data = response.json()
    except ValueError:
        if response.status_code >= 500:
            raise SendamSMSUncertain(
                f"Sendam server error HTTP {response.status_code}."
            )

        raise SendamSMSRejected(
            f"Sendam returned HTTP {response.status_code} "
            "with an invalid response."
        )

    if response.status_code >= 500:
        raise SendamSMSUncertain(
            f"Sendam server error HTTP {response.status_code}: {data}"
        )

    if response.status_code >= 400:
        raise SendamSMSRejected(
            f"Sendam rejected request HTTP "
            f"{response.status_code}: {data}"
        )

    if response.status_code == 202:
        return {
            "accepted": False,
            "held_for_review": True,
            "response": data,
        }

    messages = data.get("messages", [])

    if not messages:
        raise SendamSMSUncertain(
            f"Sendam returned no message records: {data}"
        )

    result = messages[0]

    return {
        "accepted": result.get("acceptedCount", 0) > 0,
        "message_id": result.get("messageId"),
        "provider_message_id": result.get(
            "providerMessageId"
        ),
        "accepted_count": result.get("acceptedCount", 0),
        "rejected_count": result.get("rejectedCount", 0),
        "test_mode": data.get("test_mode", False),
        "response": data,
    }
