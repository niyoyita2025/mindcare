from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0024_clinicform_attachment'),
    ]

    operations = [
        migrations.AlterField(
            model_name='clinicform',
            name='is_published',
            field=models.BooleanField(default=True),
        ),
    ]
