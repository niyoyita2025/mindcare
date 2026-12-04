"""Tests for the dashboard wellness snapshot, client assessment cards, public assessments page and admin results table."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .client_snapshot import wellness_snapshot
from .mental_tests import publish_test
from .models import MentalHealthTest, SensorMeasurement, TestAttempt
from .smart_wellness import set_consents
from .tests_mental_tests import make_test

User = get_user_model()
PASSWORD = 'StrongPass123!'


def make_pss10(title='Perceived Stress Scale (PSS-10)'):
    test = make_test(title=title)
    test.category = 'pss10'
    test.save(update_fields=['category'])
    publish_test(test)
    return test


def record_attempt(user, test, score, label, minutes_ago=0):
    version = test.versions.get()
    return TestAttempt.objects.create(
        user=user, test=test, test_version=version, test_title=test.title,
        total_score=score, interpretation=label,
        completed_at=timezone.now() - timedelta(minutes=minutes_ago),
    )


class DashboardSnapshotTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='snap-client', email='snap@example.test', password=PASSWORD, first_name='Ruth')
        self.client.force_login(self.user)

    def test_empty_snapshot_shows_prompts_not_numbers(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'My wellness snapshot')
        self.assertContains(response, 'Not shared yet')
        self.assertContains(response, 'Not assessed yet')
        # The mockup's illustrative figures must never appear without real data behind them.
        for sample in ['6,200', '7.5 hrs', '5 bpm']:
            self.assertNotContains(response, sample)

    def test_shared_device_readings_are_shown(self):
        set_consents(self.user, ['heart_rate', 'step_count'])
        now = timezone.now()
        SensorMeasurement.objects.create(user=self.user, measurement_type='heart_rate', measurement_value=Decimal('74'), unit='bpm', recorded_at=now, validation_status='valid')
        SensorMeasurement.objects.create(user=self.user, measurement_type='step_count', measurement_value=Decimal('6200'), unit='steps', recorded_at=now, validation_status='valid')
        response = self.client.get(reverse('dashboard'))
        tiles = {tile['key']: tile for tile in response.context['wellness_snapshot']['tiles']}
        self.assertTrue(tiles['heart_rate']['has_data'])
        self.assertEqual(tiles['heart_rate']['value'], '74')
        self.assertEqual(tiles['step_count']['value'], '6,200')
        self.assertFalse(tiles['sleep_duration']['has_data'])
        self.assertContains(response, '6,200')

    def test_ungranted_readings_are_not_shown(self):
        now = timezone.now()
        SensorMeasurement.objects.create(user=self.user, measurement_type='heart_rate', measurement_value=Decimal('80'), unit='bpm', recorded_at=now, validation_status='valid')
        tiles = {tile['key']: tile for tile in wellness_snapshot(self.user)['tiles']}
        self.assertFalse(tiles['heart_rate']['has_data'])

    def test_stress_tile_uses_latest_pss10_result(self):
        test = make_pss10()
        record_attempt(self.user, test, 18, 'Moderate stress', minutes_ago=30)
        record_attempt(self.user, test, 12, 'Low stress', minutes_ago=0)
        tiles = {tile['key']: tile for tile in wellness_snapshot(self.user)['tiles']}
        self.assertTrue(tiles['stress']['has_data'])
        self.assertEqual(tiles['stress']['value'], '12')
        self.assertEqual(tiles['stress']['caption'], 'Low stress')


class ClientAssessmentCardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='cards-client', email='cards@example.test', password=PASSWORD)
        self.test = make_test(title='Mood Check')
        publish_test(self.test)

    def test_untaken_test_shows_take_action(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('mental_tests'))
        self.assertContains(response, 'Mood Check')
        self.assertContains(response, 'Not taken yet')
        self.assertContains(response, 'Take test')
        self.assertNotContains(response, 'Retake')

    def test_completed_test_shows_score_and_retake(self):
        record_attempt(self.user, self.test, 4, 'High')
        self.client.force_login(self.user)
        response = self.client.get(reverse('mental_tests'))
        self.assertContains(response, 'Latest score')
        self.assertContains(response, 'Retake')
        self.assertContains(response, 'View result')
        self.assertContains(response, 'Completed 1 time')


class PublicAssessmentsPageTests(TestCase):
    def setUp(self):
        self.test = make_test(title='Public Screen')
        publish_test(self.test)

    def test_visitor_sees_cards_and_how_it_works(self):
        response = self.client.get(reverse('mental_tests'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Public Screen')
        self.assertContains(response, 'How it works')
        self.assertNotContains(response, 'Latest score')


class AdminResultsTableTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='results-admin', email='ra@example.test', password=PASSWORD)
        self.alpha = User.objects.create_user(username='alpha-client', email='al@example.test', password=PASSWORD)
        self.beta = User.objects.create_user(username='beta-client', email='be@example.test', password=PASSWORD)
        self.test = make_test(title='Results Screen')
        publish_test(self.test)
        record_attempt(self.alpha, self.test, 3, 'High')
        record_attempt(self.beta, self.test, 1, 'Low')
        self.url = reverse('admin_mental_test_results')

    def test_summary_counts(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url)
        self.assertEqual(response.context['stats']['total'], 2)
        self.assertEqual(response.context['stats']['clients'], 2)
        self.assertContains(response, 'Clients with results')

    def test_search_filters_by_client(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url, {'q': 'alpha'})
        self.assertContains(response, 'alpha-client')
        self.assertNotContains(response, 'beta-client')
        self.assertEqual(response.context['stats']['total'], 1)

    def test_non_admin_cannot_open_results(self):
        self.client.force_login(self.alpha)
        self.assertNotEqual(self.client.get(self.url).status_code, 200)


class ClientSidebarTests(TestCase):
    def test_client_sidebar_has_no_separate_assessments_item(self):
        user = User.objects.create_user(username='side-client', email='side@example.test', password=PASSWORD)
        self.client.force_login(user)
        response = self.client.get(reverse('dashboard'))
        self.assertNotContains(response, '<i class="fa-regular fa-clipboard"></i> Assessments</a>')
        # The self-check entry point still works for clients.
        self.assertEqual(self.client.get(reverse('assessments')).status_code, 200)
