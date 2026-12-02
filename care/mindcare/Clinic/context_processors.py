import json

from .models import ClientProfile, ClinicNotification, SocialLink, WebsiteSettings


def _safe_json(value, fallback):
    if value in (None, '', []):
        return fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        loaded = json.loads(value)
        return loaded if isinstance(loaded, (dict, list)) else fallback
    except (TypeError, ValueError):
        return fallback


def website_settings(request):
    settings = WebsiteSettings.current()
    return {
        'website_settings': settings,
        'welcome_audio_config': {
            'enabled': settings.welcome_audio_enabled,
            'message': settings.welcome_audio_message,
            'language': settings.welcome_audio_language,
            'voice': settings.welcome_audio_voice,
            'interval': settings.welcome_audio_interval,
            'name': (
                request.user.get_full_name() or request.user.get_username()
                if request.user.is_authenticated else ''
            ),
            'login_id': (
                request.session.get('welcome_audio_login_id', '')
                if request.user.is_authenticated else ''
            ),
        },
    }


def homepage_content(request):
    settings = WebsiteSettings.current()
    default_clinicians = [
        {'name': 'Dr. Emily Parker', 'title': 'Clinical Psychologist', 'specialty': 'Individual therapy', 'color': '#1f8a99', 'initials': 'EP'},
        {'name': 'Dr. Michael Lee', 'title': 'Trauma Therapist', 'specialty': 'Trauma counseling', 'color': '#1a7b7d', 'initials': 'ML'},
        {'name': 'Dr. Sophia Martinez', 'title': 'Anxiety Specialist', 'specialty': 'Anxiety therapy', 'color': '#7d6bb5', 'initials': 'SM'},
    ]
    default_resources = [
        {'date': 'April 23, 2024', 'title': 'Understanding PTSD and trauma'},
        {'date': 'April 18, 2024', 'title': 'Building a sleep routine that supports your mind'},
        {'date': 'April 10, 2024', 'title': 'New: track your assessment results over time'},
    ]
    default_featured = {
        'date': 'Featured · April 24, 2024',
        'title': 'Coping strategies for anxiety relief',
        'summary': 'Simple breathing, grounding and routine tips you can use today.',
    }
    default_session = {
        'name': 'Dr. Emily Parker',
        'title': 'Clinical Psychologist',
        'time': 'Friday · 10:00 AM · 50 mins',
        'status': 'Confirmed',
        'initials': 'EP',
        'color': '#1f8a99',
    }

    homepage = {
        'meet_title': settings.homepage_meet_title or 'Meet our clinicians',
        'meet_intro': settings.homepage_meet_intro or 'Experienced, warm and committed to your recovery.',
        'clinicians': _safe_json(settings.homepage_clinicians, default_clinicians),
        'featured_resource': _safe_json(settings.homepage_featured_resource, default_featured),
        'resources': _safe_json(settings.homepage_resources, default_resources),
        'next_session': _safe_json(settings.homepage_next_session, default_session),
        'mood_prompt': settings.homepage_mood_prompt or 'How are you feeling today?',
    }
    return {'homepage_content': homepage}


def client_profile(request):
    if not request.user.is_authenticated:
        return {'client_profile': None, 'message_alerts_enabled': True}
    profile = ClientProfile.objects.filter(user=request.user).first()
    return {
        'client_profile': profile,
        'message_alerts_enabled': profile.message_alerts if profile else True,
    }


def clinic_notifications(request):
    if not request.user.is_authenticated or request.user.is_staff:
        return {'unread_clinic_notifications': 0}
    return {
        'unread_clinic_notifications': ClinicNotification.objects.filter(
            user=request.user,
            is_read=False,
        ).count(),
    }


def social_links(request):
    """Published social-media links for the footer on every public page."""
    return {'footer_social_links': SocialLink.objects.filter(is_published=True)}
