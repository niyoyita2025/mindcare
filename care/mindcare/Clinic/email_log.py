"""The single send path for site email, with an automatic log entry for every attempt.

Sign-up codes, password-reset codes and the administrator's test email all go through
`send_logged_email`, so Email management shows one complete history. The log stores
the purpose, recipient, subject and outcome only. It never stores the message body,
so verification codes are never written to it.
"""
import logging

from django.db import DatabaseError

from .models import EmailLog

logger = logging.getLogger(__name__)


def send_logged_email(message, *, purpose):
    """Send an EmailMessage and record the attempt. Return True only when the provider accepts it.

    Provider, network and timeout failures are caught here and reported as False, so
    callers decide what a failure means for the user. Only the exception class name is
    logged, because provider error text can echo the recipient address.
    """
    recipient = ', '.join(message.to)[:254]
    subject = (message.subject or '')[:200]
    try:
        accepted = bool(message.send(fail_silently=False))
        detail = '' if accepted else 'The mail provider did not accept the message.'
    except Exception as exc:
        accepted = False
        detail = f'Provider error ({type(exc).__name__}).'
    if not accepted:
        logger.warning('Email (%s) was not accepted by the mail provider: %s', purpose, detail)
    try:
        EmailLog.objects.create(
            purpose=purpose[:60],
            recipient=recipient,
            subject=subject,
            status='sent' if accepted else 'failed',
            detail=detail[:200],
        )
    except DatabaseError:
        logger.warning('An email log entry for (%s) could not be saved.', purpose)
    return accepted
