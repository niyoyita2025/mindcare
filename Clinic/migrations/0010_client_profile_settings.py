from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('Clinic', '0009_private_assignment_documents'),
    ]

    operations = [
        migrations.AddField(
            model_name='clientprofile',
            name='email_notifications',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='clientprofile',
            name='appointment_reminders',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='clientprofile',
            name='message_alerts',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='clientprofile',
            name='anonymous_data_sharing',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='clientprofile',
            name='updated_at',
            field=models.DateTimeField(auto_now=True),
        ),
    ]
