import re


def normalize_email(email):
    if not email:
        return ""

    return email.strip().lower()


def normalize_phone(phone):
    """
    Normalize Nigerian phone numbers for provider submission.

    Examples:
    08012345678   -> 2348012345678
    +2348012345678 -> 2348012345678
    2348012345678 -> 2348012345678

    Returns empty string for invalid numbers.
    """

    if not phone:
        return ""

    digits = re.sub(r"\D", "", str(phone))

    if digits.startswith("0") and len(digits) == 11:
        digits = "234" + digits[1:]

    elif digits.startswith("234") and len(digits) == 13:
        pass

    elif len(digits) == 10:
        digits = "234" + digits

    if not 12 <= len(digits) <= 15:
        return ""

    return digits