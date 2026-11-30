from django.db import migrations, models


def create_hero_section(apps, schema_editor):
    section_model = apps.get_model('Clinic', 'PublicPageSection')
    settings_model = apps.get_model('Clinic', 'WebsiteSettings')
    settings_row = settings_model.objects.order_by('pk').first()
    session = settings_row.homepage_next_session if settings_row and isinstance(settings_row.homepage_next_session, dict) else {}
    section_model.objects.get_or_create(
        key='hero',
        defaults={
            'heading': settings_row.homepage_heading if settings_row else 'A calmer path starts here',
            'description': settings_row.homepage_intro if settings_row else 'MindCare, every one.',
            'eyebrow': 'Welcome to MindCare',
            'session_label': 'Your next session',
            'session_name': session.get('name', 'Dr. Emily Parker'),
            'session_detail': session.get('time', 'Friday · 10:00 AM · 50 mins'),
            'session_status': session.get('status', 'Confirmed'),
            'session_initials': session.get('initials', 'EP'),
            'mood_prompt': settings_row.homepage_mood_prompt if settings_row else 'How are you feeling today?',
            'is_published': True,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0019_public_page_content_and_assignment_schedule'),
    ]

    operations = [
        migrations.AlterField(
            model_name='publicpagesection',
            name='key',
            field=models.CharField(choices=[('hero', 'Hero and welcome section'), ('care', 'Care that fits your life'), ('wellbeing', 'Understand your well-being'), ('steps', 'Getting started takes four steps'), ('clinicians', 'Meet our clinicians'), ('resources', 'News and wellness resources'), ('testimonials', 'Kind words from our clients'), ('faqs', 'Common questions')], max_length=20, unique=True),
        ),
        migrations.AddField(model_name='publicpagesection', name='eyebrow', field=models.CharField(blank=True, default='', max_length=120)),
        migrations.AddField(model_name='publicpagesection', name='primary_button_text', field=models.CharField(blank=True, default='Book a session', max_length=80)),
        migrations.AddField(model_name='publicpagesection', name='primary_button_url', field=models.CharField(blank=True, default='/register/', max_length=300)),
        migrations.AddField(model_name='publicpagesection', name='secondary_button_text', field=models.CharField(blank=True, default='Take a free assessment', max_length=80)),
        migrations.AddField(model_name='publicpagesection', name='secondary_button_url', field=models.CharField(blank=True, default='/login/', max_length=300)),
        migrations.AddField(model_name='publicpagesection', name='trust_point_one', field=models.CharField(blank=True, default='Licensed clinicians', max_length=100)),
        migrations.AddField(model_name='publicpagesection', name='trust_point_two', field=models.CharField(blank=True, default='Confidential', max_length=100)),
        migrations.AddField(model_name='publicpagesection', name='trust_point_three', field=models.CharField(blank=True, default='Sessions on Zoom', max_length=100)),
        migrations.AddField(model_name='publicpagesection', name='session_label', field=models.CharField(blank=True, default='Your next session', max_length=120)),
        migrations.AddField(model_name='publicpagesection', name='session_name', field=models.CharField(blank=True, default='Dr. Emily Parker', max_length=120)),
        migrations.AddField(model_name='publicpagesection', name='session_detail', field=models.CharField(blank=True, default='Friday · 10:00 AM · 50 mins', max_length=180)),
        migrations.AddField(model_name='publicpagesection', name='session_status', field=models.CharField(blank=True, default='Confirmed', max_length=60)),
        migrations.AddField(model_name='publicpagesection', name='session_initials', field=models.CharField(blank=True, default='EP', max_length=8)),
        migrations.AddField(model_name='publicpagesection', name='mood_prompt', field=models.CharField(blank=True, default='How are you feeling today?', max_length=120)),
        migrations.AddField(model_name='publicpagesection', name='mood_emoji_one', field=models.CharField(blank=True, default='😔', max_length=8)),
        migrations.AddField(model_name='publicpagesection', name='mood_emoji_two', field=models.CharField(blank=True, default='😕', max_length=8)),
        migrations.AddField(model_name='publicpagesection', name='mood_emoji_three', field=models.CharField(blank=True, default='😐', max_length=8)),
        migrations.AddField(model_name='publicpagesection', name='mood_emoji_four', field=models.CharField(blank=True, default='🙂', max_length=8)),
        migrations.AddField(model_name='publicpagesection', name='mood_emoji_five', field=models.CharField(blank=True, default='😊', max_length=8)),
        migrations.RunPython(create_hero_section, migrations.RunPython.noop),
    ]
