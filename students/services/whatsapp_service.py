
import re
import logging
import requests
import json
from django.utils import timezone
from students.models import MessageLog

from students.models import GlobalCommunicationSetting


logger = logging.getLogger(__name__)

GRAPH_API_VERSION = "v22.0"


def format_phone(phone):
    """
    Converts Nigerian numbers into WhatsApp international format.
    """

    phone = re.sub(r"\D", "", str(phone or ""))

    if phone.startswith("234"):
        return phone

    if phone.startswith("0"):
        return "234" + phone[1:]

    return phone


def _get_config():

    comm = GlobalCommunicationSetting.objects.filter(
        is_active=True
    ).first()

    if not comm:
        return None, "Global WhatsApp configuration not found"

    if not comm.whatsapp_enabled:
        return None, "WhatsApp messaging is disabled"

    if not comm.whatsapp_token:
        return None, "WhatsApp token missing"

    if not comm.whatsapp_phone_id:
        return None, "WhatsApp Phone Number ID missing"

    return comm, None


def send_whatsapp_message(
    phone,
    *,
    message=None,
    template_name=None,
    template_parameters=None,
    language="en",
):
    """
    Sends WhatsApp template or text messages.

    Returns:
        (True, response_dict) when Meta accepts the request.
        (False, error_dict) when the request fails.

    IMPORTANT:
    True means accepted by Meta, NOT delivered.
    """

    comm, error = _get_config()

    if error:
        return False, {"error": error}

    phone = format_phone(phone)

    # Basic Nigerian international number validation.
    if not phone or not re.fullmatch(r"234\d{10}", phone):
        return False, {
            "error": "Invalid Nigerian WhatsApp phone number",
            "phone": phone,
        }

    if not template_name and not message:
        return False, {
            "error": "A message or template name is required"
        }

    url = (
        f"https://graph.facebook.com/"
        f"{GRAPH_API_VERSION}/"
        f"{comm.whatsapp_phone_id}/messages"
    )

    headers = {
        "Authorization": f"Bearer {comm.whatsapp_token}",
        "Content-Type": "application/json",
    }

    # -----------------------------
    # TEMPLATE MESSAGE
    # -----------------------------

    if template_name:

        parameters = []

        for value in template_parameters or []:
            parameters.append({
                "type": "text",
                "text": str(value),
            })

        payload = {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {
                    "code": language
                },
                "components": [
                    {
                        "type": "body",
                        "parameters": parameters
                    }
                ]
            }
        }

    # -----------------------------
    # NORMAL TEXT MESSAGE
    # -----------------------------

    else:

        payload = {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "text",
            "text": {
                "body": str(message)
            }
        }

    # -----------------------------
    # SEND REQUEST
    # -----------------------------

    try:

        response = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=20
        )

        try:
            response_data = response.json()
        except ValueError:
            response_data = {
                "error": response.text
            }

        logger.info(
            "WhatsApp API response: HTTP %s, recipient %s",
            response.status_code,
            phone
        )

        if response.ok:

            messages = response_data.get("messages", [])

            message_id = (
                messages[0].get("id")
                if messages
                else None
            )

            if not message_id:
                return False, {
                    "error": "Meta returned success without a message ID",
                    "response": response_data,
                }

            return True, response_data

        logger.error(
            "WhatsApp API rejected message. HTTP %s: %s",
            response.status_code,
            response_data
        )

        return False, response_data

    except requests.exceptions.Timeout:

        logger.exception(
            "WhatsApp API request timed out for %s",
            phone
        )

        return False, {
            "error": "WhatsApp API request timed out",
            "outcome": "unknown"
        }

    except requests.exceptions.RequestException as e:

        logger.exception(
            "WhatsApp API connection error for %s",
            phone
        )

        return False, {
            "error": str(e),
            "outcome": "unknown"
        }

    except Exception as e:

        logger.exception(
            "Unexpected WhatsApp sending error"
        )

        return False, {
            "error": str(e)
        }


def send_whatsapp_logged(
    *,
    school,
    announcement,
    recipient,
    phone,
    message=None,
    template_name=None,
    template_parameters=None,
    language="en",
):
    """
    Send WhatsApp message and record its delivery information.
    """

    log = MessageLog.objects.create(
        school=school,
        announcement=announcement,
        recipient=str(recipient),
        channel="whatsapp",
        status="pending",
    )

    success, result = send_whatsapp_message(
        phone=phone,
        message=message,
        template_name=template_name,
        template_parameters=template_parameters,
        language=language,
    )

    if not isinstance(result, dict):
        result = {"response": str(result)}

    messages = result.get("messages", [])
    message_id = (
        messages[0].get("id")
        if messages and isinstance(messages[0], dict)
        else None
    )

    if success and message_id:
        log.whatsapp_message_id = message_id
        log.status = "accepted"
    else:
        log.status = "failed"
        log.failed_at = timezone.now()

    log.response = json.dumps(
        result,
        ensure_ascii=False,
        default=str,
    )

    log.status_updated_at = timezone.now()

    log.save()

    return success, result, log