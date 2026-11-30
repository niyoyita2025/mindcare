from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def create_public_page_sections(apps, schema_editor):
    section_model = apps.get_model('Clinic', 'PublicPageSection')
    item_model = apps.get_model('Clinic', 'PublicPageItem')
    defaults = [
        ('care', 'Care that fits your life', 'Care and services to support your needs.'),
        ('wellbeing', 'Understand your well-being', 'Explore the assessments and tools available to you.'),
        ('steps', 'Getting started takes four steps', 'A simple path to begin care.'),
        ('clinicians', 'Meet our clinicians', 'Experienced, warm and committed to your recovery.'),
        ('resources', 'News and wellness resources', 'Articles and updates from our clinical team.'),
        ('testimonials', 'Kind words from our clients', 'Published only with recorded consent.'),
        ('faqs', 'Common questions', 'Quick answers before you begin.'),
    ]
    for key, heading, description in defaults:
        section_model.objects.get_or_create(
            key=key,
            defaults={'heading': heading, 'description': description, 'is_published': True},
        )

    initial_items = {
        'care': [
            {'title': 'Individual therapy', 'description': 'One-to-one online sessions with a clinical psychologist.'},
            {'title': 'Anxiety support', 'description': 'Practical tools to manage worry, panic, and daily pressure.'},
            {'title': 'Trauma-informed care', 'description': 'Compassionate support at a pace that feels right for you.'},
        ],
        'wellbeing': [
            {'title': 'DASS-21', 'description': 'A self-report measure covering depression, anxiety, and stress.'},
            {'title': 'PHQ-9', 'description': 'A screening questionnaire for depression symptoms.'},
            {'title': 'GAD-7', 'description': 'A short screening questionnaire for anxiety symptoms.'},
            {'title': 'PSS-10', 'description': 'Reflect on perceived stress and coping over the past month.'},
        ],
        'steps': [
            {'title': 'Create your account', 'description': 'Sign up securely with your email.', 'step_number': 1},
            {'title': 'Share how you feel', 'description': 'Complete an assessment to prepare for care.', 'step_number': 2},
            {'title': 'Book a session', 'description': 'Choose a clinician and a time that works for you.', 'step_number': 3},
            {'title': 'Meet online', 'description': 'Join your private session and follow your progress.', 'step_number': 4},
        ],
        'faqs': [
            {'title': 'How do online sessions work?', 'body': 'Sessions take place in a private video call. Appointment details are available in your account.'},
            {'title': 'Can I reschedule or cancel?', 'body': 'Open your appointments page to manage an upcoming request or confirmed session.'},
            {'title': 'Is my information private?', 'body': 'Your account information and care records are available only to authorized users.'},
            {'title': 'Do assessments provide a diagnosis?', 'body': 'No. Assessments support conversations with a clinician and do not replace a diagnosis.'},
        ],
    }
    for key, entries in initial_items.items():
        section = section_model.objects.get(key=key)
        for order, values in enumerate(entries):
            item_model.objects.get_or_create(
                section=section,
                display_order=order,
                defaults={**values, 'is_published': True},
            )


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0018_clinicform_category_and_response_settings'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='assignment',
            name='allow_late_submissions',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='assignment',
            name='duration_minutes',
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='due_time',
            field=models.TimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='is_late',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='assignment',
            name='start_date',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='start_time',
            field=models.TimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='started_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='submitted_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='submitted_content',
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name='assignment',
            name='status',
            field=models.CharField(choices=[('pending', 'Pending'), ('in_progress', 'In progress'), ('submitted', 'Submitted'), ('completed', 'Completed')], default='pending', max_length=12),
        ),
        migrations.CreateModel(
            name='PublicPageSection',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('key', models.CharField(choices=[('care', 'Care that fits your life'), ('wellbeing', 'Understand your well-being'), ('steps', 'Getting started takes four steps'), ('clinicians', 'Meet our clinicians'), ('resources', 'News and wellness resources'), ('testimonials', 'Kind words from our clients'), ('faqs', 'Common questions')], max_length=20, unique=True)),
                ('heading', models.CharField(max_length=180)),
                ('description', models.TextField(blank=True)),
                ('is_published', models.BooleanField(default=True)),
            ],
            options={'ordering': ['id']},
        ),
        migrations.CreateModel(
            name='PublicPageItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(blank=True, max_length=180)),
                ('subtitle', models.CharField(blank=True, max_length=180)),
                ('description', models.TextField(blank=True)),
                ('body', models.TextField(blank=True)),
                ('display_name', models.CharField(blank=True, max_length=120)),
                ('category', models.CharField(blank=True, max_length=80)),
                ('image', models.FileField(blank=True, upload_to='clinic/public-page/')),
                ('button_text', models.CharField(blank=True, max_length=80)),
                ('url', models.URLField(blank=True)),
                ('publication_date', models.DateField(blank=True, null=True)),
                ('display_order', models.PositiveIntegerField(default=0)),
                ('step_number', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('is_published', models.BooleanField(default=False)),
                ('published_at', models.DateTimeField(blank=True, null=True)),
                ('consent_obtained', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('section', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='Clinic.publicpagesection')),
            ],
            options={'ordering': ['display_order', 'id']},
        ),
        migrations.RunPython(create_public_page_sections, migrations.RunPython.noop),
    ]
