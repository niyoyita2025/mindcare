"""Update the homepage hero to the brief's wording.

Each field is changed only while it still holds the wording seeded earlier, so any
text the administrator has edited is kept.
"""

from django.db import migrations

OLD = {
    'heading': 'A Safe Space to Heal, Grow and Thrive.',
    'primary_button_text': 'Explore Our Services',
    'secondary_button_text': 'Explore Mental Health Resources',
}
NEW = {
    'heading': 'Be Seen. Be Heard. Be You.',
    'primary_button_text': 'Start Free Self-Check',
    'secondary_button_text': 'Book an Appointment',
}
OLD_DESCRIPTION_PREFIX = 'At MindCare Haven, we believe everyone deserves to feel heard'
NEW_DESCRIPTION = ('Your mental health matters. Get professional support, access wellness resources, '
                   'and take control of your well-being.')


def apply_copy(apps, schema_editor):
    PublicPageSection = apps.get_model('Clinic', 'PublicPageSection')
    hero = PublicPageSection.objects.filter(key='hero').first()
    if not hero:
        return
    for field, old in OLD.items():
        if getattr(hero, field) == old:
            setattr(hero, field, NEW[field])
    if hero.description.startswith(OLD_DESCRIPTION_PREFIX):
        hero.description = NEW_DESCRIPTION
    hero.save()


def revert_copy(apps, schema_editor):
    PublicPageSection = apps.get_model('Clinic', 'PublicPageSection')
    hero = PublicPageSection.objects.filter(key='hero').first()
    if not hero:
        return
    for field, old in OLD.items():
        if getattr(hero, field) == NEW[field]:
            setattr(hero, field, old)
    hero.save()


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0049_theme_palette_data'),
    ]

    operations = [
        migrations.RunPython(apply_copy, revert_copy),
    ]
