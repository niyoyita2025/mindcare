from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0012_message_reply_and_edit_timestamp'),
    ]

    operations = [
        migrations.AddField(
            model_name='clinicformfield',
            name='section',
            field=models.CharField(blank=True, max_length=120),
        ),
    ]