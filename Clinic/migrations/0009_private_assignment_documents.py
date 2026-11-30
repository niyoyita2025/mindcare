import Clinic.models
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('Clinic', '0008_profiles_staff_assignments_password_otp'),
    ]

    operations = [
        migrations.AlterField(
            model_name='assignment',
            name='document',
            field=models.FileField(blank=True, storage=Clinic.models.PrivateAssignmentStorage(), upload_to='clinic/assignments/'),
        ),
    ]
