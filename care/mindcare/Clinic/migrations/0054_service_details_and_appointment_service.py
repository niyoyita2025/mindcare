from django.db import migrations, models
import django.db.models.deletion
from django.utils.text import slugify


def backfill_slugs(apps, schema_editor):
    PublicPageItem = apps.get_model('Clinic', 'PublicPageItem')
    used = set()
    for item in PublicPageItem.objects.order_by('id'):
        base = slugify(item.title or item.display_name or 'service')[:150] or 'service'
        candidate, counter = base, 2
        while candidate in used:
            candidate = f'{base}-{counter}'
            counter += 1
        used.add(candidate)
        item.slug = candidate
        item.save(update_fields=['slug'])


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0053_smart_wellness_foundation'),
    ]

    operations = [
        migrations.AddField(
            model_name='publicpageitem',
            name='slug',
            field=models.SlugField(blank=True, max_length=180, null=True, unique=True),
        ),
        migrations.AddField(
            model_name='publicpageitem',
            name='who_for',
            field=models.TextField(blank=True, help_text='Who this service is for.'),
        ),
        migrations.AddField(
            model_name='publicpageitem',
            name='benefits',
            field=models.TextField(blank=True, help_text='One benefit per line.'),
        ),
        migrations.AddField(
            model_name='publicpageitem',
            name='how_it_works',
            field=models.TextField(blank=True, help_text='How a session or pathway works.'),
        ),
        migrations.AddField(
            model_name='publicpageitem',
            name='faqs',
            field=models.TextField(blank=True, help_text='One FAQ per line, written as: Question | Answer'),
        ),
        migrations.AddField(
            model_name='publicpageitem',
            name='contact_info',
            field=models.TextField(blank=True, help_text='Contact details shown on the service page.'),
        ),
        migrations.AddField(
            model_name='appointment',
            name='service',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='appointments', to='Clinic.publicpageitem', help_text='Service chosen when the appointment was booked.'),
        ),
        migrations.RunPython(backfill_slugs, migrations.RunPython.noop),
    ]
