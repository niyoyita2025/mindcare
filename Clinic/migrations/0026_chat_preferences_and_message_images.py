import Clinic.models
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0025_clinicform_published_by_default'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='message',
            name='attachment',
            field=models.FileField(
                blank=True,
                storage=Clinic.models.PrivateAssignmentStorage(),
                upload_to='clinic/messages/',
            ),
        ),
        migrations.CreateModel(
            name='ChatPreference',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('is_archived', models.BooleanField(default=False)),
                ('theme', models.CharField(
                    choices=[('light', 'Light'), ('dark', 'Dark')],
                    default='light',
                    max_length=8,
                )),
                ('accent_color', models.CharField(default='#297f78', max_length=7)),
                ('wallpaper', models.CharField(
                    choices=[
                        ('soft', 'Soft neutral'),
                        ('dots', 'Subtle dots'),
                        ('blue', 'Blue gradient'),
                        ('night', 'Night sky'),
                    ],
                    default='soft',
                    max_length=12,
                )),
                ('contact', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='chat_preferences_for_contact',
                    to=settings.AUTH_USER_MODEL,
                )),
                ('user', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='chat_preferences',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
        ),
        migrations.AddConstraint(
            model_name='chatpreference',
            constraint=models.UniqueConstraint(
                fields=('user', 'contact'),
                name='unique_chat_preference_per_contact',
            ),
        ),
    ]
