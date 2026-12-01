"""Email backend that sends through Brevo's transactional email API.

Brevo accepts a message with HTTP 201 and returns a messageId. This backend counts
a message as sent only after that acceptance, so callers never report success for
a message the provider rejected. Acceptance does not guarantee inbox delivery.

Configuration (environment variables, read in settings.py):
    BREVO_API_KEY        API key from Brevo (SMTP & API > API keys). Never commit it.
    DEFAULT_FROM_EMAIL   "MindCare Haven <address>". The address must be a sender
                         verified in Brevo.
    EMAIL_TIMEOUT        Seconds to wait for Brevo before reporting a failure.
"""
import json
import logging
from email.utils import parseaddr
from urllib import error, request

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)

BREVO_SEND_URL = 'https://api.brevo.com/v3/smtp/email'


class BrevoDeliveryError(Exception):
    """Brevo did not accept the message."""


class BrevoApiEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        if not email_messages:
            return 0
        api_key = getattr(settings, 'BREVO_API_KEY', '')
        if not api_key:
            if self.fail_silently:
                return 0
            raise BrevoDeliveryError('BREVO_API_KEY is not configured.')

        sent = 0
        for message in email_messages:
            try:
                self._send_one(message, api_key)
            except BrevoDeliveryError:
                if not self.fail_silently:
                    raise
            else:
                sent += 1
        return sent

    def _send_one(self, message, api_key):
        sender_name, sender_address = parseaddr(message.from_email or settings.DEFAULT_FROM_EMAIL)
        if not sender_address:
            raise BrevoDeliveryError('The sender address is missing or invalid.')
        recipients = [{'email': address} for address in message.recipients() if address]
        if not recipients:
            raise BrevoDeliveryError('The message has no recipients.')

        payload = {
            'sender': {'email': sender_address, 'name': sender_name or 'MindCare Haven'},
            'to': recipients,
            'subject': message.subject,
            'textContent': message.body,
        }
        html_parts = [content for content, mimetype in getattr(message, 'alternatives', []) if mimetype == 'text/html']
        if html_parts:
            payload['htmlContent'] = html_parts[0]

        http_request = request.Request(
            BREVO_SEND_URL,
            data=json.dumps(payload).encode('utf-8'),
            headers={
                'accept': 'application/json',
                'content-type': 'application/json',
                'api-key': api_key,
            },
            method='POST',
        )
        timeout = getattr(settings, 'EMAIL_TIMEOUT', 15)
        try:
            with request.urlopen(http_request, timeout=timeout) as response:
                status = response.status
        except error.HTTPError as exc:
            # The status code is enough for diagnosis. The body can echo recipients.
            logger.warning('Brevo rejected an email with HTTP %s.', exc.code)
            raise BrevoDeliveryError(f'Brevo rejected the message (HTTP {exc.code}).') from None
        except (error.URLError, TimeoutError, OSError):
            logger.warning('Brevo could not be reached while sending an email.')
            raise BrevoDeliveryError('Brevo could not be reached.') from None

        if status != 201:
            logger.warning('Brevo returned an unexpected status (HTTP %s).', status)
            raise BrevoDeliveryError(f'Unexpected Brevo status {status}.')
        return True
