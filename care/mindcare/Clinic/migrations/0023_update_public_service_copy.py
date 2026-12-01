from django.db import migrations


def update_service_copy(apps, schema_editor):
    section_model = apps.get_model('Clinic', 'PublicPageSection')
    section_model.objects.filter(
        key='care',
        description__startswith='Online therapy,',
    ).update(
        description='Tele-therapy, psychoeducation, support groups, and workplace wellness services managed by the clinic team.'
    )


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0022_seed_enhanced_public_content'),
    ]

    operations = [
        migrations.RunPython(update_service_copy, migrations.RunPython.noop),
    ]
