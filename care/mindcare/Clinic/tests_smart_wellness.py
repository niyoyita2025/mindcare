"""Tests for Smart Wellness: consent gating, device lifecycle, validated sync, deletion, audit and access control."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from . import smart_wellness as sw
from .models import ConnectedDevice, SensorMeasurement, WellnessAuditLog, WellnessConsent

User = get_user_model()
PASSWORD = 'StrongPass123!'


@override_settings(DEBUG=True)
class SmartWellnessRulesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='sw-client', email='swc@example.test', password=PASSWORD)
        self.other = User.objects.create_user(username='sw-other', email='swo@example.test', password=PASSWORD)

    def test_no_consent_means_no_data_is_collected(self):
        device, _ = sw.connect_device(self.user, 'smartwatch', '', '', [])
        self.assertIsNotNone(device)
        self.assertEqual(sw.sync_device(device), (0, 0))
        self.assertFalse(SensorMeasurement.objects.filter(user=self.user).exists())

    def test_sync_collects_only_granted_categories(self):
        device, _ = sw.connect_device(self.user, 'smartwatch', '', '', ['heart_rate'])
        stored, _ = sw.sync_device(device)
        self.assertEqual(stored, 1)
        self.assertEqual(set(SensorMeasurement.objects.values_list('measurement_type', flat=True)), {'heart_rate'})
        self.assertEqual(SensorMeasurement.objects.get().source, 'simulated')

    def test_revoking_a_category_stops_collection(self):
        device, _ = sw.connect_device(self.user, 'smartwatch', '', '', ['heart_rate', 'hrv'])
        sw.set_consents(self.user, ['hrv'])
        sw.sync_device(device)
        types = set(SensorMeasurement.objects.values_list('measurement_type', flat=True))
        self.assertEqual(types, {'hrv'})
        self.assertEqual(WellnessConsent.objects.get(user=self.user, consent_type='heart_rate').permission_status, 'revoked')

    def test_implausible_readings_are_rejected_not_stored(self):
        device, _ = sw.connect_device(self.user, 'smartwatch', '', '', ['heart_rate'])
        with mock.patch.object(sw, '_simulated_value', return_value=sw.Decimal(500)):
            stored, rejected = sw.sync_device(device)
        self.assertEqual((stored, rejected), (0, 1))
        self.assertFalse(SensorMeasurement.objects.exists())
        device.refresh_from_db()
        self.assertIn('outside the plausible range', device.last_sync_error)

    def test_real_device_without_integration_reports_error(self):
        device = ConnectedDevice.objects.create(user=self.user, device_type='fitness_band', is_simulated=False)
        WellnessConsent.objects.create(user=self.user, consent_type='heart_rate', permission_status='granted')
        self.assertEqual(sw.sync_device(device), (0, 0))
        device.refresh_from_db()
        self.assertEqual(device.connection_status, 'error')

    def test_disconnect_and_revoke_stop_sync(self):
        device, _ = sw.connect_device(self.user, 'smartwatch', '', '', ['heart_rate'])
        sw.disconnect_device(device)
        self.assertEqual(sw.sync_device(device), (0, 0))
        sw.reconnect_device(device)
        sw.revoke_device_permission(device)
        self.assertEqual(sw.sync_device(device), (0, 0))

    def test_delete_is_scoped(self):
        device, _ = sw.connect_device(self.user, 'smartwatch', '', '', ['heart_rate', 'step_count'])
        sw.sync_device(device)
        self.assertEqual(sw.delete_measurements(self.user, category='heart_rate'), 1)
        self.assertEqual(SensorMeasurement.objects.filter(user=self.user).count(), 1)
        self.assertEqual(sw.delete_measurements(self.user), 1)

    def test_connect_is_refused_outside_development(self):
        with override_settings(DEBUG=False):
            device, error = sw.connect_device(self.user, 'smartwatch', '', '', ['heart_rate'])
        self.assertIsNone(device)
        self.assertIn('not available yet', error)
        self.assertEqual(WellnessConsent.objects.get(user=self.user, consent_type='heart_rate').permission_status, 'granted')

    def test_professional_check_uses_group(self):
        from django.contrib.auth.models import Group
        self.assertFalse(sw.is_professional(self.user))
        group, _ = Group.objects.get_or_create(name=sw.PROFESSIONAL_GROUP)
        self.user.groups.add(group)
        self.assertTrue(sw.is_professional(self.user))


@override_settings(DEBUG=True)
class SmartWellnessAccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='sw-view', email='swv@example.test', password=PASSWORD, first_name='Robert')
        self.other = User.objects.create_user(username='sw-view2', email='swv2@example.test', password=PASSWORD)
        self.admin = User.objects.create_superuser(username='sw-admin', email='swa@example.test', password=PASSWORD)

    def test_anonymous_is_sent_to_login(self):
        self.assertEqual(self.client.get(reverse('smart_wellness')).status_code, 302)

    def test_client_can_connect_sync_and_see_own_readings(self):
        self.client.force_login(self.user)
        self.client.post(reverse('smart_wellness'), {
            'action': 'connect', 'device_type': 'smartwatch', 'manufacturer': 'Test', 'label': 'Watch', 'categories': ['heart_rate'],
        })
        device = ConnectedDevice.objects.get(user=self.user)
        self.assertTrue(device.is_simulated)
        self.client.post(reverse('smart_wellness'), {'action': 'sync', 'device_id': device.id})
        response = self.client.get(reverse('smart_wellness'))
        self.assertContains(response, 'Simulated (development)')
        self.assertEqual(response.context['recent'].count(), 1)

    def test_client_cannot_touch_another_clients_device(self):
        device, _ = sw.connect_device(self.other, 'smartwatch', '', '', ['heart_rate'])
        self.client.force_login(self.user)
        response = self.client.post(reverse('smart_wellness'), {'action': 'disconnect', 'device_id': device.id})
        self.assertEqual(response.status_code, 404)
        device.refresh_from_db()
        self.assertEqual(device.connection_status, 'connected')

    def test_delete_all_removes_readings_and_logs_it(self):
        device, _ = sw.connect_device(self.user, 'smartwatch', '', '', ['heart_rate'])
        sw.sync_device(device)
        self.client.force_login(self.user)
        self.client.post(reverse('smart_wellness'), {'action': 'delete_data', 'scope': 'all'})
        self.assertFalse(SensorMeasurement.objects.filter(user=self.user).exists())
        self.assertTrue(WellnessAuditLog.objects.filter(action='data_deleted', subject=self.user).exists())

    def test_consent_change_is_audited(self):
        self.client.force_login(self.user)
        self.client.post(reverse('smart_wellness'), {'action': 'consents', 'categories': ['sleep_duration']})
        self.assertTrue(WellnessAuditLog.objects.filter(action='consent_updated', subject=self.user).exists())

    def test_admin_device_page_is_admin_only(self):
        self.client.force_login(self.user)
        self.assertNotEqual(self.client.get(reverse('admin_iot_devices')).status_code, 200)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('admin_iot_devices')).status_code, 200)

    def test_admin_monitoring_shows_counts_not_readings(self):
        device, _ = sw.connect_device(self.user, 'smartwatch', '', '', ['heart_rate'])
        sw.sync_device(device)
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin_sensor_monitoring'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Heart rate')
        self.assertNotContains(response, 'bpm')

    def test_dashboard_shows_smart_wellness_card(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse('dashboard')), 'My Smart Wellness')
