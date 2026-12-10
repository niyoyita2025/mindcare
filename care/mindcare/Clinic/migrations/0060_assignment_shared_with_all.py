from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0059_userpresence'),
    ]

    operations = [
        migrations.AddField(
            model_name='assignment',
            name='shared_with_all',
            field=models.BooleanField(default=False),
        ),
    ]
