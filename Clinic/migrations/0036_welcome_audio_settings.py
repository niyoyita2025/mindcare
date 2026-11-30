from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0035_clientactivitysession'),
    ]

    operations = [
        migrations.AddField(
            model_name='websitesettings',
            name='welcome_audio_enabled',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='websitesettings',
            name='welcome_audio_message',
            field=models.CharField(
                default='Welcome, {name}! We are happy to have you back.',
                max_length=280,
            ),
        ),
        migrations.AddField(
            model_name='websitesettings',
            name='welcome_audio_language',
            field=models.CharField(
                choices=[
                    ('en-US', 'English'),
                    ('rw-RW', 'Kinyarwanda'),
                    ('fr-FR', 'French'),
                    ('sw-KE', 'Kiswahili'),
                    ('es-ES', 'Spanish'),
                    ('pt-PT', 'Portuguese'),
                    ('de-DE', 'German'),
                    ('it-IT', 'Italian'),
                    ('ar-SA', 'Arabic'),
                    ('hi-IN', 'Hindi'),
                    ('zh-CN', 'Chinese'),
                ],
                default='en-US',
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name='websitesettings',
            name='welcome_audio_voice',
            field=models.CharField(
                choices=[('female', 'Female'), ('male', 'Male')],
                default='female',
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name='websitesettings',
            name='welcome_audio_interval',
            field=models.PositiveSmallIntegerField(
                default=1,
                validators=[MinValueValidator(1), MaxValueValidator(1440)],
            ),
        ),
    ]
