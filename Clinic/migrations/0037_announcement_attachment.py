import Clinic.models
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0036_welcome_audio_settings'),
    ]

    operations = [
        migrations.AddField(
            model_name='announcement',
            name='attachment',
            field=models.FileField(
                blank=True,
                storage=Clinic.models.PrivateAssignmentStorage(),
                upload_to='clinic/announcements/',
            ),
        ),
    ]
