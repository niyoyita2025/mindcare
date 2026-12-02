"""Tests for the admin sidebar sections and the Email management, IoT sensors and AI & analytics pages."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Appointment, EmailLog, WebsiteSettings, WellnessCheckIn
from .otp import OTPDeliveryError, send_verification_email

User = get_user_model()
PASSWORD = 'StrongPass123!'
SENSOR_DEFAULT = 'https://tour-travels-otuu.onrender.com/manage/iot/'


class EmailLogTests(TestCase):
    def test_verification_email_is_logged_without_the_code(self):
        send_verification_email(
            recipient='new.client@example.test', purpose_label='sign-up',
            code='482915', clinic_name='MindCare Haven',
        )
        entry = EmailLog.objects.get()
        self.assertEqual(entry.status, 'sent')
        self.assertEqual(entry.purpose, 'sign-up')
        self.assertEqual(entry.recipient, 'new.client@example.test')
        self.assertNotIn('482915', entry.subject + entry.detail)
        self.assertEqual(len(mail.outbox), 1)

    def test_provider_exception_is_logged_as_failed_and_raised(self):
        with patch('django.core.mail.EmailMultiAlternatives.send', side_effect=OSError('smtp refused')):
            with self.assertRaises(OTPDeliveryError):
                send_verification_email(
                    recipient='reset@example.test', purpose_label='password reset',
                    code='135790', clinic_name='MindCare Haven',
                )
        entry = EmailLog.objects.get()
        self.assertEqual(entry.status, 'failed')
        self.assertEqual(entry.purpose, 'password reset')
        self.assertEqual(entry.detail, 'Provider error (OSError).')
        self.assertNotIn('135790', entry.detail)

    def test_message_not_accepted_by_provider_is_logged_as_failed(self):
        with patch('django.core.mail.EmailMultiAlternatives.send', return_value=0):
            with self.assertRaises(OTPDeliveryError):
                send_verification_email(
                    recipient='quiet@example.test', purpose_label='sign-up',
                    code='246810', clinic_name='MindCare Haven',
                )
        entry = EmailLog.objects.get()
        self.assertEqual(entry.status, 'failed')
        self.assertEqual(entry.detail, 'The mail provider did not accept the message.')


class AdminSectionTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.admin_user = User.objects.create_superuser(
            username='section-admin', email='section@example.test', password=PASSWORD,
        )
        self.client.force_login(self.admin_user)

    def test_sidebar_sections_appear_in_the_requested_order(self):
        html = self.client.get(reverse('admin_dashboard')).content.decode()
        headings = ['Email management', 'Customers &amp; staff', 'Care tools', 'Website content',
                    'IoT sensors', 'AI &amp; analytics', 'Inbox', 'Account']
        positions = [html.index(f'<small>{heading}</small>') for heading in headings]
        self.assertEqual(positions, sorted(positions))

    def test_sensor_monitoring_link_uses_the_saved_address(self):
        response = self.client.get(reverse('admin_dashboard'))
        self.assertContains(response, f'href="{SENSOR_DEFAULT}"')

    def test_blank_sensor_address_hides_the_sidebar_link(self):
        settings_obj = WebsiteSettings.current()
        settings_obj.sensor_monitoring_url = ''
        settings_obj.save()
        response = self.client.get(reverse('admin_dashboard'))
        self.assertNotContains(response, '> Sensor monitoring</a>')

    def test_new_admin_pages_load_from_sidebar_links(self):
        for name in ['admin_email', 'admin_iot', 'admin_analytics', 'admin_messages',
                     'admin_users', 'admin_staff', 'admin_wellness_checkins', 'admin_legal_documents']:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_clients_cannot_open_the_new_admin_pages(self):
        client_user = User.objects.create_user(username='plain-client', email='plain@example.test', password=PASSWORD)
        self.client.force_login(client_user)
        for name in ['admin_email', 'admin_iot', 'admin_analytics']:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302, name)


class EmailManagementTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.admin_user = User.objects.create_superuser(
            username='mail-admin', email='mail@example.test', password=PASSWORD,
        )
        self.client.force_login(self.admin_user)

    def test_test_email_is_sent_and_logged(self):
        response = self.client.post(reverse('admin_email'), {'action': 'send_test', 'recipient': 'owner@example.test'})
        self.assertRedirects(response, reverse('admin_email'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['owner@example.test'])
        entry = EmailLog.objects.get()
        self.assertEqual((entry.purpose, entry.status), ('test email', 'sent'))

    def test_invalid_test_recipient_is_rejected_and_not_logged(self):
        response = self.client.post(reverse('admin_email'), {'action': 'send_test', 'recipient': 'not-an-email'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(EmailLog.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_log_filter_shows_only_the_chosen_result(self):
        EmailLog.objects.create(purpose='sign-up', recipient='ok@example.test', subject='Code', status='sent')
        EmailLog.objects.create(
            purpose='password reset', recipient='bad@example.test', subject='Code',
            status='failed', detail='Provider error (OSError).',
        )
        response = self.client.get(reverse('admin_email'), {'status': 'failed'})
        self.assertContains(response, 'bad@example.test')
        self.assertNotContains(response, 'ok@example.test')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend')
    def test_console_backend_warns_that_email_is_not_delivered(self):
        response = self.client.get(reverse('admin_email'))
        self.assertContains(response, 'Emails are not being delivered.')


class IoTSensorTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.admin_user = User.objects.create_superuser(
            username='iot-admin', email='iot@example.test', password=PASSWORD,
        )
        self.client.force_login(self.admin_user)

    def test_page_shows_default_link_and_saves_a_new_one(self):
        self.assertContains(self.client.get(reverse('admin_iot')), SENSOR_DEFAULT)
        new_url = 'https://sensors.example.test/manage/iot/'
        response = self.client.post(reverse('admin_iot'), {'action': 'save_link', 'sensor_monitoring_url': new_url})
        self.assertRedirects(response, reverse('admin_iot'))
        self.assertEqual(WebsiteSettings.current().sensor_monitoring_url, new_url)
        self.assertContains(self.client.get(reverse('admin_dashboard')), f'href="{new_url}"')

    def test_link_must_use_https(self):
        response = self.client.post(
            reverse('admin_iot'), {'action': 'save_link', 'sensor_monitoring_url': 'http://sensors.example.test/'},
        )
        self.assertContains(response, 'Use an https:// address')
        self.assertEqual(WebsiteSettings.current().sensor_monitoring_url, SENSOR_DEFAULT)


class AnalyticsTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.admin_user = User.objects.create_superuser(
            username='analytics-admin', email='analytics@example.test', password=PASSWORD,
        )
        self.client.force_login(self.admin_user)

    def test_empty_site_shows_nothing_needs_attention(self):
        response = self.client.get(reverse('admin_analytics'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['insights'], [])
        self.assertContains(response, 'Nothing needs attention right now.')

    def test_figures_and_insights_come_from_live_data(self):
        client_user = User.objects.create_user(
            username='new-client', email='new@example.test', password=PASSWORD, first_name='New',
        )
        today = timezone.localdate()
        Appointment.objects.create(
            user=client_user, title='Therapy Session', date=today + timedelta(days=2), time='10:00', status='requested',
        )
        WellnessCheckIn.objects.create(user=client_user, day=today, mood=1, stress=5)

        response = self.client.get(reverse('admin_analytics'))
        self.assertEqual(response.status_code, 200)
        tiles = {tile['label']: tile['value'] for tile in response.context['metric_tiles']}
        self.assertEqual(tiles['New clients'], 1)
        self.assertEqual(tiles['Upcoming appointments'], 1)
        self.assertEqual(tiles['Mood check-ins'], 1)

        texts = [item['text'] for item in response.context['insights']]
        self.assertTrue(any('waiting for confirmation' in text for text in texts), texts)
        self.assertTrue(any('Average mood this week is 1.0' in text for text in texts), texts)
        self.assertTrue(any('Average stress this week is 5.0' in text for text in texts), texts)

        sign_ups, bookings = response.context['charts']
        self.assertEqual(len(sign_ups['days']), 30)
        self.assertEqual(sign_ups['total'], 1)
        self.assertEqual(bookings['total'], 1)

    def test_failed_email_raises_an_insight(self):
        EmailLog.objects.create(purpose='sign-up', recipient='x@example.test', subject='Code', status='failed')
        response = self.client.get(reverse('admin_analytics'))
        texts = [item['text'] for item in response.context['insights']]
        self.assertTrue(any('failed to send in the last 7 days' in text for text in texts), texts)
