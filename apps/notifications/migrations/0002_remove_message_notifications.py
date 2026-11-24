from django.db import migrations, models


def remove_message_notifications(apps, schema_editor):
    Notification = apps.get_model('notifications', 'Notification')
    Notification.objects.filter(kind='message').delete()


class Migration(migrations.Migration):
    dependencies = [
        ('notifications', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(
            remove_message_notifications,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name='notification',
            name='kind',
            field=models.CharField(
                choices=[
                    ('friend_request', 'Friend request'),
                    ('like', 'Like'),
                    ('comment', 'Comment'),
                ],
                max_length=20,
            ),
        ),
        migrations.RemoveField(
            model_name='notificationpreference',
            name='messages',
        ),
    ]
