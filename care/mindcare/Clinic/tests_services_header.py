from datetime import timedelta
from urllib.parse import unquote

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Appointment, PublicPageItem, PublicPageSection

User = get_user_model()
PASSWORD = 'StrongPass!123'


def care_section():
    section, _ = PublicPageSection.objects.get_or_create(
        key='care', defaults={'heading': 'Our Services', 'is_published': True},
    )
    return section


def make_service(**overrides):
    values = {
        'section': care_section(),
        'title': 'Anxiety Counselling',
        'category': 'Counselling',
        'description': 'Structured support for worry and stress.',
        'benefits': 'Practical coping skills\nFewer anxious days',
        'who_for': 'Adults who feel overwhelmed by worry.',
        'how_it_works': 'A short intake, then weekly sessions.',
        'faqs': 'How long is a session? | About fifty minutes.\nIs it confidential? | Yes, within legal limits.',
        'contact_info': 'Call the clinic desk on weekdays.',
        'is_published': True,
    }
    values.update(overrides)
    return PublicPageItem.objects.create(**values)


class HeaderNavigationTests(TestCase):
    def test_logged_out_nav_order(self):
        html = self.client.get(reverse('startpage')).content.decode()
        nav = html[html.index('id="site-main-nav"'):]
        nav = nav[:nav.index('</nav>')]
        labels = ['>About Us<', '>Services<', '>Mental Health Assessments<']
        positions = [nav.index(label) for label in labels]
        self.assertEqual(positions, sorted(positions))
        for removed in ['>Home<', '>Forms<', '>Resources<']:
            self.assertNotIn(removed, nav)
        # Login sits beside the language selector, outside the nav.
        self.assertIn('class="site-nav-login', html)
        self.assertGreater(html.index('class="site-nav-login'), html.index('site-header-nav'))

    def test_tagline_is_shown_in_brand(self):
        self.assertContains(self.client.get(reverse('startpage')), 'A Safe Space to Heal, Grow and Thrive.')

    def test_active_link_is_highlighted(self):
        self.assertContains(
            self.client.get(reverse('public_services')),
            'class="site-account-menu site-more-menu is-active"',
        )

    def test_client_dropdown_items(self):
        user = User.objects.create_user(username='hdr-client', email='hdr@example.test', password=PASSWORD, first_name='Ada')
        self.client.force_login(user)
        html = self.client.get(reverse('public_services')).content.decode()
        panel = html[html.index('class="site-account-panel"', html.index('acct-summary-copy')):]
        panel = panel[:panel.index('</details>')]
        for label in ['My Profile', 'My Dashboard', 'My Appointments', 'My Assessments', 'My Results', 'My Messages', 'Settings', 'Logout']:
            self.assertIn(f'>{label}</a>', panel)
        self.assertNotIn('Admin Dashboard', panel)

    def test_superuser_dropdown_shows_admin_items(self):
        admin = User.objects.create_superuser(username='hdr-admin', email='hdra@example.test', password=PASSWORD)
        self.client.force_login(admin)
        html = self.client.get(reverse('public_services')).content.decode()
        panel = html[html.index('class="site-account-panel"', html.index('acct-summary-copy')):]
        panel = panel[:panel.index('</details>')]
        self.assertIn('>Admin Dashboard</a>', panel)
        self.assertIn('>Services management</a>', panel)
        self.assertNotIn('>My Appointments</a>', panel)

    def test_single_logout_entry_in_header(self):
        user = User.objects.create_user(username='hdr-once', email='hdro@example.test', password=PASSWORD)
        self.client.force_login(user)
        html = self.client.get(reverse('public_services')).content.decode()
        header = html[html.index('<header class="site-header">'):html.index('</header>')]
        self.assertEqual(header.count('Logout</a>'), 1)

    def test_assessment_link_still_works(self):
        response = self.client.get(reverse('mental_tests'))
        self.assertEqual(response.status_code, 200)


class ServiceCardTests(TestCase):
    def setUp(self):
        self.service = make_service()
        make_service(title='Hidden Service', is_published=False)

    def test_no_book_this_service_button(self):
        self.assertNotContains(self.client.get(reverse('public_services')), 'Book this service')
        self.assertNotContains(self.client.get(reverse('startpage')), 'Book this service')

    def test_learn_more_points_to_detail_page(self):
        response = self.client.get(reverse('public_services'))
        self.assertContains(response, 'Learn More')
        self.assertContains(response, reverse('service_detail', kwargs={'slug': self.service.slug}))

    def test_unpublished_service_not_listed(self):
        self.assertNotContains(self.client.get(reverse('public_services')), 'Hidden Service')


class ServiceDetailTests(TestCase):
    def setUp(self):
        self.service = make_service()

    def test_detail_page_content(self):
        response = self.client.get(reverse('service_detail', kwargs={'slug': self.service.slug}))
        self.assertEqual(response.status_code, 200)
        for text in [
            'Anxiety Counselling', 'Practical coping skills', 'Adults who feel overwhelmed',
            'A short intake, then weekly sessions.', 'How long is a session?', 'About fifty minutes.',
            'Call the clinic desk on weekdays.', 'Book an Appointment',
        ]:
            self.assertContains(response, text)
        self.assertContains(response, f'/appointments/?service={self.service.slug}#new-appointment')

    def test_unpublished_detail_is_not_found(self):
        hidden = make_service(title='Draft Service', is_published=False)
        response = self.client.get(reverse('service_detail', kwargs={'slug': hidden.slug}))
        self.assertEqual(response.status_code, 404)

    def test_slugs_are_unique_for_same_title(self):
        second = make_service(title='Anxiety Counselling')
        self.assertNotEqual(self.service.slug, second.slug)


class BookingPreselectionTests(TestCase):
    def setUp(self):
        self.service = make_service()
        self.user = User.objects.create_user(username='book-client', email='book@example.test', password=PASSWORD)
        self.future = timezone.localdate() + timedelta(days=3)

    def test_anonymous_booking_goes_through_login(self):
        response = self.client.get(reverse('appointments') + f'?service={self.service.slug}')
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])
        self.assertIn(f'service={self.service.slug}', unquote(response['Location']))

    def test_service_is_preselected_for_client(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('appointments') + f'?service={self.service.slug}')
        self.assertEqual(response.context['preselected_service'], self.service)
        self.assertEqual(response.context['form'].initial['service'], self.service)
        self.assertContains(response, 'Booking <strong>Anxiety Counselling</strong>')

    def test_booking_saves_selected_service(self):
        self.client.force_login(self.user)
        self.client.post(reverse('appointments'), {
            'service': self.service.pk, 'title': 'Anxiety Counselling', 'date': self.future.isoformat(),
            'time': '10:00', 'clinician': 'Any clinician', 'notes': '',
        })
        appointment = Appointment.objects.get(user=self.user)
        self.assertEqual(appointment.service, self.service)

    def test_unpublished_service_cannot_be_booked(self):
        hidden = make_service(title='Draft Service', is_published=False)
        self.client.force_login(self.user)
        self.client.post(reverse('appointments'), {
            'service': hidden.pk, 'title': 'Draft', 'date': self.future.isoformat(),
            'time': '10:00', 'clinician': '', 'notes': '',
        })
        self.assertFalse(Appointment.objects.filter(user=self.user).exists())


class AdminServiceManagementTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='svc-admin', email='svca@example.test', password=PASSWORD)
        self.url = reverse('admin_public_page', kwargs={'section_key': 'care'})
        care_section()

    def test_admin_can_create_published_service(self):
        self.client.force_login(self.admin)
        self.client.post(self.url, {
            'title': 'Sleep Support', 'subtitle': 'Evening programme', 'category': 'Wellbeing',
            'description': 'Help with restful sleep.', 'body': '', 'who_for': 'Anyone with sleep trouble.',
            'benefits': 'Better rest', 'how_it_works': 'Weekly check-ins.', 'faqs': 'Cost? | Covered by plan.',
            'contact_info': 'Desk line', 'display_order': 1, 'is_published': 'on',
        })
        service = PublicPageItem.objects.get(title='Sleep Support')
        self.assertTrue(service.is_published)
        self.assertTrue(service.slug)
        self.assertContains(self.client.get(reverse('public_services')), 'Sleep Support')

    def test_admin_can_rename_category(self):
        item = make_service(category='Counselling')
        self.client.force_login(self.admin)
        self.client.post(self.url, {'action': 'rename_category', 'old_category': 'Counselling', 'new_category': 'Therapy'})
        item.refresh_from_db()
        self.assertEqual(item.category, 'Therapy')

    def test_non_admin_cannot_open_service_management(self):
        client_user = User.objects.create_user(username='svc-client', email='svcc@example.test', password=PASSWORD)
        self.client.force_login(client_user)
        self.assertNotEqual(self.client.get(self.url).status_code, 200)


class RescheduleKeepsServiceTests(TestCase):
    def test_reschedule_keeps_the_booked_service(self):
        service = make_service()
        user = User.objects.create_user(username='resched-client', email='resched@example.test', password=PASSWORD)
        appointment = Appointment.objects.create(
            user=user, service=service, title='Anxiety Counselling',
            date=timezone.localdate() + timedelta(days=5), time='09:00', clinician='Any clinician',
        )
        self.client.force_login(user)
        self.client.post(reverse('appointments'), {
            'action': 'reschedule', 'appointment_id': appointment.pk, 'title': 'Anxiety Counselling',
            'clinician': 'Any clinician', 'notes': '', 'service': service.pk,
            'date': (timezone.localdate() + timedelta(days=7)).isoformat(), 'time': '11:00',
        })
        appointment.refresh_from_db()
        self.assertEqual(appointment.service, service)
        self.assertEqual(appointment.time.hour, 11)
