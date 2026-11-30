from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0011_websitesettings_website_name'),
    ]

    operations = [
        migrations.AddField(
            model_name='message',
            name='edited_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='message',
            name='reply_to',
            field=models.ForeignKey(blank=True, null=True, on_delete=models.SET_NULL, related_name='replies', to='Clinic.message'),
        ),
    ]