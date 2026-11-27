from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('chat', '0004_conversation_avatar'),
    ]

    operations = [
        migrations.AddField(
            model_name='chatparticipant',
            name='is_muted',
            field=models.BooleanField(default=False),
        ),
    ]
