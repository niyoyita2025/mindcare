from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("Clinic", "0054_service_details_and_appointment_service"),
    ]

    operations = [
        migrations.AddField(
            model_name="announcement",
            name="image",
            field=models.ImageField(
                blank=True,
                help_text="Optional picture shown next to the announcement. JPG, PNG or WebP, 5 MB or smaller.",
                upload_to="clinic/announcement-images/",
            ),
        ),
    ]
