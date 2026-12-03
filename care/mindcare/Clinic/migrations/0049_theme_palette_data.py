"""Apply the MindCare Haven palette to the stored website settings.

Only values that still equal the previous default are changed, so any colour the
administrator chose in Website settings is kept.
"""

from django.db import migrations

OLD_PRIMARY, NEW_PRIMARY = '#087eab', '#075BC8'
OLD_SECONDARY, NEW_SECONDARY = '#ddf4f3', '#EAF3FF'


def apply_palette(apps, schema_editor):
    WebsiteSettings = apps.get_model('Clinic', 'WebsiteSettings')
    WebsiteSettings.objects.filter(primary_color=OLD_PRIMARY).update(primary_color=NEW_PRIMARY)
    WebsiteSettings.objects.filter(secondary_color=OLD_SECONDARY).update(secondary_color=NEW_SECONDARY)


def revert_palette(apps, schema_editor):
    WebsiteSettings = apps.get_model('Clinic', 'WebsiteSettings')
    WebsiteSettings.objects.filter(primary_color=NEW_PRIMARY).update(primary_color=OLD_PRIMARY)
    WebsiteSettings.objects.filter(secondary_color=NEW_SECONDARY).update(secondary_color=OLD_SECONDARY)


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0048_theme_palette'),
    ]

    operations = [
        migrations.RunPython(apply_palette, revert_palette),
    ]
