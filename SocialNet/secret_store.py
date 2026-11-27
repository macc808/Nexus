import ctypes
import os
from ctypes import wintypes
from pathlib import Path


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ('cbData', wintypes.DWORD),
        ('pbData', ctypes.POINTER(ctypes.c_ubyte)),
    ]


def _dpapi_transform(data, function_name):
    if os.name != 'nt':
        raise RuntimeError('The encrypted local secret store requires Windows DPAPI.')
    if not data:
        raise ValueError('Secret data cannot be empty.')

    crypt32 = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    input_buffer = ctypes.create_string_buffer(data)
    input_blob = _DataBlob(
        len(data),
        ctypes.cast(input_buffer, ctypes.POINTER(ctypes.c_ubyte)),
    )
    output_blob = _DataBlob()
    transform = getattr(crypt32, function_name)
    transform.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    transform.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    if not transform(
        ctypes.byref(input_blob),
        None,
        None,
        None,
        None,
        0x1,
        ctypes.byref(output_blob),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree(output_blob.pbData)


def encrypt_secret(secret):
    if not isinstance(secret, str) or not secret.strip():
        raise ValueError('The API key cannot be empty.')
    return _dpapi_transform(secret.strip().encode('utf-8'), 'CryptProtectData')


def decrypt_secret(ciphertext):
    plaintext = _dpapi_transform(ciphertext, 'CryptUnprotectData')
    return plaintext.decode('utf-8')


def load_secret(path):
    secret_path = Path(path)
    if not secret_path.exists():
        return ''
    return decrypt_secret(secret_path.read_bytes())
