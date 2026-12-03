"""Tests for the MindCare AI Assistant: step rules, crisis handling, summaries, and the client chat flow."""

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from . import ai_assistant as ai
from .mental_tests import draft_snapshot, publish_test
from .models import AIConversation, AIMessage, MentalHealthTest, TestAttempt, WellnessAuditLog
from .tests_mental_tests import make_test

User = get_user_model()
PASSWORD = 'StrongPass123!'


def snapshot_with(*questions):
    return {'questions': list(questions)}


def question(qid, qtype='single', required=True, options=(('A', 0), ('B', 2))):
    return {
        'id': qid, 'text': f'Question {qid}', 'type': qtype, 'required': required,
        'options': [{'id': qid * 10 + i, 'text': text, 'score': score} for i, (text, score) in enumerate(options)],
    }


class SafetyItemTests(SimpleTestCase):
    def test_positive_score_on_safety_wording_is_detected(self):
        q = question(1, 'single', options=(('Not at all', 0), ('Several days', 1)))
        q['text'] = 'Thoughts that you would be better off dead, or of hurting yourself'
        self.assertTrue(ai.safety_item_positive([(q, q['options'][1])]))
        self.assertFalse(ai.safety_item_positive([(q, q['options'][0])]))


class CrisisDetectionTests(SimpleTestCase):
    def test_flags_crisis_language(self):
        self.assertTrue(ai.is_crisis_text('I want to hurt myself tonight'))
        self.assertTrue(ai.is_crisis_text('Sometimes I think about suicide'))

    def test_ignores_ordinary_language(self):
        self.assertFalse(ai.is_crisis_text('I feel tired after work'))
        self.assertFalse(ai.is_crisis_text(''))


class StepRulesTests(SimpleTestCase):
    def setUp(self):
        self.snapshot = snapshot_with(
            question(1, 'single'),
            question(2, 'multiple', required=True, options=(('X', 1), ('Y', 2), ('Z', 0))),
            question(3, 'single', required=False),
        )
        self.flow = {'test_id': 1, 'version_id': 1, 'index': 0, 'answers': {}}

    def test_answer_records_choice_and_advances(self):
        flow, notice = ai.step(self.flow, self.snapshot, 'answer', 11)
        self.assertEqual(flow['answers'], {'1': ['11']})
        self.assertEqual(flow['index'], 1)
        self.assertIsNone(notice)

    def test_typed_style_unknown_option_is_refused(self):
        flow, notice = ai.step(self.flow, self.snapshot, 'answer', 999)
        self.assertEqual(flow['answers'], {})
        self.assertEqual(flow['index'], 0)
        self.assertIn('not part', notice)

    def test_multiple_choice_toggles_and_needs_next(self):
        flow = {**self.flow, 'index': 1}
        flow, _ = ai.step(flow, self.snapshot, 'toggle', 20)
        flow, _ = ai.step(flow, self.snapshot, 'toggle', 21)
        flow, _ = ai.step(flow, self.snapshot, 'toggle', 20)
        self.assertEqual(flow['answers'], {'2': ['21']})
        self.assertEqual(flow['index'], 1)
        flow, notice = ai.step(flow, self.snapshot, 'next', None)
        self.assertEqual(flow['index'], 2)
        self.assertIsNone(notice)

    def test_required_question_blocks_next(self):
        flow = {**self.flow, 'index': 1}
        flow, notice = ai.step(flow, self.snapshot, 'next', None)
        self.assertEqual(flow['index'], 1)
        self.assertIn('needs an answer', notice)

    def test_optional_question_can_be_skipped(self):
        flow = {**self.flow, 'index': 2}
        flow, _ = ai.step(flow, self.snapshot, 'next', None)
        self.assertEqual(flow['index'], 3)

    def test_back_moves_to_previous_question(self):
        flow = {**self.flow, 'index': 2}
        flow, _ = ai.step(flow, self.snapshot, 'back', None)
        self.assertEqual(flow['index'], 1)

    def test_explain_lists_choices_without_inventing_meaning(self):
        _, notice = ai.step(self.flow, self.snapshot, 'explain', None)
        self.assertIn('Question 1', notice)
        self.assertIn('A, B', notice)
        self.assertIn('Only you can answer', notice)

    def test_completion_detected_only_when_required_answered(self):
        flow = {**self.flow, 'answers': {'1': ['11'], '2': ['21']}}
        self.assertTrue(ai.is_complete(flow, self.snapshot))
        self.assertFalse(ai.is_complete(self.flow, self.snapshot))
        self.assertEqual(ai.first_unanswered_required(self.flow, self.snapshot), 0)


class SummaryTests(SimpleTestCase):
    class FakeTest:
        title = 'Sample'
        scoring_configuration = {'bands': [
            {'min': 0, 'max': 4, 'label': 'Low', 'guidance': 'Keep going.', 'next_steps': 'Rest.'},
            {'min': 5, 'max': 9, 'label': 'High', 'guidance': 'Talk to someone.', 'next_steps': 'Book.'},
        ]}

    def test_top_band_recommends_professional_and_keeps_disclaimer(self):
        text = ai.build_summary(self.FakeTest(), 7, self.FakeTest.scoring_configuration['bands'][1])
        self.assertIn('Interpretation: High', text)
        self.assertIn('booking a session with a qualified', text)
        self.assertIn(ai.DISCLAIMER, text)

    def test_lower_band_gives_soft_invitation(self):
        text = ai.build_summary(self.FakeTest(), 2, self.FakeTest.scoring_configuration['bands'][0])
        self.assertIn('If this has been on your mind', text)

    def test_missing_band_says_no_interpretation(self):
        text = ai.build_summary(self.FakeTest(), 2, None)
        self.assertIn('No score interpretation', text)


class AssistantChatTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(username='ai-client', email='aic@example.test', password=PASSWORD, first_name='Robert')
        self.admin = User.objects.create_superuser(username='ai-admin', email='aia@example.test', password=PASSWORD)
        self.phq9 = MentalHealthTest.objects.get(title='Patient Health Questionnaire-9 (PHQ-9)')
        self.version = self.phq9.versions.get()
        self.questions = self.version.snapshot['questions']

    def post(self, data):
        return self.client.post(reverse('ai_assistant_action'), data)

    def start_phq9(self):
        self.client.force_login(self.client_user)
        self.client.get(reverse('ai_assistant'))
        self.post({'action': 'start', 'value': self.phq9.id, 'label': 'Start'})

    def test_page_shows_welcome_and_name(self):
        self.client.force_login(self.client_user)
        response = self.client.get(reverse('ai_assistant'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'MindCare AI Assistant')
        self.assertContains(response, 'You choose every answer yourself')

    def test_anonymous_user_is_sent_to_login(self):
        self.assertEqual(self.client.get(reverse('ai_assistant')).status_code, 302)

    def test_admin_is_not_given_the_client_chat(self):
        self.client.force_login(self.admin)
        self.assertNotEqual(self.client.get(reverse('ai_assistant')).status_code, 200)

    def test_full_guided_assessment_saves_one_attempt_and_summary(self):
        self.start_phq9()
        for item in self.questions:
            self.post({'action': 'answer', 'value': item['options'][1]['id'], 'label': 'Several days'})
        self.post({'action': 'submit', 'label': 'Submit my answers'})
        attempt = TestAttempt.objects.get(user=self.client_user)
        self.assertEqual(attempt.total_score, 9)
        self.assertEqual(attempt.test, self.phq9)
        self.assertNotIn('ai_assistant_flow', self.client.session)
        summary = AIMessage.objects.filter(sender='assistant', message__contains='total score').latest('id')
        self.assertIn(ai.DISCLAIMER, summary.message)
        self.assertContains(self.client.get(reverse('ai_assistant')), 'View my last result')

    def test_typed_text_is_never_recorded_as_an_answer(self):
        self.start_phq9()
        self.post({'message': 'Nearly every day'})
        response = self.client.get(reverse('ai_assistant'))
        self.assertContains(response, 'I can only record answers from the buttons')
        self.assertEqual(self.client.session['ai_assistant_flow']['answers'], {})

    def test_submit_before_required_answers_is_refused(self):
        self.start_phq9()
        self.post({'action': 'answer', 'value': self.questions[0]['options'][0]['id']})
        self.post({'action': 'submit'})
        self.assertFalse(TestAttempt.objects.filter(user=self.client_user).exists())
        self.assertEqual(self.client.session['ai_assistant_flow']['index'], 1)

    def test_positive_safety_item_triggers_guidance_and_review_flag(self):
        self.start_phq9()
        for item in self.questions:
            option = item['options'][1] if item['text'].startswith('Thoughts that you would be better off dead') else item['options'][0]
            self.post({'action': 'answer', 'value': option['id']})
        self.post({'action': 'submit'})
        self.assertContains(self.client.get(reverse('ai_assistant')), 'flagged for review by the MindCare team')
        self.assertTrue(WellnessAuditLog.objects.filter(action='crisis_flag', detail__contains='Safety-related').exists())

    def test_zero_score_on_safety_item_does_not_flag(self):
        self.start_phq9()
        for item in self.questions:
            self.post({'action': 'answer', 'value': item['options'][0]['id']})
        self.post({'action': 'submit'})
        self.assertFalse(WellnessAuditLog.objects.filter(action='crisis_flag', detail__contains='Safety-related').exists())

    def test_double_submit_saves_only_once(self):
        self.start_phq9()
        for item in self.questions:
            self.post({'action': 'answer', 'value': item['options'][0]['id']})
        self.post({'action': 'submit'})
        self.post({'action': 'submit'})
        self.assertEqual(TestAttempt.objects.filter(user=self.client_user).count(), 1)

    def test_stop_saves_nothing(self):
        self.start_phq9()
        self.post({'action': 'answer', 'value': self.questions[0]['options'][0]['id']})
        self.post({'action': 'cancel'})
        self.assertFalse(TestAttempt.objects.exists())
        self.assertNotIn('ai_assistant_flow', self.client.session)

    def test_crisis_text_is_flagged_and_not_treated_as_answer(self):
        self.start_phq9()
        response = self.post({'message': 'I want to hurt myself'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session['ai_assistant_flow']['answers'], {})
        self.assertTrue(WellnessAuditLog.objects.filter(action='crisis_flag', subject=self.client_user).exists())
        self.assertContains(self.client.get(reverse('ai_assistant')), 'Rwanda: 112')

    def test_admin_review_page_lists_flags_without_message_text(self):
        self.start_phq9()
        self.post({'message': 'I want to hurt myself'})
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin_ai_assistant'))
        self.assertContains(response, 'ai-client')
        self.assertNotContains(response, 'I want to hurt myself')

    def test_unpublished_test_cannot_be_started(self):
        draft = make_test(title='Draft only')
        self.client.force_login(self.client_user)
        self.assertEqual(self.post({'action': 'start', 'value': draft.id}).status_code, 404)

    def test_wellness_summary_button_replies(self):
        self.client.force_login(self.client_user)
        self.post({'action': 'wellness', 'label': 'Summarise my wellness'})
        self.assertTrue(AIMessage.objects.filter(conversation__user=self.client_user, message__contains='do not diagnose').exists())

    def test_dashboard_has_ai_assistant_card(self):
        self.client.force_login(self.client_user)
        self.assertContains(self.client.get(reverse('dashboard')), 'Start AI conversation')

    def test_conversation_is_reused_across_visits(self):
        self.client.force_login(self.client_user)
        self.client.get(reverse('ai_assistant'))
        self.client.get(reverse('ai_assistant'))
        self.assertEqual(AIConversation.objects.filter(user=self.client_user).count(), 1)
