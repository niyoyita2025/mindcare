"""Kinyarwanda translation of the shared header and the public service and assessment pages."""
from django.test import TestCase
from django.urls import reverse

from .models import PublicPageItem, PublicPageSection


class KinyarwandaTests(TestCase):
    def setUp(self):
        section, _ = PublicPageSection.objects.get_or_create(
            key='care', defaults={'heading': 'Our Services', 'is_published': True},
        )
        self.service = PublicPageItem.objects.create(section=section, title='Anxiety Counselling', is_published=True)

    def rw(self, path):
        return self.client.get(path, HTTP_COOKIE='mindcare_language=rw').content.decode()

    def test_header_navigation_is_translated(self):
        html = self.rw(reverse('public_services'))
        self.assertIn('Isuzuma ry', html)   # Mental Health Assessments
        self.assertIn('Injira', html)       # Login
        self.assertIn('Serivisi zose', html)  # All services

    def test_service_pages_are_translated(self):
        self.assertIn('Menya byinshi', self.rw(reverse('public_services')))
        detail = self.rw(reverse('service_detail', kwargs={'slug': self.service.slug}))
        self.assertIn('Saba gahunda', detail)


    def test_assessments_page_is_translated(self):
        html = self.rw(reverse('mental_tests'))
        self.assertIn('Hitamo isuzuma', html)
        self.assertIn('Uko bikora', html)

    def test_default_language_stays_english(self):
        html = self.client.get(reverse('public_services')).content.decode()
        self.assertIn('Learn More', html)
        self.assertNotIn('Menya byinshi', html)

    def test_language_switch_sets_cookie(self):
        response = self.client.post(reverse('set_language'), {'language': 'rw', 'next': reverse('public_services')})
        self.assertEqual(response.cookies['mindcare_language'].value, 'rw')
