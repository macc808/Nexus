from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateChatStorage(FileSystemStorage):
    def __init__(self):
        super().__init__()

    @property
    def location(self):
        return str(
            getattr(
                settings,
                'PRIVATE_CHAT_MEDIA_ROOT',
                settings.BASE_DIR / 'private_media',
            )
        )
