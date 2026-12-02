"""Create the Innovation section (AI, IoT and machine learning) with starter cards.

The copy is a starting point only; the administrator can edit or unpublish it in
Public Page Management. Existing content is never overwritten.
"""

from django.db import migrations


def seed_innovation(apps, schema_editor):
    PublicPageSection = apps.get_model('Clinic', 'PublicPageSection')
    PublicPageItem = apps.get_model('Clinic', 'PublicPageItem')

    section, created = PublicPageSection.objects.get_or_create(
        key='innovation',
        defaults={
            'heading': 'Innovation: AI, IoT and machine learning',
            'eyebrow': 'Technology for better care',
            'description': (
                'We explore how artificial intelligence, Internet of Things devices and machine learning '
                'can support early wellbeing check-ins, safer clinic operations and better access to support.'
            ),
            'is_published': True,
        },
    )
    if PublicPageItem.objects.filter(section=section).exists():
        return
    starter_items = [
        ('Artificial intelligence (AI)', 'Tools that help clinicians spot patterns in wellbeing check-ins, with a human always making the decisions.'),
        ('Internet of Things (IoT)', 'Connected devices, such as sleep or activity sensors, that clients can choose to share with their care team.'),
        ('Machine learning (ML)', 'Models that learn from anonymised, consented data to improve scheduling and resource recommendations.'),
    ]
    for order, (title, description) in enumerate(starter_items, start=1):
        PublicPageItem.objects.create(
            section=section,
            title=title,
            description=description,
            display_order=order,
            is_published=True,
        )


def unseed_innovation(apps, schema_editor):
    # Content is editable data; reversing leaves it in place.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0045_social_links_innovation'),
    ]

    operations = [
        migrations.RunPython(seed_innovation, unseed_innovation),
    ]
