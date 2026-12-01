from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('Clinic', '0027_assignment_grades'),
    ]

    operations = [
        migrations.AlterField(
            model_name='chatpreference',
            name='theme',
            field=models.CharField(
                choices=[('light', 'Light'), ('dark', 'Dark')],
                default='dark',
                max_length=8,
            ),
        ),
    ]
