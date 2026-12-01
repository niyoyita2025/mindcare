"""Load the MindCare Haven homepage copy from the homepage structure brief.

Sections and items are created only when missing, and items are only added to a
section that has none, so content the clinic has already edited is preserved.
The hero headline and buttons are updated to the brief's wording.
"""

from django.db import migrations

WELCOME_PARAGRAPH = (
    'At MindCare Haven, we believe everyone deserves to feel heard, understood and supported. '
    'We are committed to promoting mental well-being through accessible mental health information, '
    'supportive services, education and community initiatives.'
)
WELCOME_PARAGRAPH_TWO = (
    'Whether you are seeking support, learning about your mental health or looking for ways to support '
    'someone else, you belong here.'
)
UNMASKING_PARAGRAPH = (
    'Behind every smile is a story. The Unmasking Project is a MindCare Haven initiative dedicated to creating '
    'awareness, challenging mental health stigma and encouraging people to embrace their authentic selves.'
)
UNMASKING_PARAGRAPH_TWO = (
    'Through storytelling, community engagement, awareness campaigns and educational activities, we aim to '
    'create spaces where people can speak openly about mental health without fear of judgement.'
)
HELP_PARAGRAPH = (
    'Taking the first step towards seeking support can feel difficult. Whether you are experiencing emotional '
    'challenges, feeling overwhelmed or simply need someone to listen, reaching out matters.'
)
HELP_PARAGRAPH_TWO = (
    'MindCare Haven encourages you to seek appropriate support and connect with qualified mental health '
    'professionals when needed. Support is provided by qualified clinicians through the clinic, or by referral '
    'to other qualified professionals. MindCare Haven does not provide emergency services; in an emergency, '
    'use the emergency numbers shown below.'
)

SECTIONS = {
    'welcome': dict(
        eyebrow='A place where your mental health matters.',
        heading='Welcome to MindCare Haven',
        description=WELCOME_PARAGRAPH + '\n\n' + WELCOME_PARAGRAPH_TWO + '\n\nYou are not alone.',
        primary_button_text='Learn More About Us',
        primary_button_url='/about/',
        items=[
            ('Compassion', 'We listen without judgement.'),
            ('Accessibility', 'We work towards making mental health support accessible to everyone.'),
            ('Empowerment', 'We equip individuals with knowledge and tools to improve their well-being.'),
        ],
    ),
    'why': dict(
        heading='Why Choose MindCare Haven?',
        description=(
            'Your mental health deserves care, understanding and attention. At MindCare Haven, we are committed '
            'to creating an environment where everyone can access knowledge, find support and feel empowered '
            'throughout their mental wellness journey.'
        ),
        items=[
            ('Compassionate Support', 'A welcoming, non-judgmental environment where individuals feel heard and respected.'),
            ('Reliable Mental Health Education', 'Accessible educational resources that promote understanding and awareness.'),
            ('Youth Empowerment', 'Initiatives that encourage young people to prioritize mental health and build resilience.'),
            ('Accessible Digital Support', 'Digital resources and support pathways that make mental health information easier to access.'),
            ('Community Engagement', 'Awareness campaigns and community initiatives that help break mental health stigma.'),
            ('Inclusive and Respectful Care', 'We believe everyone deserves dignity, understanding and equal consideration.'),
        ],
    ),
    'services': dict(
        heading='How We Can Support You',
        description=(
            "Everyone's mental health journey is different. At MindCare Haven, we provide different pathways to "
            'mental health support, education and personal growth.'
        ),
        items=[
            ('Mental Health Support', 'Access supportive guidance and pathways to appropriate mental health care.', 'Explore Support', '/services/'),
            ('Mental Health Resources', 'Explore articles, books, videos and educational materials to understand mental health.', 'Explore Resources', '/resources/'),
            ('Mental Health Assessments', 'Access self-screening tools to better understand your emotional and psychological well-being.', 'Take an Assessment', '/login/?next=/assessments/'),
            ('Youth Mental Health Programmes', 'Participate in initiatives that promote resilience, emotional well-being and positive development.', 'Discover Programmes', '/about/'),
            ('Community Mental Health Initiatives', 'Join awareness campaigns and activities that encourage open conversations about mental health.', 'Get Involved', '/about/'),
            ('Unmasking Project', 'Discover an initiative dedicated to challenging stigma, encouraging authenticity and promoting mental health awareness.', 'Discover the Project', '/unmasking/'),
        ],
    ),
    'awareness': dict(
        heading="Let's Talk About Mental Health",
        description=(
            'Mental health is an essential part of our overall well-being. Understanding it helps us recognize '
            'challenges, support one another and create communities where nobody feels ashamed to seek help.'
        ),
        primary_button_text='Visit Our Mental Health Learning Centre',
        primary_button_url='/resources/',
        items=[
            ('Understanding Mental Health', 'Learn what mental health means and how it affects our thoughts, emotions and behaviour.'),
            ('Recognizing Mental Health Challenges', 'Understand common experiences such as anxiety, depression, stress and emotional distress.'),
            ('Taking Care of Your Mental Well-being', 'Discover practical ways to build healthy habits, manage stress and improve emotional well-being.'),
            ('Breaking Mental Health Stigma', 'Challenge harmful stereotypes and encourage supportive conversations about mental health.'),
        ],
    ),
    'featured': dict(
        heading='Knowledge That Supports Your Journey',
        description=(
            'Explore carefully selected books, articles, videos and practical guides designed to help you understand '
            'yourself, develop healthy coping strategies and support others.'
        ),
        primary_button_text='Explore All Resources',
        primary_button_url='/resources/',
    ),
    'assess': dict(
        heading='Take a Moment for Your Mental Well-being',
        description=(
            'Understanding how you feel is an important step towards taking care of your mental health. Our '
            'self-assessment tools can help you reflect on your emotional well-being and identify areas where '
            'additional support may be helpful.'
        ),
        primary_button_text='Take an Assessment',
        primary_button_url='/login/?next=/assessments/',
        secondary_button_text='Learn About Mental Health',
        secondary_button_url='/resources/',
        items=[
            (
                'Important safety notice',
                'Self-assessments are educational screening tools, not medical diagnoses. Your results should not '
                'replace an assessment by a qualified mental health professional. If you are experiencing severe '
                'distress or thoughts of self-harm, seek immediate professional or emergency support.',
            ),
        ],
    ),
    'unmasking': dict(
        eyebrow='Beyond the Mask. Towards Understanding.',
        heading='The Unmasking Project',
        description=UNMASKING_PARAGRAPH + '\n\n' + UNMASKING_PARAGRAPH_TWO,
        primary_button_text='Discover the Unmasking Project',
        primary_button_url='/unmasking/',
        items=[
            ('Breaking Mental Health Stigma', ''),
            ('Sharing Real Stories and Experiences', ''),
            ('Encouraging Open Conversations', ''),
        ],
    ),
    'community': dict(
        heading='Creating Change, One Community at a Time',
        description=(
            'We believe meaningful mental health change begins with informed, empowered and supportive communities. '
            'Through youth engagement, mental health awareness and community initiatives, MindCare Haven works towards '
            'building a society where mental well-being is valued and everyone feels supported.'
        ),
        primary_button_text='Get Involved',
        primary_button_url='#contact',
        secondary_button_text='Partner With Us',
        secondary_button_url='#contact',
        items=[
            ('School and University Outreach', 'Promote mental health awareness and emotional well-being among students.'),
            ('Youth Empowerment', 'Equip young people with knowledge, confidence and practical mental wellness skills.'),
            ('Community Awareness Campaigns', 'Organize activities that challenge stigma and encourage conversations about mental health.'),
            ('Partnerships and Collaboration', 'Work with schools, organizations, professionals and community leaders to expand mental health awareness and support.'),
        ],
    ),
    'help': dict(
        heading="You Don't Have to Face Everything Alone.",
        description=HELP_PARAGRAPH + '\n\n' + HELP_PARAGRAPH_TWO,
        primary_button_text='Request Support',
        primary_button_url='#contact',
        secondary_button_text='Contact Us',
        secondary_button_url='#contact',
    ),
    'partners': dict(
        heading='Together, We Can Make a Difference.',
        description=(
            'Improving mental health requires collective effort. We welcome collaboration with individuals and '
            'organizations committed to promoting mental well-being. Only organizations that have formally agreed to '
            'partner with us are displayed as partners.'
        ),
        primary_button_text='Become a Partner',
        primary_button_url='#contact',
        items=[
            ('Mental Health Professionals', 'Partner category we welcome.'),
            ('Educational Institutions', 'Partner category we welcome.'),
            ('NGOs and Community Organizations', 'Partner category we welcome.'),
            ('Research and Development Institutions', 'Partner category we welcome.'),
            ('Corporate and Social Impact Partners', 'Partner category we welcome.'),
        ],
    ),
    'join': dict(
        eyebrow='Be Part of the Change.',
        heading='Join the MindCare Haven Community',
        description=(
            'Join a growing community committed to understanding mental health, supporting one another and creating a '
            'world where everyone feels valued, heard and supported.'
        ),
        primary_button_text='Get Involved',
        primary_button_url='#contact',
        items=[
            ('Become a Volunteer', ''),
            ('Participate in Our Programmes', ''),
            ('Support Our Initiatives', ''),
        ],
    ),
    'contact_cta': dict(
        heading='Your Journey Towards Better Mental Well-being Starts Here.',
        description=(
            'Whether you have a question, need guidance, want to collaborate or simply want to learn more about '
            'MindCare Haven, we would love to hear from you.'
        ),
        primary_button_text='Contact Us',
        primary_button_url='#contact',
        secondary_button_text='Explore Our Services',
        secondary_button_url='/services/',
    ),
    'wellness': dict(
        heading='Coping strategies for your wellness',
        description=(
            'Small steps can help on a heavy day. These are general suggestions, not a replacement for professional care.'
        ),
        items=[
            ('Breathe slowly', 'Breathe in for four counts and out for six. Repeat a few times.'),
            ('Take a short walk', 'Even ten minutes outside can help you reset.'),
            ('Write a reflection', 'Note what you feel, what triggered it and one thing you can do next.'),
            ('Reach out', 'Talk to someone you trust, or send a message to your care team.'),
            ('Keep a routine', 'Regular sleep, meals and water make a difference to mood and energy.'),
        ],
    ),
}

HERO = dict(
    heading='A Safe Space to Heal, Grow and Thrive.',
    description=WELCOME_PARAGRAPH,
    primary_button_text='Explore Our Services',
    primary_button_url='/services/',
    secondary_button_text='Explore Mental Health Resources',
    secondary_button_url='/resources/',
)


def _add_items(PublicPageItem, section, items):
    if PublicPageItem.objects.filter(section=section).exists():
        return
    for order, item in enumerate(items, start=1):
        title, description = item[0], item[1]
        button_text = item[2] if len(item) > 2 else ''
        url = item[3] if len(item) > 3 else ''
        PublicPageItem.objects.create(
            section=section,
            title=title,
            description=description,
            button_text=button_text,
            url=url,
            display_order=order,
            is_published=True,
        )


def seed_homepage(apps, schema_editor):
    PublicPageSection = apps.get_model('Clinic', 'PublicPageSection')
    PublicPageItem = apps.get_model('Clinic', 'PublicPageItem')

    hero = PublicPageSection.objects.filter(key='hero').first()
    if hero:
        for field, value in HERO.items():
            setattr(hero, field, value)
        hero.save(update_fields=list(HERO.keys()))

    for key, data in SECTIONS.items():
        fields = {k: v for k, v in data.items() if k != 'items'}
        section, created = PublicPageSection.objects.get_or_create(
            key=key,
            defaults={**fields, 'is_published': True},
        )
        if not created:
            # Fill only fields the clinic has left empty, so edits made in the admin are kept.
            changed = False
            for field, value in fields.items():
                if not getattr(section, field):
                    setattr(section, field, value)
                    changed = True
            if changed:
                section.save()
        _add_items(PublicPageItem, section, data.get('items', []))


def unseed_homepage(apps, schema_editor):
    # Content is editable data; reversing leaves it in place rather than deleting clinic edits.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0043_publicinquiry_homepage_sections'),
    ]

    operations = [
        migrations.RunPython(seed_homepage, unseed_homepage),
    ]
