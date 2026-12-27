
import requests

from django.conf import settings


RUACH_BASE_URL = "https://app.notify.ng"
RUACH_SEND_SMS_ENDPOINT = f"{RUACH_BASE_URL}/api/v2/SendSMS"


class RuachSMSException(Exception):
    """Base Ruach SMS exception."""
    pass


class RuachSMSRejected(RuachSMSException):
    """Ruach explicitly rejected the SMS."""
    pass


class RuachSMSUncertain(RuachSMSException):
    """We cannot establish whether Ruach accepted the SMS."""
    pass


def send_ruach_sms(phone, message, sender_id):
    """
    Submit one SMS through Ruach.

    Returns:
        {
            "accepted": True,
            "message_id": "...",
            "mobile_number": "...",
            "provider_response": {...}
        }

    Explicit provider rejection raises RuachSMSRejected.
    Uncertain outcomes raise RuachSMSUncertain.

    This function submits SMS only. It does not debit school
    wallets or the central Ruach provider wallet.
    """

    api_key = getattr(settings, "RUACH_SMS_API_KEY", "")
    client_id = getattr(settings, "RUACH_SMS_CLIENT_ID", "")

    if not api_key or not client_id:
        raise RuachSMSRejected(
            "Ruach SMS API credentials are not configured."
        )

    if not sender_id:
        raise RuachSMSRejected(
            "Ruach SMS sender ID is missing."
        )

    if not phone or not message:
        raise RuachSMSRejected(
            "Recipient phone and message are required."
        )

    phone = str(phone).strip()
    message = str(message).strip()
    sender_id = str(sender_id).strip()

    if not phone or not message or not sender_id:
        raise RuachSMSRejected(
            "Recipient phone, message, and sender ID are required."
        )

    payload = {
        "ApiKey": api_key,
        "ClientId": client_id,
        "SenderId": sender_id,
        "Message": message,
        "MobileNumbers": phone,
    }

    try:
        response = requests.post(
            RUACH_SEND_SMS_ENDPOINT,
            json=payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=(10, 30),
        )

    except requests.RequestException as exc:
        raise RuachSMSUncertain(
            f"Ruach connection outcome is uncertain: {exc}"
        ) from exc

    # Server errors may occur after the provider has processed
    # the request. Do not assume the SMS was rejected.
    if response.status_code >= 500:
        raise RuachSMSUncertain(
            f"Ruach server error HTTP {response.status_code}. "
            "The SMS submission outcome is uncertain."
        )

    if response.status_code >= 400:
        raise RuachSMSRejected(
            f"Ruach HTTP error {response.status_code}: "
            f"{response.text[:500]}"
        )

    try:
        result = response.json()

    except ValueError as exc:
        raise RuachSMSUncertain(
            "Ruach returned a response that could not be interpreted."
        ) from exc

    if not isinstance(result, dict):
        raise RuachSMSUncertain(
            "Ruach returned an unexpected response format."
        )

    error_code = result.get("ErrorCode")

    if error_code is None:
        raise RuachSMSUncertain(
            "Ruach response did not contain ErrorCode."
        )

    try:
        error_code = int(error_code)

    except (TypeError, ValueError) as exc:
        raise RuachSMSUncertain(
            "Ruach returned an invalid ErrorCode."
        ) from exc

    if error_code != 0:
        description = result.get(
            "ErrorDescription",
            "Ruach rejected the SMS.",
        )

        raise RuachSMSRejected(
            f"Ruach rejected SMS ({error_code}): {description}"
        )

    data = result.get("Data")

    if not isinstance(data, list) or not data:
        raise RuachSMSUncertain(
            "Ruach reported success but returned no message record."
        )

    message_record = data[0]

    if not isinstance(message_record, dict):
        raise RuachSMSUncertain(
            "Ruach returned an invalid message record."
        )

    message_id = message_record.get("MessageId")
    mobile_number = message_record.get("MobileNumber")

    if not message_id:
        raise RuachSMSUncertain(
            "Ruach reported success but did not return a MessageId."
        )

    return {
        "accepted": True,
        "message_id": str(message_id),
        "mobile_number": mobile_number or phone,
        "provider_response": result,
    }
