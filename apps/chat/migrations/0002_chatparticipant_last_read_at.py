import django.utils.timezone
from django.db import migrations, models


def mark_existing_conversations_read(apps, schema_editor):
    ChatParticipant = apps.get_model('chat', 'ChatParticipant')
    ChatParticipant.objects.filter(last_read_at__isnull=True).update(
        last_read_at=django.utils.timezone.now(),
    )


class Migration(migrations.Migration):
    dependencies = [
        ('chat', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='chatparticipant',
            name='last_read_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(
            mark_existing_conversations_read,
            migrations.RunPython.noop,
        ),
    ]
