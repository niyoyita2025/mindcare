"""Tests for the homepage structure, the client portal menu and pages, and the public inquiry form."""

import html
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Assessment, Assignment, ClinicForm, ClinicFormResponse, PublicInquiry, PublicPageItem,
    PublicPageSection, WebsiteSettings, WellnessCheckIn,
)

User = get_user_model()
PASSWORD = 'StrongPass123!'

HOMEPAGE_ORDER = [
    'Why Choose MindCare Haven?',
    'How We Can Support You',
    "Let's Talk About Mental Health",
    'Knowledge That Supports Your Journey',
    'Take a Moment for Your Mental Well-being',
    'The Unmasking Project',
    'Creating Change, One Community at a Time',
    'Together, We Can Make a Difference.',
    'Join the MindCare Haven Community',
    "You Don't Have to Face Everything Alone.",
    'Your Journey Towards Better Mental Well-being Starts Here.',
]


class HomepageStructureTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()

    def test_seed_migration_creates_brief_sections_with_items(self):
        for key in ['welcome', 'why', 'services', 'awareness', 'assess', 'unmasking', 'community', 'join', 'wellness']:
            section = PublicPageSection.objects.get(key=key)
            self.assertTrue(section.is_published, key)
        self.assertEqual(PublicPageSection.objects.get(key='why').items.count(), 6)
        self.assertEqual(PublicPageSection.objects.get(key='services').items.count(), 6)
        self.assertEqual(PublicPageSection.objects.get(key='awareness').items.count(), 4)
        self.assertEqual(PublicPageSection.objects.get(key='community').items.count(), 4)

    def test_homepage_shows_brief_sections_in_order(self):
        response = self.client.get(reverse('startpage'))
        self.assertEqual(response.status_code, 200)
        content = html.unescape(response.content.decode())
        positions = []
        for heading in HOMEPAGE_ORDER:
            self.assertIn(heading, content, heading)
            positions.append(content.index(heading))
        self.assertEqual(positions, sorted(positions), 'sections must follow the brief order')

    def test_homepage_safety_notice_and_hero_buttons_are_shown(self):
        content = self.client.get(reverse('startpage')).content.decode()
        self.assertIn('not medical diagnoses', content)
        self.assertIn('Be Seen. Be Heard. Be You.', content)
        self.assertIn('Start Free Self-Check', content)

    def test_unpublished_section_is_hidden(self):
        PublicPageSection.objects.filter(key='community').update(is_published=False)
        content = self.client.get(reverse('startpage')).content.decode()
        self.assertNotIn('Creating Change, One Community at a Time', content)

    def test_partners_section_shows_categories_not_named_partners(self):
        content = html.unescape(self.client.get(reverse('startpage')).content.decode())
        self.assertIn('Mental Health Professionals', content)
        self.assertIn('Corporate and Social Impact Partners', content)
        self.assertIn('Only organizations that have formally agreed', content)

    def test_unmasking_page_renders_section_content(self):
        response = self.client.get(reverse('public_unmasking'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Beyond the Mask. Towards Understanding.')
        self.assertContains(response, 'Breaking Mental Health Stigma')


class PublicInquiryTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()

    def test_visitor_can_send_inquiry_without_account(self):
        response = self.client.post(reverse('submit_public_inquiry'), {
            'name': 'Test Visitor',
            'email': 'visitor@example.test',
            'phone': '',
            'message': 'I would like to know more about support.',
            'consent_to_contact': 'on',
        })
        self.assertRedirects(response, reverse('startpage') + '#contact', fetch_redirect_response=False)
        inquiry = PublicInquiry.objects.get()
        self.assertEqual(inquiry.email, 'visitor@example.test')
        self.assertFalse(inquiry.is_handled)

    def test_inquiry_requires_consent(self):
        self.client.post(reverse('submit_public_inquiry'), {
            'name': 'No Consent',
            'email': 'noconsent@example.test',
            'message': 'Hello',
        })
        self.assertFalse(PublicInquiry.objects.exists())

    def test_inquiry_endpoint_rejects_get(self):
        self.assertEqual(self.client.get(reverse('submit_public_inquiry')).status_code, 405)

    def test_homepage_contains_contact_form_pointing_to_endpoint(self):
        content = self.client.get(reverse('startpage')).content.decode()
        self.assertIn(reverse('submit_public_inquiry'), content)
        self.assertIn('name="consent_to_contact"', content)


class ClientPortalTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.owner = User.objects.create_user(
            username='client-owner', email='owner@example.test', password=PASSWORD, first_name='Amina',
        )
        self.other = User.objects.create_user(
            username='client-other', email='other@example.test', password=PASSWORD,
        )
        self.staff = User.objects.create_user(
            username='clinic-staff', email='staff@example.test', password=PASSWORD, is_staff=True,
        )

    def test_client_menu_matches_brief(self):
        self.client.force_login(self.owner)
        content = self.client.get(reverse('dashboard')).content.decode()
        for label in [
            'My assessment results', 'My forms',
            'Profile &amp; Settings', 'Messages', 'Resources', 'Appointments',
        ]:
            self.assertIn(label, content, label)

    def test_client_pages_require_login(self):
        for name in ['client_assignments', 'client_wellness', 'client_help']:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn('/login/', response['Location'], name)

    def test_assignments_list_only_shows_own_published_assignments(self):
        due = timezone.localdate() + timedelta(days=3)
        mine = Assignment.objects.create(
            client=self.owner, created_by=self.staff, title='Mine workbook', due_date=due, is_published=True,
        )
        Assignment.objects.create(
            client=self.other, created_by=self.staff, title='Not for you', due_date=due, is_published=True,
        )
        Assignment.objects.create(
            client=self.owner, created_by=self.staff, title='Draft only', due_date=due, is_published=False,
        )
        self.client.force_login(self.owner)
        response = self.client.get(reverse('client_assignments'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, mine.title)
        self.assertNotContains(response, 'Not for you')
        self.assertNotContains(response, 'Draft only')
        self.assertEqual(response.context['open_assignments'], [mine])

    def test_overdue_assignment_is_counted(self):
        Assignment.objects.create(
            client=self.owner, created_by=self.staff, title='Late one',
            due_date=timezone.localdate() - timedelta(days=2), is_published=True,
        )
        self.client.force_login(self.owner)
        response = self.client.get(reverse('client_assignments'))
        self.assertEqual(response.context['overdue_count'], 1)

    def test_wellness_checkin_saves_once_per_day(self):
        self.client.force_login(self.owner)
        payload = {'mood': 4, 'stress': 2, 'reflection': 'Calmer today.'}
        response = self.client.post(reverse('client_wellness'), payload)
        self.assertRedirects(response, reverse('client_wellness'), fetch_redirect_response=False)
        self.client.post(reverse('client_wellness'), {'mood': 5, 'stress': 1, 'reflection': 'Better.'})
        checkins = WellnessCheckIn.objects.filter(user=self.owner)
        self.assertEqual(checkins.count(), 1)
        self.assertEqual(checkins.get().mood, 5)

    def test_wellness_page_shows_coping_strategies(self):
        self.client.force_login(self.owner)
        content = self.client.get(reverse('client_wellness')).content.decode()
        self.assertIn('Breathe slowly', content)

    def test_help_page_shows_urgent_help_numbers(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse('client_help'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Need urgent help in Rwanda?')
        self.assertContains(response, 'Support is provided by qualified clinicians')

    def test_dashboard_forms_card_counts_only_forms_needing_response(self):
        answered = ClinicForm.objects.create(title='Answered form', created_by=self.staff, is_published=True)
        ClinicForm.objects.create(title='Open form', created_by=self.staff, is_published=True)
        ClinicFormResponse.objects.create(form=answered, user=self.owner)
        self.client.force_login(self.owner)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['forms_needing_attention'], 1)

    def test_dashboard_assessment_card_counts_completed_self_screenings(self):
        Assessment.objects.create(
            user=self.owner, assessment_type='anxiety', score=7, max_score=21, result='Mild',
        )
        Assessment.objects.create(
            user=self.owner, assessment_type='depression', score=12, max_score=27, result='Moderate',
        )
        self.client.force_login(self.owner)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['assessment_count'], 2)

    def test_dashboard_welcome_text_matches_brief(self):
        self.client.force_login(self.owner)
        content = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('Take care of your mind', content)
        self.assertIn('You are not alone', html.unescape(content))


class SocialLinksAndInnovationTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()

    def test_published_social_link_appears_in_footer(self):
        from .models import SocialLink
        SocialLink.objects.create(platform='facebook', url='https://facebook.com/mindcarehaven', is_published=True)
        content = self.client.get(reverse('startpage')).content.decode()
        self.assertIn('https://facebook.com/mindcarehaven', content)
        self.assertIn('Follow us', content)

    def test_unpublished_social_link_is_hidden(self):
        from .models import SocialLink
        SocialLink.objects.create(platform='instagram', url='https://instagram.com/hidden', is_published=False)
        content = self.client.get(reverse('startpage')).content.decode()
        self.assertNotIn('https://instagram.com/hidden', content)

    def test_social_link_icon_matches_platform(self):
        from .models import SocialLink
        link = SocialLink(platform='youtube', url='https://youtube.com/@mindcare')
        self.assertIn('fa-youtube', link.icon_class)

    def test_innovation_page_lists_ai_iot_ml_cards(self):
        response = self.client.get(reverse('public_innovation'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Artificial intelligence (AI)')
        self.assertContains(response, 'Internet of Things (IoT)')
        self.assertContains(response, 'Machine learning (ML)')

    def test_header_links_to_innovation_page(self):
        content = self.client.get(reverse('startpage')).content.decode()
        self.assertIn(reverse('public_innovation'), content)

    def test_admin_can_open_social_link_list(self):
        from django.contrib.auth import get_user_model
        admin_user = get_user_model().objects.create_superuser(
            username='social-admin', email='social@example.test', password=PASSWORD,
        )
        self.client.force_login(admin_user)
        response = self.client.get('/clinic-console/Clinic/sociallink/')
        self.assertEqual(response.status_code, 200)


class AdminSidebarTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.admin_user = User.objects.create_superuser(
            username='sidebar-admin', email='sidebar@example.test', password=PASSWORD,
        )

    def test_admin_sidebar_is_grouped_into_sections(self):
        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 200)
        for heading in ['Operations', 'Content management', 'Team &amp; account']:
            self.assertContains(response, heading)
        self.assertContains(response, reverse('admin_forms'))
        self.assertContains(response, reverse('admin_public_pages'))

    def test_admin_pages_still_load_from_sidebar_links(self):
        self.client.force_login(self.admin_user)
        # The public-pages entry redirects to its first section by design.
        self.assertEqual(self.client.get(reverse('admin_public_pages')).status_code, 302)
        for name in ['admin_users', 'admin_messages', 'admin_forms',
                     'admin_assessments', 'admin_assignments', 'admin_announcements', 'admin_staff',
                     'admin_settings', 'admin_dashboard_content', 'admin_appointments', 'admin_activity']:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)


class HomeCarouselTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()

    def _png(self, name):
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        buffer = io.BytesIO()
        Image.new('RGB', (20, 10), (30, 120, 110)).save(buffer, format='PNG')
        return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')

    def test_only_active_images_show_in_saved_order(self):
        from .models import HomeImage
        HomeImage.objects.create(title='Second', display_order=2, image=self._png('b.png'), is_active=True)
        HomeImage.objects.create(title='First', display_order=1, image=self._png('a.png'), is_active=True)
        HomeImage.objects.create(title='Hidden', display_order=0, image=self._png('c.png'), is_active=False)
        content = self.client.get(reverse('startpage')).content.decode()
        self.assertIn('data-carousel', content)
        self.assertNotIn('Hidden', content)
        self.assertLess(content.index('>First<'), content.index('>Second<'))

    def test_carousel_is_hidden_when_no_active_images(self):
        content = self.client.get(reverse('startpage')).content.decode()
        self.assertNotIn('data-carousel', content)

    def test_admin_can_open_homepage_image_list(self):
        from django.contrib.auth import get_user_model
        admin_user = get_user_model().objects.create_superuser(
            username='carousel-admin', email='carousel@example.test', password=PASSWORD,
        )
        self.client.force_login(admin_user)
        self.assertEqual(self.client.get('/clinic-console/Clinic/homeimage/').status_code, 200)


class DashboardRedesignTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.client_one = User.objects.create_user(username='dash-one', email='d1@example.test', password=PASSWORD, first_name='Robert')
        self.client_two = User.objects.create_user(username='dash-two', email='d2@example.test', password=PASSWORD, first_name='Grace')
        self.admin_user = User.objects.create_superuser(username='dash-admin', email='da@example.test', password=PASSWORD)

    def test_client_dashboard_renders_with_new_layout(self):
        self.client.force_login(self.client_one)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Take care of your mind')
        self.assertContains(response, 'My next appointment')
        self.assertContains(response, 'Wellness progress')

    def test_client_dashboard_never_shows_another_clients_messages(self):
        from .models import Message
        staff = User.objects.create_user(username='dash-staff', email='ds@example.test', password=PASSWORD, is_staff=True)
        Message.objects.create(sender=staff, recipient=self.client_one, content='note for robert only')
        Message.objects.create(sender=staff, recipient=self.client_two, content='note for grace only')
        self.client.force_login(self.client_one)
        content = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('note for robert only', content)
        self.assertNotIn('note for grace only', content)

    def test_admin_dashboard_renders_with_new_layout(self):
        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Welcome to MindCare Haven Admin Panel')
        self.assertContains(response, 'Quick actions')


class ClientAssessmentsPageTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.client_user = User.objects.create_user(username='ca-client', email='ca@example.test', password=PASSWORD)
        self.other_user = User.objects.create_user(username='ca-other', email='cb@example.test', password=PASSWORD)
        self.staff = User.objects.create_user(username='ca-staff', email='cs@example.test', password=PASSWORD, is_staff=True)

    def _assign(self, title, status, user):
        from .models import ClientAssessment, ClientAssessmentSubmission
        assessment = ClientAssessment.objects.create(title=title, created_by=self.staff, status='published')
        assessment.assigned_users.add(user)
        return ClientAssessmentSubmission.objects.create(assessment=assessment, user=user, status=status)

    def test_page_shows_only_own_assessments_and_real_counts(self):
        self._assign('Anxiety check for me', 'graded', self.client_user)
        self._assign('Stress check for me', 'assigned', self.client_user)
        self._assign('Not for this client', 'assigned', self.other_user)
        self.client.force_login(self.client_user)
        response = self.client.get(reverse('client_assessments'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Anxiety check for me')
        self.assertContains(response, 'Stress check for me')
        self.assertNotContains(response, 'Not for this client')
        totals = response.context['assessment_totals']
        self.assertEqual((totals['total'], totals['completed'], totals['pending']), (2, 1, 1))
        self.assertEqual(totals['overall_percent'], 50)


class ClientMessagesPageTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.client_user = User.objects.create_user(username='cm-client', email='cm@example.test', password=PASSWORD)
        self.staff = User.objects.create_user(username='cm-staff', email='cs2@example.test', password=PASSWORD, is_staff=True)

    def test_messages_page_counts_unread_then_marks_them_read(self):
        from .models import Message
        Message.objects.create(sender=self.staff, recipient=self.client_user, content='Your results are ready.')
        self.client.force_login(self.client_user)
        response = self.client.get(reverse('contact'))
        self.assertEqual(response.status_code, 200)
        totals = response.context['message_totals']
        self.assertEqual((totals['total'], totals['unread'], totals['read']), (1, 1, 0))
        self.assertContains(response, 'Unread messages')
        self.assertFalse(Message.objects.get(recipient=self.client_user).is_read is False)


class HealthResourcesPageTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.client_user = User.objects.create_user(username='hr-client', email='hr@example.test', password=PASSWORD)
        self.staff = User.objects.create_user(username='hr-staff', email='hs@example.test', password=PASSWORD, is_staff=True)

    def test_resources_filter_by_category_and_only_show_shared_items(self):
        from .models import DashboardContent
        DashboardContent.objects.create(title='Breathing article', body='Slow breaths.', category='article', shared=True, active=True, user=self.staff)
        DashboardContent.objects.create(title='Calm guide', body='A guide.', category='guide', shared=True, active=True, user=self.staff)
        DashboardContent.objects.create(title='Private note', body='Only for someone else.', category='article', shared=False, active=True, user=self.staff)
        self.client.force_login(self.client_user)
        response = self.client.get(reverse('resources'))
        self.assertContains(response, 'Breathing article')
        self.assertContains(response, 'Calm guide')
        self.assertNotContains(response, 'Private note')
        filtered = self.client.get(reverse('resources') + '?category=guide')
        self.assertContains(filtered, 'Calm guide')
        self.assertNotContains(filtered, 'Breathing article')


class ClientFormsPageTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.client_user = User.objects.create_user(username='mf-client', email='mf@example.test', password=PASSWORD)
        self.staff = User.objects.create_user(username='mf-staff', email='ms@example.test', password=PASSWORD, is_staff=True)

    def test_forms_show_completed_status_and_fill_links(self):
        from .models import ClinicForm, ClinicFormResponse
        done = ClinicForm.objects.create(title='Intake form', created_by=self.staff, is_published=True)
        ClinicForm.objects.create(title='Feedback form', created_by=self.staff, is_published=True)
        ClinicFormResponse.objects.create(form=done, user=self.client_user)
        self.client.force_login(self.client_user)
        response = self.client.get(reverse('client_forms'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.context['form_totals']['available'], response.context['form_totals']['completed']), (2, 1))
        self.assertContains(response, 'Fill form')
        self.assertContains(response, 'View response')


class ProfileSettingsPageTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.client_user = User.objects.create_user(username='ps-client', email='ps@example.test', password=PASSWORD)

    def test_settings_page_loads_with_banner_and_sections(self):
        self.client.force_login(self.client_user)
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'ps-banner')
        self.assertContains(response, 'Profile Information')
        self.assertContains(response, 'Security Settings')


class ClientSidebarTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.client_user = User.objects.create_user(username='sb-client', email='sb@example.test', password=PASSWORD)

    def test_removed_client_links_are_not_in_the_sidebar(self):
        self.client.force_login(self.client_user)
        html = self.client.get(reverse('dashboard')).content.decode()
        sidebar = html[html.index('portal-side-nav'):html.index('</nav>', html.index('portal-side-nav'))]
        self.assertNotIn('My assignments', sidebar)
        self.assertNotIn('My mental wellness', sidebar)
        self.assertNotIn('Get help', sidebar)
        self.assertIn('My assessment results', sidebar)


class AdminSidebarGroupsTests(TestCase):
    def setUp(self):
        WebsiteSettings.current()
        self.admin_user = User.objects.create_superuser(username='grp-admin', email='grp@example.test', password=PASSWORD)

    def test_admin_sidebar_has_the_requested_groups_and_links(self):
        self.client.force_login(self.admin_user)
        html = self.client.get(reverse('admin_dashboard')).content.decode()
        nav = html[html.index('portal-side-nav'):html.index('</nav>', html.index('portal-side-nav'))]
        for group in ['Operations', 'Content management', 'Team &amp; account']:
            self.assertIn(group, nav)
        for label in ['Appointments', 'Messages', 'Homepage images', 'Mood check-ins', 'Activity time',
                      'Resources &amp; articles', 'Forms', 'Assessments', 'Assignments', 'Announcements',
                      'Staff', 'Account security', 'System console']:
            self.assertIn(label, nav, label)
