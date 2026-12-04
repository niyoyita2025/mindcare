"""Tests for the real language switch (English and Kinyarwanda), the public menu and the account menu."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

User = get_user_model()
FAST_PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

PUBLIC_MENU_ORDER = [
    'About Us', 'Services', 'Mental Health Assessments',
]


@override_settings(PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class LanguageSwitchTests(TestCase):
    def switch_language(self, language, next_url):
        return self.client.post(reverse('set_language'), {'language': language, 'next': next_url})

    def test_default_interface_is_english(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, 'Welcome Back')
        self.assertContains(response, 'lang="en"')

    def test_selecting_kinyarwanda_translates_pages_and_is_kept_between_pages(self):
        switched = self.switch_language('rw', reverse('login'))
        self.assertRedirects(switched, reverse('login'), fetch_redirect_response=False)
        self.assertEqual(self.client.cookies['mindcare_language'].value, 'rw')

        login_page = self.client.get(reverse('login'))
        self.assertContains(login_page, 'Murakaza neza')
        self.assertContains(login_page, 'lang="rw"')
        self.assertNotContains(login_page, 'Welcome Back')

        # The choice follows the user to other pages without re-selecting it.
        register_page = self.client.get(reverse('register'))
        self.assertContains(register_page, 'Fungura Konti Yawe')
        self.assertNotContains(register_page, 'Create Your Account')

    def test_languages_outside_the_configured_list_fall_back_to_english(self):
        # Django accepts any language with a catalogue, so 'fr' may be stored in the cookie.
        # The middleware only serves LANGUAGES, so the page must still render in English.
        self.switch_language('fr', reverse('login'))
        response = self.client.get(reverse('login'))
        self.assertContains(response, 'Welcome Back')
        self.assertContains(response, 'lang="en"')

    def test_language_selector_offers_only_real_translations(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, '<option value="en"')
        self.assertContains(response, '<option value="rw"')
        self.assertNotContains(response, 'value="fr"')
        self.assertNotContains(response, 'value="sw"')

    def test_google_translate_is_no_longer_loaded(self):
        for url in (reverse('startpage'), reverse('login'), reverse('register')):
            self.assertNotContains(self.client.get(url), 'translate.google')


class PublicMenuTests(TestCase):
    def test_visitor_menu_follows_the_brief_order(self):
        response = self.client.get(reverse('public_about'))
        html = response.content.decode('utf-8')
        positions = []
        for label in PUBLIC_MENU_ORDER:
            # Dropdown labels are <span>, direct links are <a>.
            marker = f'>{label}</a>' if f'>{label}</a>' in html else f'>{label}</span>'
            self.assertIn(marker, html, f'{label} missing from the visitor menu')
            positions.append(html.index(marker))
        self.assertEqual(positions, sorted(positions))

    def test_visitor_menu_links_point_to_real_destinations(self):
        html = self.client.get(reverse('public_about')).content.decode('utf-8')
        self.assertIn(f'href="{reverse("public_services")}"', html)
        self.assertIn(f'href="{reverse("login")}"', html)
        self.assertIn(f'href="{reverse("register")}"', html)
        self.assertNotIn('>Home</a>', html.split('id="site-main-nav"')[1].split('</nav>')[0])
        self.assertIn('>Login</a>', html)

    def test_mobile_menu_toggle_is_present(self):
        html = self.client.get(reverse('public_about')).content.decode('utf-8')
        self.assertIn('data-nav-toggle', html)
        self.assertIn('aria-controls="site-main-nav"', html)


@override_settings(PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class AccountMenuTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            username='menu-client', email='menu@example.test', password='StrongPass123!'
        )

    def test_signed_in_client_sees_dashboard_links_in_the_account_menu(self):
        self.client.force_login(self.client_user)
        html = self.client.get(reverse('public_about')).content.decode('utf-8')
        self.assertIn('class="site-account-menu"', html)
        self.assertIn('data-account-menu', html)
        self.assertIn(f'href="{reverse("appointments")}"', html)
        self.assertIn(f'href="{reverse("logout")}"', html)
        # Dashboard links are not shown as top-level items for signed-in clients.
        self.assertNotIn('>Book a Session</a>', html)
