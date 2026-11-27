from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('chat', '0003_message_actions_and_gif'),
    ]

    operations = [
        migrations.AddField(
            model_name='conversation',
            name='avatar',
            field=models.ImageField(blank=True, upload_to='chats/groups/'),
        ),
    ]
