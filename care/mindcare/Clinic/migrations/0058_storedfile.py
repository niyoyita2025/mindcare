from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("Clinic", "0057_callringtone"),
    ]

    operations = [
        migrations.CreateModel(
            name="StoredFile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=500, unique=True)),
                ("content_type", models.CharField(max_length=100)),
                ("data", models.BinaryField()),
                ("created_at", models.DateTimeField(auto_now=True)),
            ],
        ),
    ]
