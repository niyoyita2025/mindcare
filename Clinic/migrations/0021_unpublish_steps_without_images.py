from django.db import migrations


def unpublish_image_less_steps(apps, schema_editor):
    section_model = apps.get_model('Clinic', 'PublicPageSection')
    item_model = apps.get_model('Clinic', 'PublicPageItem')
    step_section = section_model.objects.filter(key='steps').first()
    if step_section:
        item_model.objects.filter(
            section=step_section,
            is_published=True,
            image='',
        ).update(is_published=False)


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0020_public_page_hero_fields'),
    ]

    operations = [
        migrations.RunPython(unpublish_image_less_steps, migrations.RunPython.noop),
    ]
