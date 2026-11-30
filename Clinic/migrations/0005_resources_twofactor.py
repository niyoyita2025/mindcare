import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('Clinic', '0004_websitesettings_alter_appointment_status_clinicform_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='dashboardcontent',
            name='category',
            field=models.CharField(choices=[('article', 'Articles'), ('guide', 'Guides'), ('tool', 'Tools and downloads')], default='article', max_length=20),
        ),
        migrations.AddField(
            model_name='dashboardcontent',
            name='image',
            field=models.FileField(blank=True, upload_to='clinic/resources/'),
        ),
        migrations.CreateModel(
            name='TwoFactorDevice',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('secret', models.CharField(max_length=64)),
                ('is_confirmed', models.BooleanField(default=False)),
                ('last_used_counter', models.PositiveBigIntegerField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='two_factor_device', to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
