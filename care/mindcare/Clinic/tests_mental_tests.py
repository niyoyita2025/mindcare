"""Tests for the Mental Health Tests feature: scoring, publishing, client taking and result access, admin rules."""

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .mental_tests import (
    available_tests, interpret, parse_bands, progress_summary, publish_errors, publish_test,
    score_submission,
)
from .models import MentalHealthTest, TestAnswerOption, TestAttempt, TestQuestion, TestVersion

User = get_user_model()
PASSWORD = 'StrongPass123!'


def make_test(title='Sample Screening', status='draft', allow_guests=True, bands=None):
    test = MentalHealthTest.objects.create(
        title=title,
        description='A short sample screening.',
        instructions='Answer every question.',
        status=status,
        estimated_minutes=3,
        frequency='Every 2 weeks',
        allow_guests=allow_guests,
        scoring_configuration={'bands': bands or [
            {'min': 0, 'max': 2, 'label': 'Low', 'guidance': 'Keep going.', 'next_steps': 'Rest.'},
            {'min': 3, 'max': 10, 'label': 'High', 'guidance': 'Please talk to someone.', 'next_steps': 'Book a session.'},
        ]},
    )
    q1 = TestQuestion.objects.create(test=test, question_text='First question', question_type='single', question_order=1, is_required=True)
    TestAnswerOption.objects.create(question=q1, option_text='Never', score_value=0, option_order=1)
    TestAnswerOption.objects.create(question=q1, option_text='Often', score_value=2, option_order=2)
    q2 = TestQuestion.objects.create(test=test, question_text='Second question', question_type='multiple', question_order=2, is_required=False)
    TestAnswerOption.objects.create(question=q2, option_text='A', score_value=1, option_order=1)
    TestAnswerOption.objects.create(question=q2, option_text='B', score_value=3, option_order=2)
    return test


def snapshot_for(test):
    from .mental_tests import draft_snapshot
    return draft_snapshot(test)


class ParseBandsTests(TestCase):
    def test_valid_bands_are_sorted_and_labelled(self):
        config = parse_bands('5-9 | Mild | Some symptoms | Talk to someone\n0-4 | Minimal | Few symptoms | Keep going')
        self.assertEqual([band['label'] for band in config['bands']], ['Minimal', 'Mild'])
        self.assertEqual(config['bands'][1]['next_steps'], 'Talk to someone')

    def test_malformed_line_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'Line 1'):
            parse_bands('just words')

    def test_non_numeric_range_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'whole numbers'):
            parse_bands('a-b | Label')

    def test_overlapping_ranges_are_rejected(self):
        with self.assertRaisesMessage(ValueError, 'overlap'):
            parse_bands('0-5 | Low\n5-9 | High')

    def test_reversed_range_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'lower score'):
            parse_bands('9-5 | Odd')


class ScoringTests(TestCase):
    def setUp(self):
        self.test = make_test()
        self.snapshot = snapshot_for(self.test)
        self.q1, self.q2 = self.snapshot['questions']
        self.opt_never, self.opt_often = self.q1['options']
        self.opt_a, self.opt_b = self.q2['options']

    def test_required_question_must_be_answered(self):
        errors, _, _ = score_submission(self.snapshot, {str(self.q2['id']): [str(self.opt_a['id'])]})
        self.assertEqual(errors, ['First question'])

    def test_single_choice_question_rejects_two_answers(self):
        submitted = {
            str(self.q1['id']): [str(self.opt_never['id']), str(self.opt_often['id'])],
        }
        errors, _, _ = score_submission(self.snapshot, submitted)
        self.assertIn('First question', errors)

    def test_multiple_choice_totals_every_selected_option(self):
        submitted = {
            str(self.q1['id']): [str(self.opt_often['id'])],
            str(self.q2['id']): [str(self.opt_a['id']), str(self.opt_b['id'])],
        }
        errors, selections, total = score_submission(self.snapshot, submitted)
        self.assertEqual(errors, [])
        self.assertEqual(total, 2 + 1 + 3)
        self.assertEqual(len(selections), 3)

    def test_interpret_returns_matching_band_and_none_outside(self):
        config = self.test.scoring_configuration
        self.assertEqual(interpret(config, 1)['label'], 'Low')
        self.assertEqual(interpret(config, 7)['label'], 'High')
        self.assertIsNone(interpret(config, 99))


class PublishingRulesTests(TestCase):
    def test_draft_without_questions_reports_problems(self):
        test = MentalHealthTest.objects.create(
            title='Empty', description='', instructions='', status='draft', estimated_minutes=0,
        )
        errors = publish_errors(test)
        self.assertIn('Add a test description.', errors)
        self.assertIn('Add at least one question before publishing.', errors)

    def test_publish_creates_versions_and_keeps_old_one(self):
        test = make_test()
        ok, errors = publish_test(test)
        self.assertTrue(ok, errors)
        ok, _ = publish_test(test)
        self.assertTrue(ok)
        numbers = list(TestVersion.objects.filter(test=test).values_list('version_number', flat=True))
        self.assertEqual(sorted(numbers), [1, 2])
        self.assertEqual(MentalHealthTest.objects.get(pk=test.pk).status, 'published')

    def test_unpublished_test_is_hidden_from_clients(self):
        test = make_test()
        publish_test(test)
        self.assertIn(test, available_tests())
        test.status = 'unpublished'
        test.save()
        self.assertNotIn(test, available_tests())

    def test_seeded_standard_tests_are_available(self):
        titles = set(available_tests().values_list('title', flat=True))
        self.assertIn('Patient Health Questionnaire-9 (PHQ-9)', titles)
        self.assertIn('Perceived Stress Scale (PSS-10)', titles)
        phq9 = MentalHealthTest.objects.get(title='Patient Health Questionnaire-9 (PHQ-9)')
        self.assertEqual(len(phq9.versions.get(version_number=1).snapshot['questions']), 9)


class AdminAccessTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(username='mt-admin', email='mta@example.test', password=PASSWORD)
        self.client_user = User.objects.create_user(username='mt-client', email='mtc@example.test', password=PASSWORD)
        self.test = make_test()

    def test_clients_cannot_open_admin_pages(self):
        self.client.force_login(self.client_user)
        for url in [
            reverse('admin_mental_tests'),
            reverse('admin_mental_test_new'),
            reverse('admin_mental_test_results'),
            reverse('admin_mental_test_preview', args=[self.test.id]),
        ]:
            response = self.client.get(url)
            self.assertNotEqual(response.status_code, 200, url)

    def test_admin_can_publish_from_the_list(self):
        self.client.force_login(self.admin_user)
        response = self.client.post(reverse('admin_mental_tests'), {'test_id': self.test.id, 'action': 'publish'})
        self.assertRedirects(response, reverse('admin_mental_tests'))
        self.test.refresh_from_db()
        self.assertEqual(self.test.status, 'published')

    def test_admin_cannot_publish_incomplete_test(self):
        incomplete = MentalHealthTest.objects.create(title='Incomplete', description='x', instructions='x', estimated_minutes=2)
        self.client.force_login(self.admin_user)
        self.client.post(reverse('admin_mental_tests'), {'test_id': incomplete.id, 'action': 'publish'})
        incomplete.refresh_from_db()
        self.assertEqual(incomplete.status, 'draft')

    def test_delete_is_blocked_when_results_exist(self):
        publish_test(self.test)
        version = self.test.versions.get()
        TestAttempt.objects.create(
            user=self.client_user, test=self.test, test_version=version, test_title=self.test.title,
            total_score=1, interpretation='Low', completion_status='completed',
        )
        self.client.force_login(self.admin_user)
        self.client.post(reverse('admin_mental_tests'), {'test_id': self.test.id, 'action': 'delete'})
        self.assertTrue(MentalHealthTest.objects.filter(pk=self.test.pk).exists())

    def test_delete_removes_test_without_results(self):
        self.client.force_login(self.admin_user)
        self.client.post(reverse('admin_mental_tests'), {'test_id': self.test.id, 'action': 'delete'})
        self.assertFalse(MentalHealthTest.objects.filter(pk=self.test.pk).exists())


class ClientTakeTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(username='take-client', email='tc@example.test', password=PASSWORD, first_name='Robert')
        self.other_client = User.objects.create_user(username='take-other', email='to@example.test', password=PASSWORD)
        self.test = make_test(title='Take Me')
        publish_test(self.test)
        self.snapshot = self.test.versions.get().snapshot
        self.q1, self.q2 = self.snapshot['questions']

    def fetch_token(self):
        response = self.client.get(reverse('take_mental_test', args=[self.test.id]))
        self.assertEqual(response.status_code, 200)
        return response.context['token']

    def answers(self, token, include_required=True):
        data = {'form_token': token}
        if include_required:
            data[f"q{self.q1['id']}"] = [str(self.q1['options'][1]['id'])]
        data[f"q{self.q2['id']}"] = [str(self.q2['options'][0]['id'])]
        return data

    def test_logged_in_client_result_is_saved_and_listed(self):
        self.client.force_login(self.client_user)
        token = self.fetch_token()
        response = self.client.post(reverse('take_mental_test', args=[self.test.id]), self.answers(token))
        attempt = TestAttempt.objects.get(user=self.client_user)
        self.assertRedirects(response, reverse('mental_test_result', args=[attempt.id]))
        self.assertEqual(attempt.total_score, 3)
        self.assertEqual(attempt.interpretation, 'High')
        self.assertEqual(attempt.answers.count(), 2)
        listing = self.client.get(reverse('my_test_results'))
        self.assertContains(listing, 'Take Me')

    def test_required_question_missing_shows_errors_and_saves_nothing(self):
        self.client.force_login(self.client_user)
        token = self.fetch_token()
        response = self.client.post(reverse('take_mental_test', args=[self.test.id]), self.answers(token, include_required=False))
        self.assertEqual(response.status_code, 200)
        self.assertIn('First question', response.context['errors'])
        self.assertFalse(TestAttempt.objects.exists())

    def test_double_submit_with_same_token_is_rejected(self):
        self.client.force_login(self.client_user)
        token = self.fetch_token()
        data = self.answers(token)
        self.client.post(reverse('take_mental_test', args=[self.test.id]), data)
        self.client.post(reverse('take_mental_test', args=[self.test.id]), data)
        self.assertEqual(TestAttempt.objects.filter(user=self.client_user).count(), 1)

    def test_guest_result_is_visible_to_that_session_only(self):
        token = self.fetch_token()
        response = self.client.post(reverse('take_mental_test', args=[self.test.id]), self.answers(token))
        attempt = TestAttempt.objects.get()
        self.assertIsNone(attempt.user)
        self.assertEqual(self.client.get(response['Location']).status_code, 200)
        other_session = Client()
        self.assertEqual(other_session.get(reverse('mental_test_result', args=[attempt.id])).status_code, 404)

    def test_guest_can_be_asked_to_log_in_when_test_disallows_guests(self):
        locked = make_test(title='Members only', allow_guests=False)
        publish_test(locked)
        response = self.client.get(reverse('take_mental_test', args=[locked.id]))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_unpublished_test_returns_404(self):
        draft = make_test(title='Still draft')
        response = self.client.get(reverse('take_mental_test', args=[draft.id]))
        self.assertEqual(response.status_code, 404)

    def test_another_client_cannot_open_someone_elses_result(self):
        self.client.force_login(self.client_user)
        token = self.fetch_token()
        self.client.post(reverse('take_mental_test', args=[self.test.id]), self.answers(token))
        attempt = TestAttempt.objects.get(user=self.client_user)
        self.client.force_login(self.other_client)
        self.assertEqual(self.client.get(reverse('mental_test_result', args=[attempt.id])).status_code, 404)

    def test_progress_summary_compares_latest_with_previous(self):
        self.client.force_login(self.client_user)
        version = self.test.versions.get()
        for score in (1, 4):
            TestAttempt.objects.create(
                user=self.client_user, test=self.test, test_version=version, test_title=self.test.title,
                total_score=score, interpretation='x', completion_status='completed',
            )
        rows = progress_summary(self.client_user)
        self.assertEqual(rows[0]['count'], 2)
        self.assertEqual(rows[0]['change'], 3)

    def test_dashboard_shows_progress_card(self):
        self.client.force_login(self.client_user)
        self.assertContains(self.client.get(reverse('dashboard')), 'My Mental Wellness Progress')

    def test_homepage_lists_published_assessments(self):
        response = self.client.get(reverse('startpage'))
        self.assertContains(response, 'Mental Health Assessments')
        # The homepage shows the first four published tests by title; PHQ-9 is one of the seeded standard tests.
        self.assertContains(response, 'Patient Health Questionnaire-9 (PHQ-9)')
