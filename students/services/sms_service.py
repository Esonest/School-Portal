import re
import logging

from django.utils import timezone

from students.models import MessageLog

logger = logging.getLogger(__name__)


def format_sms_phone(phone):
    """
    Convert Nigerian mobile numbers to international format.
    """

    phone = re.sub(r"\D", "", str(phone or ""))

    if phone.startswith("234"):
        formatted = phone
    elif phone.startswith("0"):
        formatted = "234" + phone[1:]
    else:
        formatted = phone

    if not re.fullmatch(r"234\d{10}", formatted):
        return None

    return formatted


def prepare_sms_log(
    *,
    school,
    announcement,
    recipient,
    phone,
):
    """
    Validate recipient and create a pending SMS log.

    Does not send an SMS or deduct wallet funds.
    """

    formatted_phone = format_sms_phone(phone)

    if not formatted_phone:
        return False, "Invalid Nigerian mobile number.", None

    log = MessageLog.objects.create(
        school=school,
        announcement=announcement,
        recipient=str(recipient),
        channel="sms",
        status="pending",
    )

    return True, formatted_phone, log