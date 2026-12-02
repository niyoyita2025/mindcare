"""Tests for six-digit email verification: sign-up, password recovery and the Brevo backend."""
import json
import re
from datetime import timedelta
from unittest.mock import MagicMock, patch
from urllib import error as urllib_error

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.mail import EmailMultiAlternatives
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .email_backends import BrevoApiEmailBackend, BrevoDeliveryError
from .models import PasswordResetOTP, WebsiteSettings
from .otp import OTP_LIFETIME_SECONDS, OTP_MAX_ATTEMPTS, format_clock

User = get_user_model()
FAST_PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
SIGNUP_EMAIL = 'otp.client@example.test'
FIRST_CODE = '123456'
SECOND_CODE = '654321'
WRONG_CODE = '111111'


def code_in_latest_email():
    return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)


def digits_of(code):
    """Six separate box values, as the browser submits them."""
    return list(code)


class PinnedCodeMixin:
    """Make the generated codes predictable so tests can reason about which code is valid."""

    def pin_codes(self, *codes):
        patcher = patch('Clinic.views.generate_code', side_effect=list(codes) + [codes[-1]] * 10)
        self.generate_code = patcher.start()
        self.addCleanup(patcher.stop)


@override_settings(PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class SignupOtpTests(PinnedCodeMixin, TestCase):
    def setUp(self):
        self.pin_codes(FIRST_CODE)

    def start_signup(self, email=SIGNUP_EMAIL):
        response = self.client.post(reverse('register'), {
            'full_name': 'Otp Client',
            'email': email,
            'password1': 'StrongPass123!Secure',
            'password2': 'StrongPass123!Secure',
            'policies_acknowledged': 'on',
        })
        self.assertRedirects(response, reverse('verify_signup_email'), fetch_redirect_response=False)

    def pending(self):
        return self.client.session['pending_signup']

    def edit_pending(self, **changes):
        session = self.client.session
        pending = session['pending_signup']
        pending.update(changes)
        session['pending_signup'] = pending
        session.save()

    def test_code_is_valid_for_exactly_three_minutes_and_sent_as_html_and_text(self):
        self.start_signup()
        pending = self.pending()
        self.assertEqual(round(pending['expires_at'] - pending['sent_at']), OTP_LIFETIME_SECONDS)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertTrue(message.subject.startswith(WebsiteSettings.current().clinic_name))
        self.assertIn('verification code', message.subject)
        self.assertEqual(message.to, [SIGNUP_EMAIL])
        html_bodies = [content for content, mimetype in message.alternatives if mimetype == 'text/html']
        self.assertEqual(len(html_bodies), 1)
        self.assertIn(FIRST_CODE, html_bodies[0])
        self.assertIn(FIRST_CODE, message.body)
        self.assertIn('3 minutes', message.body)
        # Only a salted hash is stored in the session, never the code itself.
        self.assertNotEqual(pending['code_hash'], FIRST_CODE)
        self.assertNotIn(FIRST_CODE, pending['code_hash'])

    def test_six_separate_boxes_verify_the_account(self):
        self.start_signup()
        response = self.client.post(reverse('verify_signup_email'), {'digit': digits_of(FIRST_CODE)})
        self.assertRedirects(response, reverse('dashboard'), fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(email=SIGNUP_EMAIL).exists())

    def test_expired_code_is_rejected_on_the_server_even_when_correct(self):
        self.start_signup()
        self.edit_pending(expires_at=timezone.now().timestamp() - 1)
        response = self.client.post(reverse('verify_signup_email'), {'digit': digits_of(FIRST_CODE)})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'OTP expired')
        self.assertFalse(User.objects.filter(email=SIGNUP_EMAIL).exists())
        self.assertEqual(self.pending()['code_hash'], '')

    def test_expired_page_shows_otp_expired_and_disables_entry(self):
        self.start_signup()
        self.edit_pending(expires_at=timezone.now().timestamp() - 1)
        response = self.client.get(reverse('verify_signup_email'))
        self.assertContains(response, 'OTP expired')
        self.assertContains(response, 'data-otp-submit disabled')

    def test_incorrect_codes_lock_the_registration_after_five_attempts(self):
        self.start_signup()
        for attempt in range(1, OTP_MAX_ATTEMPTS):
            response = self.client.post(reverse('verify_signup_email'), {'digit': digits_of(WRONG_CODE)})
            self.assertContains(response, f'{OTP_MAX_ATTEMPTS - attempt} attempts left')
        self.client.post(reverse('verify_signup_email'), {'digit': digits_of(WRONG_CODE)})
        locked = self.client.post(reverse('verify_signup_email'), {'digit': digits_of(FIRST_CODE)})
        self.assertContains(locked, 'Too many incorrect attempts')
        self.assertFalse(User.objects.filter(email=SIGNUP_EMAIL).exists())

    def test_resend_within_cooldown_is_refused_and_sends_nothing(self):
        self.start_signup()
        response = self.client.post(reverse('verify_signup_email'), {'action': 'resend'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please wait')
        self.assertEqual(len(mail.outbox), 1)

    def test_new_code_replaces_the_previous_one(self):
        self.pin_codes(FIRST_CODE, SECOND_CODE)
        self.start_signup()
        self.edit_pending(sent_at=timezone.now().timestamp() - 120)
        self.client.post(reverse('verify_signup_email'), {'action': 'resend'})
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn(SECOND_CODE, mail.outbox[-1].body)
        stale = self.client.post(reverse('verify_signup_email'), {'digit': digits_of(FIRST_CODE)})
        self.assertEqual(stale.status_code, 200)
        self.assertFalse(User.objects.filter(email=SIGNUP_EMAIL).exists())
        current = self.client.post(reverse('verify_signup_email'), {'digit': digits_of(SECOND_CODE)})
        self.assertRedirects(current, reverse('dashboard'), fetch_redirect_response=False)

    def test_resends_are_limited(self):
        self.start_signup()
        for _ in range(3):
            self.edit_pending(sent_at=timezone.now().timestamp() - 120)
            self.client.post(reverse('verify_signup_email'), {'action': 'resend'})
        self.edit_pending(sent_at=timezone.now().timestamp() - 120)
        response = self.client.post(reverse('verify_signup_email'), {'action': 'resend'})
        self.assertContains(response, 'maximum number of codes')
        self.assertEqual(len(mail.outbox), 4)

    def test_provider_refusal_is_reported_and_no_code_is_logged(self):
        with patch('Clinic.otp.EmailMultiAlternatives.send', side_effect=OSError('smtp refused')):
            with self.assertLogs('Clinic.email_log', level='WARNING') as logs:
                response = self.client.post(reverse('register'), {
                    'full_name': 'Otp Client',
                    'email': SIGNUP_EMAIL,
                    'password1': 'StrongPass123!Secure',
                    'password2': 'StrongPass123!Secure',
                    'policies_acknowledged': 'on',
                })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'We could not send a verification code')
        self.assertNotRegex(' '.join(logs.output), r'\d{6}')
        self.assertNotIn(SIGNUP_EMAIL, ' '.join(logs.output))


@override_settings(PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class PasswordResetOtpTests(PinnedCodeMixin, TestCase):
    def setUp(self):
        self.pin_codes(FIRST_CODE)
        self.user = User.objects.create_user(
            username='reset-client', email='reset@example.test', password='StrongPass123!'
        )

    def request_code(self, email=None):
        self.client.post(reverse('password_reset'), {'email': email or self.user.email})

    def latest_otp(self):
        return PasswordResetOTP.objects.filter(user=self.user).order_by('-created_at', '-pk').first()

    def test_reset_code_expires_three_minutes_after_issue(self):
        self.request_code()
        otp = self.latest_otp()
        self.assertEqual(round((otp.expires_at - otp.created_at).total_seconds()), OTP_LIFETIME_SECONDS)
        self.assertIn(FIRST_CODE, mail.outbox[0].body)

    def test_expired_reset_code_is_refused_by_the_server(self):
        self.request_code()
        PasswordResetOTP.objects.filter(user=self.user).update(expires_at=timezone.now() - timedelta(seconds=1))
        response = self.client.post(reverse('password_reset_verify'), {'digit': digits_of(FIRST_CODE)})
        self.assertContains(response, 'OTP expired')
        self.assertNotIn('password_reset_verified_user_id', self.client.session)

    def test_new_reset_code_invalidates_the_previous_one(self):
        self.pin_codes(FIRST_CODE, SECOND_CODE)
        self.request_code()
        first_otp = self.latest_otp()
        PasswordResetOTP.objects.filter(user=self.user).update(created_at=timezone.now() - timedelta(minutes=2))
        self.request_code()
        self.assertEqual(len(mail.outbox), 2)
        first_otp.refresh_from_db()
        self.assertIsNotNone(first_otp.consumed_at)
        stale = self.client.post(reverse('password_reset_verify'), {'digit': digits_of(FIRST_CODE)})
        self.assertEqual(stale.status_code, 200)
        self.assertNotIn('password_reset_verified_user_id', self.client.session)

    def test_six_separate_boxes_reach_the_new_password_step(self):
        self.request_code()
        response = self.client.post(reverse('password_reset_verify'), {'digit': digits_of(FIRST_CODE)})
        self.assertRedirects(response, reverse('password_reset_new_password'), fetch_redirect_response=False)

    def test_unknown_email_gets_the_same_response_and_no_email(self):
        known = self.client.post(reverse('password_reset'), {'email': self.user.email})
        unknown = self.client.post(reverse('password_reset'), {'email': 'nobody@example.test'})
        self.assertRedirects(known, reverse('password_reset_verify'), fetch_redirect_response=False)
        self.assertRedirects(unknown, reverse('password_reset_verify'), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        self.assertFalse(PasswordResetOTP.objects.filter(user__email='nobody@example.test').exists())

    def test_resend_inside_cooldown_does_not_send_another_email(self):
        self.request_code()
        self.client.post(reverse('password_reset_verify'), {'action': 'resend'})
        self.assertEqual(len(mail.outbox), 1)

    def test_wrong_codes_are_limited_then_the_code_is_voided(self):
        self.request_code()
        for _ in range(OTP_MAX_ATTEMPTS):
            self.client.post(reverse('password_reset_verify'), {'digit': digits_of(WRONG_CODE)})
        locked = self.client.post(reverse('password_reset_verify'), {'digit': digits_of(FIRST_CODE)})
        # The lockout uses the same wording as a wrong code, so it does not reveal the account state.
        self.assertContains(locked, 'That code is not valid')
        self.assertNotContains(locked, 'Too many')
        self.assertIsNotNone(self.latest_otp().consumed_at)
        self.assertNotIn('password_reset_verified_user_id', self.client.session)

    def test_verify_page_without_a_requested_code_sends_the_visitor_to_request_one(self):
        response = self.client.get(reverse('password_reset_verify'))
        self.assertRedirects(response, reverse('password_reset'), fetch_redirect_response=False)

    def test_known_and_unknown_emails_get_the_same_verify_page(self):
        self.request_code()
        known = self.client.get(reverse('password_reset_verify'))
        self.client.post(reverse('password_reset'), {'email': 'nobody@example.test'})
        unknown = self.client.get(reverse('password_reset_verify'))
        for response in (known, unknown):
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'data-otp-timer')
            self.assertContains(response, 'data-otp-submit>')
        self.assertEqual(
            known.context['otp_status'], unknown.context['otp_status'],
        )

    def test_unknown_email_wrong_code_gets_the_generic_message(self):
        self.client.post(reverse('password_reset'), {'email': 'nobody@example.test'})
        response = self.client.post(reverse('password_reset_verify'), {'digit': digits_of(FIRST_CODE)})
        self.assertContains(response, 'That code is not valid')
        self.assertNotContains(response, 'Too many')


class OtpHelperTests(TestCase):
    def test_clock_formats_three_minutes_as_zero_three_zero_zero(self):
        self.assertEqual(format_clock(180), '03:00')
        self.assertEqual(format_clock(59), '00:59')
        self.assertEqual(format_clock(-4), '00:00')


class BrevoApiBackendTests(TestCase):
    def build_message(self):
        message = EmailMultiAlternatives(
            subject='MindCare Haven: your email verification code',
            body='Your code is 123456.',
            from_email='MindCare Haven <verified@example.test>',
            to=['client@example.test'],
        )
        message.attach_alternative('<p>Your code is <strong>123456</strong>.</p>', 'text/html')
        return message

    @override_settings(BREVO_API_KEY='test-brevo-key')
    def test_accepted_message_is_counted_and_sent_with_the_api_key(self):
        response = MagicMock()
        response.status = 201
        with patch('Clinic.email_backends.request.urlopen') as urlopen:
            urlopen.return_value.__enter__.return_value = response
            sent = BrevoApiEmailBackend(fail_silently=False).send_messages([self.build_message()])
        self.assertEqual(sent, 1)
        http_request = urlopen.call_args.args[0]
        self.assertEqual(http_request.get_header('Api-key'), 'test-brevo-key')
        payload = json.loads(http_request.data)
        self.assertEqual(payload['sender'], {'email': 'verified@example.test', 'name': 'MindCare Haven'})
        self.assertEqual(payload['to'], [{'email': 'client@example.test'}])
        self.assertIn('<strong>123456</strong>', payload['htmlContent'])
        self.assertIn('Your code is 123456.', payload['textContent'])

    @override_settings(BREVO_API_KEY='test-brevo-key')
    def test_rejected_message_raises_and_is_not_counted(self):
        rejection = urllib_error.HTTPError('https://api.brevo.com', 401, 'Unauthorized', {}, None)
        with patch('Clinic.email_backends.request.urlopen', side_effect=rejection):
            with self.assertRaises(BrevoDeliveryError):
                BrevoApiEmailBackend(fail_silently=False).send_messages([self.build_message()])
            silent = BrevoApiEmailBackend(fail_silently=True).send_messages([self.build_message()])
        self.assertEqual(silent, 0)

    @override_settings(BREVO_API_KEY='test-brevo-key')
    def test_unreachable_provider_is_a_delivery_failure(self):
        with patch('Clinic.email_backends.request.urlopen', side_effect=urllib_error.URLError('timeout')):
            with self.assertRaises(BrevoDeliveryError):
                BrevoApiEmailBackend(fail_silently=False).send_messages([self.build_message()])

    @override_settings(BREVO_API_KEY='')
    def test_missing_api_key_is_reported_not_faked(self):
        with self.assertRaises(BrevoDeliveryError):
            BrevoApiEmailBackend(fail_silently=False).send_messages([self.build_message()])
