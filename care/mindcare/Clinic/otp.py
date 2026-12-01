"""Shared rules for six-digit email verification codes.

Sign-up verification and password recovery both use these helpers so that the
lifetime, attempt limits, cooldowns and delivery handling stay identical. Each
purpose keeps its own storage (session state for sign-up, PasswordResetOTP for
recovery), so a code issued for one purpose can never be used for the other.

Security notes:
- Codes come from `secrets`, never from `random`.
- Only a salted hash of a code is stored; the plain code exists only in the email.
- Codes are never written to logs. Delivery failures log the exception class only,
  because provider error text can echo the recipient address.
"""
import logging
import re
import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

# A code is valid for exactly three minutes from the moment it is issued.
OTP_LIFETIME_SECONDS = 180
# Minimum wait between two codes issued for the same verification.
OTP_RESEND_COOLDOWN_SECONDS = 60
# Wrong entries allowed for one code before it is voided.
OTP_MAX_ATTEMPTS = 5
# Sign-up: how many times a pending registration may request another code.
OTP_MAX_RESENDS = 3
# Password recovery: codes that one account may be issued in a rolling hour.
OTP_MAX_ISSUES_PER_HOUR = 5

OTP_PATTERN = re.compile(r'^\d{6}$')
logger = logging.getLogger(__name__)


class OTPDeliveryError(Exception):
    """The mail provider did not accept the verification email."""


def generate_code():
    return f'{secrets.randbelow(1_000_000):06d}'


def format_clock(seconds):
    """Render whole seconds as mm:ss for the countdown shown before JavaScript runs."""
    seconds = max(0, int(seconds))
    return f'{seconds // 60:02d}:{seconds % 60:02d}'


def hash_code(code):
    return make_password(code)


def code_matches(code, code_hash):
    return bool(code_hash) and check_password(code, code_hash)


def code_from_post(data):
    """Return the entered digits from six separate boxes or a single `code` field."""
    if 'code' in data:
        raw = data.get('code', '')
    else:
        raw = ''.join(data.getlist('digit'))
    return re.sub(r'[\s-]', '', raw)


def is_well_formed(code):
    return bool(OTP_PATTERN.match(code))


def send_verification_email(*, recipient, purpose_label, code, clinic_name):
    """Send the code by email and return True only when the provider accepts it.

    Acceptance by the provider does not guarantee delivery to the recipient's
    inbox. Callers must word their messages accordingly.
    """
    context = {
        'code': code,
        'clinic_name': clinic_name,
        'purpose': purpose_label,
        'lifetime_minutes': OTP_LIFETIME_SECONDS // 60,
    }
    message = EmailMultiAlternatives(
        subject=f'{clinic_name}: your {purpose_label} code',
        body=render_to_string('Clinic/emails/otp_email.txt', context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
    )
    message.attach_alternative(render_to_string('Clinic/emails/otp_email.html', context), 'text/html')
    try:
        accepted = message.send(fail_silently=False)
    except Exception as exc:  # Provider, network or timeout failure.
        logger.warning('OTP email for %s was not accepted by the mail provider (%s).', purpose_label, type(exc).__name__)
        raise OTPDeliveryError from None
    if not accepted:
        logger.warning('OTP email for %s returned no acceptance from the mail provider.', purpose_label)
        raise OTPDeliveryError
    return True
