from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0023_update_public_service_copy'),
    ]

    operations = [
        migrations.AddField(
            model_name='clinicform',
            name='attachment',
            field=models.FileField(blank=True, help_text='Optional file clients can download while completing this form.', upload_to='clinic/forms/'),
        ),
    ]
