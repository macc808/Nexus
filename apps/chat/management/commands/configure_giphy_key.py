import getpass
import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from SocialNet.secret_store import encrypt_secret


class Command(BaseCommand):
    help = 'Encrypt and save the GIPHY API key for the current Windows user.'

    def handle(self, *args, **options):
        if os.name != 'nt':
            raise CommandError(
                'This command uses Windows DPAPI and must run on Windows.',
            )

        api_key = getpass.getpass('Enter your GIPHY API key: ').strip()
        if not api_key:
            raise CommandError('The GIPHY API key cannot be empty.')

        secret_path = Path(settings.GIPHY_KEY_FILE)
        try:
            ciphertext = encrypt_secret(api_key)
            secret_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = secret_path.with_suffix(
                f'{secret_path.suffix}.tmp',
            )
            try:
                temporary_path.write_bytes(ciphertext)
                temporary_path.replace(secret_path)
            finally:
                if temporary_path.exists():
                    temporary_path.unlink()
        except (OSError, RuntimeError, ValueError) as error:
            raise CommandError(
                f'Could not save the encrypted GIPHY key: {error}',
            ) from error

        self.stdout.write(
            self.style.SUCCESS(
                f'Encrypted GIPHY key saved to {secret_path}. '
                'Restart Django to load it.',
            ),
        )
