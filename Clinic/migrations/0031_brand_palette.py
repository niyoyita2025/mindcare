from django.db import migrations, models


OLD_PRIMARY = '#1e6f5c'
OLD_SECONDARY = '#d9eee7'
NEW_PRIMARY = '#087eab'
NEW_SECONDARY = '#ddf4f3'


def update_default_brand_colors(apps, schema_editor):
    WebsiteSettings = apps.get_model('Clinic', 'WebsiteSettings')
    WebsiteSettings.objects.filter(primary_color=OLD_PRIMARY).update(primary_color=NEW_PRIMARY)
    WebsiteSettings.objects.filter(secondary_color=OLD_SECONDARY).update(secondary_color=NEW_SECONDARY)


def restore_default_brand_colors(apps, schema_editor):
    WebsiteSettings = apps.get_model('Clinic', 'WebsiteSettings')
    WebsiteSettings.objects.filter(primary_color=NEW_PRIMARY).update(primary_color=OLD_PRIMARY)
    WebsiteSettings.objects.filter(secondary_color=NEW_SECONDARY).update(secondary_color=OLD_SECONDARY)


class Migration(migrations.Migration):
    dependencies = [('Clinic', '0030_assignment_questions_assignment_submitted_answers')]

    operations = [
        migrations.AlterField(
            model_name='websitesettings',
            name='primary_color',
            field=models.CharField(default=NEW_PRIMARY, max_length=7),
        ),
        migrations.AlterField(
            model_name='websitesettings',
            name='secondary_color',
            field=models.CharField(default=NEW_SECONDARY, max_length=7),
        ),
        migrations.RunPython(update_default_brand_colors, restore_default_brand_colors),
    ]
