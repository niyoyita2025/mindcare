from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from datetime import time, timedelta
import json
import pyotp
import re
import tempfile

from .models import (
	AccountConsent, Announcement, Appointment, Assignment, ChatPreference, ClientProfile, ClinicForm,
	ClinicFormAnswer, ClinicFormField, ClinicFormResponse, DashboardContent,
	ClientAssessment, ClientAssessmentAnswer, ClientAssessmentQuestion,
	ClientAssessmentSubmission, ClinicNotification, Message, PasswordResetOTP,
	StaffMember, TwoFactorDevice,
	PublicPageItem, PublicPageSection, WebsiteSettings,
)
from .forms import ClientAssessmentBuilderForm, PublicPageItemForm, build_submission_form

User = get_user_model()


# Tests use a fast hasher; production keeps the Django default (PBKDF2).
FAST_PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


def clinic_form_questions(*questions):
	"""Build the hidden questions_json payload the form builder posts."""
	return json.dumps([
		{
			'label': label,
			'type': field_type,
			'required': required,
			'choices': choices,
			'section': section,
			'url': '',
		}
		for label, field_type, required, choices, section in questions
	])


@override_settings(PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class ClinicAccessTests(TestCase):
	def setUp(self):
		self.admin = User.objects.create_superuser(
			username='clinic-admin', email='admin@example.test', password='StrongPass123!'
		)
		self.client_one = User.objects.create_user(
			username='client-one', email='one@example.test', password='StrongPass123!'
		)
		self.client_two = User.objects.create_user(
			username='client-two', email='two@example.test', password='StrongPass123!'
		)
		self.staff = User.objects.create_user(
			username='clinic-staff', email='staff@example.test', password='StrongPass123!', is_staff=True
		)

	def test_login_redirects_by_role(self):
		response = self.client.post(reverse('login'), {
			'username': self.admin.email,
			'password': 'StrongPass123!',
		})
		self.assertRedirects(response, reverse('admin_dashboard'), fetch_redirect_response=False)

		self.client.logout()
		response = self.client.post(reverse('login'), {
			'username': self.client_one.username,
			'password': 'StrongPass123!',
		})
		self.assertRedirects(response, reverse('dashboard'), fetch_redirect_response=False)

		self.client.logout()
		response = self.client.post(reverse('login'), {
			'username': self.staff.username,
			'password': 'StrongPass123!',
		})
		self.assertRedirects(response, reverse('staff_appointments'), fetch_redirect_response=False)

	def test_successful_login_initializes_personalized_welcome_audio(self):
		response = self.client.post(reverse('login'), {
			'username': self.client_one.username,
			'password': 'StrongPass123!',
		})
		self.assertRedirects(response, reverse('dashboard'), fetch_redirect_response=False)
		self.assertTrue(self.client.session.get('welcome_audio_login_id'))
		dashboard = self.client.get(reverse('dashboard'))
		self.assertContains(dashboard, 'welcome-audio-config')
		self.assertContains(dashboard, '"name": "client-one"')

	def test_signup_creates_client_with_full_name_and_recorded_consent(self):
		response = self.client.post(reverse('register'), {
			'full_name': 'New Client',
			'email': 'new.client@example.test',
			'password1': 'StrongPass123!Secure',
			'password2': 'StrongPass123!Secure',
			'policies_acknowledged': 'on',
		})
		# The account is created only after the emailed code is verified.
		self.assertRedirects(response, reverse('verify_signup_email'), fetch_redirect_response=False)
		self.assertFalse(User.objects.filter(email='new.client@example.test').exists())
		code = re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)
		verified = self.client.post(reverse('verify_signup_email'), {'code': code})
		self.assertRedirects(verified, reverse('dashboard'), fetch_redirect_response=False)
		created_user = User.objects.get(email='new.client@example.test')
		self.assertEqual(created_user.get_full_name(), 'New Client')
		self.assertTrue(created_user.username)
		self.assertTrue(AccountConsent.objects.filter(user=created_user).exists())

	def test_signup_requires_policy_acknowledgement(self):
		response = self.client.post(reverse('register'), {
			'full_name': 'New Client',
			'email': 'new.client@example.test',
			'password1': 'StrongPass123!Secure',
			'password2': 'StrongPass123!Secure',
		})
		self.assertEqual(response.status_code, 200)
		self.assertFalse(User.objects.filter(email='new.client@example.test').exists())

	def test_login_accepts_email_and_requires_authenticator_code_when_enabled(self):
		secret = pyotp.random_base32()
		TwoFactorDevice.objects.create(user=self.client_one, secret=secret, is_confirmed=True)
		first_step = self.client.post(reverse('login'), {
			'username': self.client_one.email,
			'password': 'StrongPass123!',
			'remember_me': 'on',
		})
		self.assertRedirects(first_step, reverse('two_factor_login'), fetch_redirect_response=False)
		second_step = self.client.post(reverse('two_factor_login'), {
			'token': pyotp.TOTP(secret).now(),
		})
		self.assertRedirects(second_step, reverse('dashboard'), fetch_redirect_response=False)

	def test_resources_page_uses_shared_database_content(self):
		DashboardContent.objects.create(
			title='Grounding guide', body='A short guide.', shared=True, category='guide'
		)
		self.client.force_login(self.client_one)
		response = self.client.get(reverse('resources'))
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Grounding guide')

	def test_dashboard_resource_is_visible_only_to_selected_clients(self):
		resource = DashboardContent.objects.create(title='Private guide', body='For one client only.')
		resource.target_users.add(self.client_one)
		self.client.force_login(self.client_one)
		self.assertContains(self.client.get(reverse('resources')), resource.title)
		self.client.force_login(self.client_two)
		self.assertNotContains(self.client.get(reverse('resources')), resource.title)

	def test_account_settings_and_private_data_export(self):
		self.client.force_login(self.client_one)
		settings_page = self.client.get(reverse('settings'))
		self.assertEqual(settings_page.status_code, 200)
		export = self.client.get(reverse('download_my_data'))
		self.assertEqual(export.status_code, 200)
		self.assertEqual(export['Content-Type'], 'application/json')

	def test_client_can_upload_photo_and_delete_only_their_own_account(self):
		self.client.force_login(self.client_one)
		profile_response = self.client.post(reverse('settings'), {
			'action': 'profile_image',
			'phone': '+250700000000',
			'image': SimpleUploadedFile('client.png', b'png-content', content_type='image/png'),
		})
		self.assertRedirects(profile_response, reverse('profile'), fetch_redirect_response=False)
		client_profile = ClientProfile.objects.get(user=self.client_one)
		self.assertTrue(client_profile.image)
		client_profile.image.delete(save=False)

		Appointment.objects.create(user=self.client_one, date='2026-10-20', time='10:00')
		deleted = self.client.post(reverse('settings'), {
			'action': 'delete_account',
			'password': 'StrongPass123!',
			'confirm_delete': 'on',
		})
		self.assertRedirects(deleted, reverse('startpage'), fetch_redirect_response=False)
		self.assertFalse(User.objects.filter(pk=self.client_one.pk).exists())
		self.assertFalse(Appointment.objects.filter(user_id=self.client_one.pk).exists())

	def test_assignments_are_only_visible_to_the_assigned_client(self):
		assignment = Assignment.objects.create(
			client=self.client_one,
			created_by=self.admin,
			title='Weekly reflection',
			due_date=timezone.localdate() + timedelta(days=5),
			priority='high',
			is_published=True,
		)
		self.client.force_login(self.client_two)
		other_dashboard = self.client.get(reverse('dashboard'))
		self.assertNotContains(other_dashboard, assignment.title)
		self.client.force_login(self.client_one)
		own_dashboard = self.client.get(reverse('dashboard'))
		self.assertContains(own_dashboard, assignment.title)

	def test_admin_can_assign_independent_records_to_multiple_clients(self):
		self.client.force_login(self.admin)
		response = self.client.post(reverse('admin_assignments'), {
			'clients': [self.client_one.pk, self.client_two.pk],
			'title': 'Weekly reflection',
			'description': 'A private reflection prompt.',
			'instructions': 'Write a short reflection.',
			'due_date': (timezone.localdate() + timedelta(days=5)).isoformat(),
			'priority': 'normal',
			'status': 'pending',
			'total_marks': 100,
			'is_published': 'on',
		})
		self.assertRedirects(response, reverse('admin_assignments'), fetch_redirect_response=False)
		self.assertEqual(Assignment.objects.filter(title='Weekly reflection').count(), 2)
		for client_user in (self.client_one, self.client_two):
			self.client.force_login(client_user)
			self.assertContains(self.client.get(reverse('dashboard')), 'Weekly reflection')

	def test_assignment_document_download_checks_client_ownership(self):
		assignment = Assignment.objects.create(
			client=self.client_one,
			created_by=self.admin,
			title='Private worksheet',
			due_date=timezone.localdate() + timedelta(days=2),
			is_published=True,
		)
		assignment.document.save('worksheet.pdf', SimpleUploadedFile('worksheet.pdf', b'private worksheet'))
		document_url = reverse('download_assignment_document', args=[assignment.pk])
		self.client.force_login(self.client_two)
		self.assertEqual(self.client.get(document_url).status_code, 404)
		self.client.force_login(self.client_one)
		response = self.client.get(document_url)
		self.assertEqual(response.status_code, 200)
		response.close()
		assignment.document.delete(save=False)

	def test_admin_can_upload_announcement_file_and_only_recipients_can_download_it(self):
		self.client.force_login(self.admin)
		created = self.client.post(reverse('admin_announcements'), {
			'title': 'Clinic update',
			'content': 'Please read the attached update.',
			'is_active': 'on',
			'target_users': [self.client_one.pk],
			'attachment': SimpleUploadedFile(
				'clinic-update.pdf',
				b'private announcement file',
				content_type='application/pdf',
			),
		})
		self.assertRedirects(created, reverse('admin_announcements'), fetch_redirect_response=False)
		announcement = Announcement.objects.get(title='Clinic update')
		self.assertTrue(announcement.attachment)

		download_url = reverse('download_announcement_attachment', args=[announcement.pk])
		self.client.force_login(self.client_two)
		self.assertEqual(self.client.get(download_url).status_code, 404)

		self.client.force_login(self.client_one)
		download = self.client.get(download_url)
		self.assertEqual(download.status_code, 200)
		self.assertIn('attachment;', download['Content-Disposition'])
		self.assertEqual(b''.join(download.streaming_content), b'private announcement file')
		download.close()
		announcement.attachment.delete(save=False)

	def test_active_staff_directory_is_shown_to_clients(self):
		StaffMember.objects.create(
			full_name='Clinic Psychologist',
			position='Psychologist',
			email='psychologist@example.test',
			is_active=True,
		)
		self.client.force_login(self.client_one)
		response = self.client.get(reverse('dashboard'))
		self.assertContains(response, 'Clinic Psychologist')

	@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
	def test_password_reset_email_otp_is_single_use_and_changes_password(self):
		requested = self.client.post(reverse('password_reset'), {'email': self.client_one.email})
		self.assertRedirects(requested, reverse('password_reset_verify'), fetch_redirect_response=False)
		self.assertEqual(len(mail.outbox), 1)
		otp = PasswordResetOTP.objects.get(user=self.client_one)
		code = next(part for part in mail.outbox[0].body.split() if len(part) == 6 and part.isdigit())
		self.assertNotEqual(otp.code_hash, code)

		verified = self.client.post(reverse('password_reset_verify'), {'code': code})
		self.assertRedirects(verified, reverse('password_reset_new_password'), fetch_redirect_response=False)
		reset = self.client.post(reverse('password_reset_new_password'), {
			'password1': 'NewStrongPass123!Secure',
			'password2': 'NewStrongPass123!Secure',
		})
		self.assertRedirects(reset, reverse('login'), fetch_redirect_response=False)
		self.client_one.refresh_from_db()
		self.assertTrue(self.client_one.check_password('NewStrongPass123!Secure'))
		self.assertIsNotNone(otp.__class__.objects.get(pk=otp.pk).consumed_at)

	def test_client_cannot_open_admin_management_pages(self):
		self.client.force_login(self.client_one)
		response = self.client.get(reverse('admin_forms'))
		self.assertEqual(response.status_code, 302)
		self.assertIn(reverse('login'), response.url)

	def test_published_forms_are_available_to_all_clients_but_responses_are_private(self):
		# No assigned clients: the published form is open to every active client.
		clinic_form = ClinicForm.objects.create(
			title='Intake', description='Private intake', created_by=self.admin, is_published=True
		)
		question = ClinicFormField.objects.create(
			form=clinic_form, label='What brings you in?', field_type='textarea', required=True
		)

		self.client.force_login(self.client_two)
		self.assertContains(self.client.get(reverse('dashboard')), clinic_form.title)
		self.assertContains(self.client.get(reverse('client_forms')), clinic_form.title)
		self.assertEqual(self.client.get(reverse('submit_clinic_form', args=[clinic_form.pk])).status_code, 200)

		self.client.force_login(self.client_one)
		submitted = self.client.post(
			reverse('submit_clinic_form', args=[clinic_form.pk]),
			{f'field_{question.pk}': 'I would like support with stress.'},
		)
		self.assertRedirects(submitted, reverse('client_forms'), fetch_redirect_response=False)
		response_record = ClinicFormResponse.objects.get(user=self.client_one, form=clinic_form)
		self.assertEqual(ClinicFormAnswer.objects.get(response=response_record).value, 'I would like support with stress.')

		self.client.force_login(self.client_two)
		private_response = self.client.get(reverse('client_form_response', args=[response_record.pk]))
		self.assertEqual(private_response.status_code, 404)

		self.client.force_login(self.client_one)
		own_response = self.client.get(reverse('client_form_response', args=[response_record.pk]))
		self.assertEqual(own_response.status_code, 200)

	def test_published_public_forms_appear_on_startpage(self):
		published = ClinicForm.objects.create(
			title='New patient check-in',
			description='A quick welcome form.',
			created_by=self.admin,
			category='intake',
			is_published=True,
		)
		ClinicForm.objects.create(
			title='Private draft',
			description='Do not show publicly.',
			created_by=self.admin,
			category='support',
			is_published=False,
		)

		response = self.client.get(reverse('startpage'))
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, published.title)
		self.assertNotContains(response, 'Private draft')

	def test_single_response_forms_block_duplicate_submissions(self):
		clinic_form = ClinicForm.objects.create(
			title='One-time intake',
			description='Only one answer per client.',
			created_by=self.admin,
			category='intake',
			is_published=True,
			allow_multiple_responses=False,
		)
		question = ClinicFormField.objects.create(
			form=clinic_form, label='What support do you need?', field_type='textarea', required=True
		)

		self.client.force_login(self.client_one)
		first = self.client.post(
			reverse('submit_clinic_form', args=[clinic_form.pk]),
			{f'field_{question.pk}': 'I need help managing stress.'},
		)
		self.assertRedirects(first, reverse('client_forms'), fetch_redirect_response=False)

		second = self.client.post(
			reverse('submit_clinic_form', args=[clinic_form.pk]),
			{f'field_{question.pk}': 'I need help managing sleep.'},
		)
		self.assertRedirects(second, reverse('client_forms'), fetch_redirect_response=False)
		self.assertEqual(ClinicFormResponse.objects.filter(form=clinic_form, user=self.client_one).count(), 1)

	def test_admin_form_create_edit_and_delete_work(self):
		self.client.force_login(self.admin)
		with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
			created = self.client.post(reverse('admin_forms'), {
				'title': 'New client intake',
				'description': 'Initial screening questions',
				'attachment': SimpleUploadedFile('intake.pdf', b'intake attachment', content_type='application/pdf'),
				'questions_json': clinic_form_questions(
					('Reason', 'radio', True, ['Stress', 'Sleep'], 'Visit'),
					('Notes', 'textarea', False, [], 'Visit'),
				),
			})
			self.assertRedirects(created, reverse('admin_forms'), fetch_redirect_response=False)
			clinic_form = ClinicForm.objects.get(title='New client intake')
			self.assertEqual(clinic_form.created_by, self.admin)
			self.assertTrue(clinic_form.is_published)
			self.assertTrue(clinic_form.attachment)
			self.assertEqual(clinic_form.fields.count(), 2)
			self.assertEqual(clinic_form.fields.first().section, 'Visit')

			updated = self.client.post(reverse('admin_forms'), {
				'form_id': clinic_form.pk,
				'title': 'Updated intake',
				'description': 'Updated description',
				'questions_json': clinic_form_questions(('Consent', 'yesno', True, [], 'Consent')),
			})
			self.assertRedirects(updated, reverse('admin_forms'), fetch_redirect_response=False)
			clinic_form.refresh_from_db()
			self.assertEqual(clinic_form.title, 'Updated intake')
			self.assertEqual(clinic_form.fields.first().field_type, 'yesno')
			self.client.force_login(self.client_two)
			self.assertContains(self.client.get(reverse('dashboard')), clinic_form.title)
			self.assertContains(self.client.get(reverse('client_forms')), clinic_form.title)
			self.client.force_login(self.admin)

			deleted = self.client.post(reverse('admin_forms'), {'action': 'delete', 'form_id': clinic_form.pk})
			self.assertRedirects(deleted, reverse('admin_forms'), fetch_redirect_response=False)
			self.assertFalse(ClinicForm.objects.filter(pk=clinic_form.pk).exists())

	def test_admin_can_save_a_form_as_a_draft_then_publish_it(self):
		self.client.force_login(self.admin)
		response = self.client.post(reverse('admin_forms'), {
			'action': 'save_draft',
			'title': 'Draft intake',
			'description': 'Not ready for clients',
			'questions_json': clinic_form_questions(('Reason', 'textarea', True, [], '')),
		})
		self.assertRedirects(response, reverse('admin_forms'), fetch_redirect_response=False)
		clinic_form = ClinicForm.objects.get(title='Draft intake')
		self.assertFalse(clinic_form.is_published)

		self.client.force_login(self.client_one)
		self.assertNotContains(self.client.get(reverse('dashboard')), clinic_form.title)
		self.assertNotContains(self.client.get(reverse('client_forms')), clinic_form.title)

		self.client.force_login(self.admin)
		response = self.client.post(reverse('admin_forms'), {
			'action': 'publish',
			'form_id': clinic_form.pk,
			'title': clinic_form.title,
			'description': clinic_form.description,
			'questions_json': clinic_form_questions(('Reason', 'textarea', True, [], '')),
		})
		self.assertRedirects(response, reverse('admin_forms'), fetch_redirect_response=False)
		clinic_form.refresh_from_db()
		self.assertTrue(clinic_form.is_published)
		self.client.force_login(self.client_one)
		self.assertContains(self.client.get(reverse('dashboard')), clinic_form.title)

	def test_public_page_items_are_admin_managed_and_only_published_items_render(self):
		section = PublicPageSection.objects.get(key='care')
		self.client.force_login(self.admin)
		saved = self.client.post(reverse('admin_public_page', args=[section.key]), {
			'title': 'Online therapy',
			'description': 'Private sessions with a licensed clinician.',
			'button_text': 'Learn about care',
			'url': 'https://example.test/therapy',
			'display_order': 2,
			'is_published': 'on',
		})
		self.assertRedirects(saved, reverse('admin_public_page', args=[section.key]), fetch_redirect_response=False)
		item = PublicPageItem.objects.get(section=section, title='Online therapy')
		self.assertIsNotNone(item.published_at)

		self.client.logout()
		public_page = self.client.get(reverse('startpage'))
		self.assertContains(public_page, 'Online therapy')
		self.assertContains(public_page, 'Learn More')
		care_item = PublicPageItem.objects.get(title='Online therapy')
		detail_page = self.client.get(reverse('service_detail', kwargs={'slug': care_item.slug}))
		self.assertContains(detail_page, 'https://example.test/therapy')

		self.client.force_login(self.admin)
		self.client.post(reverse('admin_public_page', args=[section.key]), {
			'action': 'unpublish', 'item_id': item.pk,
		})
		self.client.logout()
		self.assertNotContains(self.client.get(reverse('startpage')), 'Online therapy')

	def test_hero_section_controls_screenshot_content(self):
		hero = PublicPageSection.objects.get(key='hero')
		self.client.force_login(self.admin)
		updated = self.client.post(reverse('admin_public_page', args=['hero']), {
			'heading': 'A calmer path starts here',
			'description': 'MindCare, every one.',
			'eyebrow': 'Welcome to MindCare',
			'primary_button_text': 'Book a session',
			'primary_button_url': '/register/',
			'secondary_button_text': 'Take a free assessment',
			'secondary_button_url': '/login/',
			'trust_point_one': 'Licensed clinicians',
			'trust_point_two': 'Confidential',
			'trust_point_three': 'Sessions on Zoom',
			'session_label': 'Your next session',
			'session_name': 'Dr. Emily Parker',
			'session_detail': 'Friday · 10:00 AM · 50 mins',
			'session_status': 'Confirmed',
			'session_initials': 'EP',
			'mood_prompt': 'How are you feeling today?',
			'mood_emoji_one': '😔',
			'mood_emoji_two': '😕',
			'mood_emoji_three': '😐',
			'mood_emoji_four': '🙂',
			'mood_emoji_five': '😊',
			'is_published': 'on',
			'action': 'save_section',
		})
		self.assertRedirects(updated, reverse('admin_public_page', args=['hero']), fetch_redirect_response=False)
		hero.refresh_from_db()
		self.assertEqual(hero.session_name, 'Dr. Emily Parker')
		self.client.logout()
		page = self.client.get(reverse('startpage'))
		self.assertContains(page, 'Your next session')
		self.assertContains(page, 'Dr. Emily Parker')
		self.assertContains(page, 'How are you feeling today?')

	def test_step_cards_require_an_image(self):
		steps = PublicPageSection.objects.get(key='steps')
		form = PublicPageItemForm({
			'title': 'Choose a clinician',
			'description': 'Select a clinician and time.',
			'display_order': '1',
		}, section=steps)
		self.assertFalse(form.is_valid())
		self.assertIn('image', form.errors)

	def test_admin_can_upload_site_logo_with_small_settings_form(self):
		self.client.force_login(self.admin)
		response = self.client.post(reverse('admin_settings'), {
			'action': 'upload_logo',
			'logo': SimpleUploadedFile('mindcare.png', b'logo-bytes', content_type='image/png'),
			'logo': SimpleUploadedFile('mindcare.png', b'logo-bytes', content_type='image/png'),
		})
		self.assertRedirects(response, reverse('admin_settings'), fetch_redirect_response=False)
		settings_obj = WebsiteSettings.current()
		self.assertTrue(settings_obj.logo.name.endswith('.png'))
		settings_obj.logo.delete(save=False)
		settings_obj.logo = ''
		settings_obj.save(update_fields=['logo'])

	def test_admin_can_save_welcome_audio_and_clients_receive_current_settings(self):
		self.client.force_login(self.admin)
		response = self.client.post(reverse('admin_settings'), {
			'action': 'welcome_audio',
			'welcome_audio_enabled': 'on',
			'welcome_audio_message': 'Hello, {name}, welcome back.',
			'welcome_audio_language': 'fr-FR',
			'welcome_audio_voice': 'male',
			'welcome_audio_interval': '5',
		})
		self.assertRedirects(response, reverse('admin_settings'), fetch_redirect_response=False)

		settings_obj = WebsiteSettings.current()
		self.assertTrue(settings_obj.welcome_audio_enabled)
		self.assertEqual(settings_obj.welcome_audio_message, 'Hello, {name}, welcome back.')
		self.assertEqual(settings_obj.welcome_audio_language, 'fr-FR')
		self.assertEqual(settings_obj.welcome_audio_voice, 'male')
		self.assertEqual(settings_obj.welcome_audio_interval, 5)

		self.client.force_login(self.client_one)
		config = self.client.get(reverse('welcome_audio_settings'))
		self.assertEqual(config.status_code, 200)
		self.assertEqual(config.json(), {
			'enabled': True,
			'message': 'Hello, {name}, welcome back.',
			'language': 'fr-FR',
			'voice': 'male',
			'interval': 5,
		})

	def test_welcome_audio_message_requires_name_placeholder(self):
		self.client.force_login(self.admin)
		response = self.client.post(reverse('admin_settings'), {
			'action': 'welcome_audio',
			'welcome_audio_message': 'Welcome back.',
			'welcome_audio_language': 'en-US',
			'welcome_audio_voice': 'female',
			'welcome_audio_interval': '1',
		})
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Include {name}')
		self.assertEqual(
			WebsiteSettings.current().welcome_audio_message,
			'Welcome, {name}! We are happy to have you back.',
		)

	def test_testimonial_requires_consent_before_publication(self):
		section = PublicPageSection.objects.get(key='testimonials')
		self.client.force_login(self.admin)
		response = self.client.post(reverse('admin_public_page', args=[section.key]), {
			'display_name': 'Anonymous client',
			'body': 'The support helped me.',
			'display_order': 1,
			'is_published': 'on',
		})
		self.assertEqual(response.status_code, 200)
		self.assertFalse(PublicPageItem.objects.filter(section=section, is_published=True).exists())

	def test_assignment_schedule_is_enforced_and_late_submission_is_recorded(self):
		today = timezone.localdate()
		scheduled = Assignment.objects.create(
			client=self.client_one, created_by=self.admin, title='Scheduled work',
			due_date=today + timedelta(days=3), due_time=time(17, 0),
			start_date=today + timedelta(days=1), start_time=time(9, 0),
			is_published=True,
		)
		self.client.force_login(self.client_one)
		page = self.client.get(reverse('client_assignment', args=[scheduled.pk]))
		self.assertEqual(page.status_code, 200)
		self.assertEqual(page.context['assignment_status'], 'scheduled')
		self.client.post(reverse('client_assignment', args=[scheduled.pk]), {'action': 'start'})
		scheduled.refresh_from_db()
		self.assertIsNone(scheduled.started_at)

		closed = Assignment.objects.create(
			client=self.client_one, created_by=self.admin, title='Closed work',
			due_date=today - timedelta(days=1), due_time=time(9, 0), is_published=True,
		)
		self.client.post(reverse('client_assignment', args=[closed.pk]), {
			'action': 'submit', 'submission': 'This must not be accepted.',
		})
		closed.refresh_from_db()
		self.assertIsNone(closed.submitted_at)

		late = Assignment.objects.create(
			client=self.client_one, created_by=self.admin, title='Late work',
			due_date=today - timedelta(days=1), due_time=time(9, 0),
			allow_late_submissions=True, is_published=True,
		)
		accepted = self.client.post(reverse('client_assignment', args=[late.pk]), {
			'action': 'submit', 'submission': 'Submitted after the deadline.',
		})
		self.assertRedirects(accepted, reverse('client_assignment', args=[late.pk]), fetch_redirect_response=False)
		late.refresh_from_db()
		self.assertEqual(late.status, 'submitted')
		self.assertEqual(late.scheduling_status(), 'submitted')
		self.assertTrue(late.is_late)
		self.assertIsNotNone(late.submitted_at)

	def test_questionnaire_supports_sections_choice_types_and_rating_validation(self):
		clinic_form = ClinicForm.objects.create(title='Intake', created_by=self.admin, is_published=True)
		clinic_form.assigned_users.add(self.client_one)
		fields = [
			ClinicFormField.objects.create(form=clinic_form, label='Reason', field_type='radio', choices='Stress\nSleep', required=True, section='About you'),
			ClinicFormField.objects.create(form=clinic_form, label='Support', field_type='multiselect', choices='Individual\nGroup', required=True, section='About you'),
			ClinicFormField.objects.create(form=clinic_form, label='Consent', field_type='yesno', required=True, section='Consent'),
			ClinicFormField.objects.create(form=clinic_form, label='Mood', field_type='rating', required=True, section='Consent'),
		]
		valid = build_submission_form(clinic_form, {
			f'field_{fields[0].pk}': 'Stress',
			f'field_{fields[1].pk}': ['Individual', 'Group'],
			f'field_{fields[2].pk}': 'yes',
			f'field_{fields[3].pk}': '4',
		})
		self.assertTrue(valid.is_valid(), valid.errors)
		invalid = build_submission_form(clinic_form, {
			f'field_{fields[0].pk}': 'Unknown',
			f'field_{fields[1].pk}': ['Unknown'],
			f'field_{fields[2].pk}': 'maybe',
			f'field_{fields[3].pk}': '8',
		})
		self.assertFalse(invalid.is_valid())

	def test_client_can_only_view_own_records(self):
		Appointment.objects.create(user=self.client_one, date='2026-10-10', time='10:00')
		self.client.force_login(self.client_two)
		response = self.client.get(reverse('appointments'))
		self.assertEqual(response.status_code, 200)
		self.assertEqual(list(response.context['appointments']), [])

	def test_client_can_message_staff_and_staff_cannot_open_unrelated_thread(self):
		self.client.force_login(self.client_one)
		sent = self.client.post(reverse('contact'), {
			'recipient': self.staff.pk,
			'subject': 'Appointment question',
			'message': 'Could you share availability?',
		})
		self.assertRedirects(sent, reverse('contact'), fetch_redirect_response=False)

		self.client.force_login(self.staff)
		inbox = self.client.get(reverse('admin_messages'))
		self.assertEqual(inbox.status_code, 200)
		thread = self.client.get(reverse('admin_message_detail', args=[self.client_one.pk]))
		self.assertEqual(thread.status_code, 200)
		unrelated_thread = self.client.get(reverse('admin_message_detail', args=[self.client_two.pk]))
		self.assertRedirects(unrelated_thread, reverse('admin_messages'), fetch_redirect_response=False)

		self.client.force_login(self.client_two)
		forbidden_inbox = self.client.get(reverse('admin_messages'))
		self.assertEqual(forbidden_inbox.status_code, 403)

	def test_chat_reply_edit_delete_and_thread_access(self):
		original = Message.objects.create(
			sender=self.client_one, recipient=self.staff, content='First message'
		)
		self.client.force_login(self.staff)
		thread = self.client.get(reverse('admin_message_detail', args=[self.client_one.pk]))
		self.assertEqual(thread.status_code, 200)
		replied = self.client.post(reverse('admin_message_detail', args=[self.client_one.pk]), {
			'recipient': self.client_one.pk, 'subject': '', 'content': 'A reply', 'reply_to': original.pk,
		})
		self.assertRedirects(replied, reverse('admin_message_detail', args=[self.client_one.pk]), fetch_redirect_response=False)
		reply = Message.objects.get(sender=self.staff, recipient=self.client_one)
		self.assertEqual(reply.reply_to_id, original.pk)
		self.client.post(reverse('admin_message_detail', args=[self.client_one.pk]), {
			'action': 'edit_message', 'message_id': reply.pk, 'content': 'Edited reply',
		})
		reply.refresh_from_db()
		self.assertEqual(reply.content, 'Edited reply')
		self.assertIsNotNone(reply.edited_at)
		forbidden_delete = self.client.post(reverse('admin_message_detail', args=[self.client_one.pk]), {
			'action': 'delete_message', 'message_id': original.pk,
		})
		self.assertEqual(forbidden_delete.status_code, 403)
		self.assertTrue(Message.objects.filter(pk=original.pk).exists())
		self.client.force_login(self.client_one)
		self.client.post(reverse('contact'), {'action': 'delete_message', 'message_id': original.pk})
		self.assertFalse(Message.objects.filter(pk=original.pk).exists())
		self.client.force_login(self.client_two)
		self.assertEqual(self.client.post(reverse('admin_message_detail', args=[self.client_one.pk]), {
			'action': 'delete_message', 'message_id': reply.pk,
		}).status_code, 403)

	def test_staff_can_archive_restore_and_delete_only_their_client_thread(self):
		staff_two = User.objects.create_user(
			username='clinic-staff-two', email='staff-two@example.test',
			password='StrongPass123!', is_staff=True,
		)
		staff_message = Message.objects.create(
			sender=self.staff, recipient=self.client_one, content='Staff message',
		)
		other_staff_message = Message.objects.create(
			sender=staff_two, recipient=self.client_one, content='Other staff message',
		)
		self.client.force_login(self.staff)
		detail_url = reverse('admin_message_detail', args=[self.client_one.pk])

		archived = self.client.post(detail_url, {'action': 'archive_conversation'})
		self.assertRedirects(archived, reverse('admin_messages'), fetch_redirect_response=False)
		self.assertTrue(ChatPreference.objects.get(user=self.staff, contact=self.client_one).is_archived)
		self.assertNotContains(self.client.get(reverse('admin_messages')), self.client_one.username)
		archived_inbox = self.client.get(reverse('admin_messages') + '?view=archived')
		self.assertContains(archived_inbox, self.client_one.username)

		self.client.post(detail_url, {'action': 'archive_conversation'})
		self.assertFalse(ChatPreference.objects.get(user=self.staff, contact=self.client_one).is_archived)
		self.client.post(detail_url, {'action': 'delete_conversation'})
		self.assertFalse(Message.objects.filter(pk=staff_message.pk).exists())
		self.assertTrue(Message.objects.filter(pk=other_staff_message.pk).exists())

	def test_client_can_archive_and_delete_private_conversation(self):
		Message.objects.create(sender=self.client_one, recipient=self.staff, content='Client message')
		self.client.force_login(self.client_one)
		self.client.post(reverse('contact'), {'action': 'archive_conversation'})
		preference = ChatPreference.objects.get(user=self.client_one, contact=self.client_one)
		self.assertTrue(preference.is_archived)
		self.client.post(reverse('contact'), {'action': 'delete_conversation'})
		self.assertFalse(Message.objects.filter(sender=self.client_one, recipient__is_staff=True).exists())
		preference.refresh_from_db()
		self.assertFalse(preference.is_archived)

	def test_staff_cannot_delete_its_account_using_client_settings_action(self):
		self.client.force_login(self.staff)
		response = self.client.post(reverse('settings'), {
			'action': 'delete_account',
			'password': 'StrongPass123!',
			'confirm_delete': 'on',
		})
		self.assertEqual(response.status_code, 403)
		self.assertTrue(User.objects.filter(pk=self.staff.pk).exists())

	def test_admin_portal_routes_render(self):
		self.client.force_login(self.admin)
		admin_index = self.client.get(reverse('admin:index'))
		self.assertEqual(admin_index.status_code, 200)
		self.assertContains(admin_index, reverse('admin_dashboard'))
		for route_name in (
			'admin_dashboard', 'admin_users', 'admin_appointments', 'admin_assessments',
			'admin_forms', 'admin_announcements', 'admin_messages', 'admin_settings',
			'admin_staff', 'admin_assignments',
		):
			with self.subTest(route=route_name):
				self.assertEqual(self.client.get(reverse(route_name)).status_code, 200)

	def test_screenshot_client_pages_render_for_signed_in_client(self):
		self.client.force_login(self.client_one)
		self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
		self.assertEqual(self.client.get(reverse('appointments')).status_code, 200)

	def test_client_appointment_request_and_cancel_are_saved(self):
		self.client.force_login(self.client_one)
		appointment_date = timezone.localdate() + timedelta(days=2)
		created = self.client.post(reverse('appointments'), {
			'title': 'Initial consultation',
			'date': appointment_date.isoformat(),
			'time': '10:30',
			'clinician': 'Clinic team',
			'notes': 'First visit',
		})
		self.assertRedirects(created, reverse('appointments'), fetch_redirect_response=False)
		appointment = Appointment.objects.get(user=self.client_one)
		self.assertEqual(appointment.status, 'requested')

		cancelled = self.client.post(reverse('appointments'), {
			'action': 'cancel', 'appointment_id': appointment.pk,
		})
		self.assertRedirects(cancelled, reverse('appointments'), fetch_redirect_response=False)
		appointment.refresh_from_db()
		self.assertEqual(appointment.status, 'cancelled')

	def test_admin_can_update_appointment_status(self):
		appointment = Appointment.objects.create(
			user=self.client_one,
			date=timezone.localdate() + timedelta(days=1),
			time='11:00',
		)
		self.client.force_login(self.admin)
		response = self.client.post(reverse('admin_appointments'), {
			'appointment_id': appointment.pk,
			'status': 'confirmed',
			'clinician': appointment.clinician,
			'notes': appointment.notes,
		})
		self.assertRedirects(response, reverse('admin_appointments'), fetch_redirect_response=False)
		appointment.refresh_from_db()
		self.assertEqual(appointment.status, 'confirmed')

	def test_admin_dashboard_notifies_and_can_reschedule_or_reject_appointment(self):
		appointment = Appointment.objects.create(
			user=self.client_one,
			date=timezone.localdate() + timedelta(days=3),
			time='09:00',
			title='Initial consultation',
		)
		self.client.force_login(self.admin)
		dashboard = self.client.get(reverse('admin_dashboard'))
		self.assertContains(dashboard, 'New appointment requests')
		self.assertContains(dashboard, self.client_one.get_full_name() or self.client_one.username)
		new_date = timezone.localdate() + timedelta(days=5)
		rescheduled = self.client.post(reverse('admin_appointments'), {
			'action': 'reschedule', 'appointment_id': appointment.pk,
			'title': appointment.title, 'date': new_date.isoformat(), 'time': '14:30',
			'clinician': appointment.clinician, 'notes': appointment.notes,
		})
		self.assertRedirects(rescheduled, reverse('admin_appointments'), fetch_redirect_response=False)
		appointment.refresh_from_db()
		self.assertEqual(appointment.date, new_date)
		self.assertEqual(appointment.time.strftime('%H:%M'), '14:30')
		rejected = self.client.post(reverse('admin_appointments'), {
			'appointment_id': appointment.pk, 'status': 'rejected',
			'clinician': appointment.clinician, 'notes': appointment.notes,
		})
		self.assertRedirects(rejected, reverse('admin_appointments'), fetch_redirect_response=False)
		appointment.refresh_from_db()
		self.assertEqual(appointment.status, 'rejected')
		self.client.force_login(self.client_one)
		client_appointments = self.client.get(reverse('appointments'))
		self.assertContains(client_appointments, 'Rejected')

	def test_appointment_status_notifications_are_private_and_mark_read(self):
		appointment = Appointment.objects.create(
			user=self.client_one,
			date=timezone.localdate() + timedelta(days=3),
			time='09:30',
		)
		self.client.force_login(self.admin)
		self.client.post(reverse('admin_appointments'), {
			'appointment_id': appointment.pk,
			'status': 'confirmed',
			'clinician': appointment.clinician,
			'notes': appointment.notes,
		})
		notification = ClinicNotification.objects.get(user=self.client_one, appointment=appointment)
		self.assertFalse(notification.is_read)
		self.client.force_login(self.client_two)
		self.assertEqual(self.client.get(reverse('appointments')).context['appointment_notifications'], [])
		self.client.force_login(self.client_one)
		response = self.client.get(reverse('appointments'))
		self.assertContains(response, 'Appointment confirmed')
		notification.refresh_from_db()
		self.assertTrue(notification.is_read)

	def test_client_quiz_publish_submit_auto_grade_and_secure_results(self):
		self.client.force_login(self.admin)
		quiz_data = {
			'title': 'Coping skills check-in',
			'description': 'A short skills quiz.',
			'assigned_users': [self.client_one.pk],
			'due_date': '',
			'status': 'published',
			'questions_json': '[{"prompt":"Choose the grounding skill","type":"multiple_choice","options":["5-4-3-2-1","Avoidance"],"correct_answers":["5-4-3-2-1"],"points":2},{"prompt":"Select supportive habits","type":"checkboxes","options":["Sleep routine","Isolation"],"correct_answers":["Sleep routine"],"points":2}]',
		}
		created = self.client.post(reverse('admin_assessments'), quiz_data)
		self.assertRedirects(created, reverse('admin_assessments'), fetch_redirect_response=False)
		quiz = ClientAssessment.objects.get(title='Coping skills check-in')
		submission = ClientAssessmentSubmission.objects.get(assessment=quiz, user=self.client_one)
		self.client.force_login(self.client_two)
		self.assertEqual(self.client.get(reverse('take_client_assessment', args=[submission.pk])).status_code, 404)
		self.assertEqual(self.client.get(reverse('client_assessment_result', args=[submission.pk])).status_code, 404)
		self.client.force_login(self.client_one)
		self.assertEqual(self.client.get(reverse('take_client_assessment', args=[submission.pk])).status_code, 200)
		finished = self.client.post(reverse('take_client_assessment', args=[submission.pk]), {
			f'question_{quiz.questions.first().pk}': '5-4-3-2-1',
			f'question_{quiz.questions.last().pk}': ['Sleep routine'],
		})
		self.assertRedirects(finished, reverse('client_assessment_result', args=[submission.pk]), fetch_redirect_response=False)
		submission.refresh_from_db()
		self.assertEqual(submission.status, 'graded')
		self.assertEqual(submission.score, 4)
		self.assertEqual(str(submission.percentage), '100.00')
		self.assertEqual(ClientAssessmentAnswer.objects.filter(submission=submission, is_correct=True).count(), 2)
		self.assertContains(self.client.get(reverse('client_assessment_result', args=[submission.pk])), '4 / 4')
		self.client.force_login(self.admin)
		self.assertEqual(self.client.get(reverse('admin_assessment_results', args=[quiz.pk])).status_code, 200)

	def test_assessment_builder_rejects_more_than_ten_questions(self):
		form = ClientAssessmentBuilderForm(data={
			'title': 'Too many questions',
			'description': '',
			'assigned_users': [self.client_one.pk],
			'due_date': '',
			'status': 'draft',
			'questions_json': json.dumps([
				{'prompt': f'Question {index}', 'type': 'short_answer', 'options': [], 'correct_answers': [], 'points': 1}
				for index in range(11)
			]),
		})
		self.assertFalse(form.is_valid())
		self.assertIn('questions_json', form.errors)

	def test_login_displays_forgot_password_link(self):
		response = self.client.get(reverse('login'))
		self.assertContains(response, reverse('password_reset'))
