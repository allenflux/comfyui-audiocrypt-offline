"""
@title: AudioCrypt
@nickname: AudioCrypt
@description: Encrypt and decrypt ComfyUI audio with VideoCrypt-compatible AES containers.
"""

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}

try:
    from .audio_crypt import (
        AudioDecryptBatch,
        AudioDecryptFromFile,
        AudioDecryptFromPath,
        AudioEncrypt,
    )

    NODE_CLASS_MAPPINGS.update(
        {
            "AudioEncrypt": AudioEncrypt,
            "AudioDecryptFromFile": AudioDecryptFromFile,
            "AudioDecryptFromPath": AudioDecryptFromPath,
            "AudioDecryptBatch": AudioDecryptBatch,
        }
    )
    NODE_DISPLAY_NAME_MAPPINGS.update(
        {
            "AudioEncrypt": "Audio Encrypt",
            "AudioDecryptFromFile": "Audio Decrypt (File)",
            "AudioDecryptFromPath": "Audio Decrypt (Path/URL)",
            "AudioDecryptBatch": "Audio Decrypt (Batch)",
        }
    )
    print("### AudioCrypt: Loaded")
except ImportError as exc:
    print(f"### AudioCrypt: Import failed with error: {exc}")
    if exc.name == "requests":
        print("### AudioCrypt: 请在 ComfyUI 的 Python 环境中安装 requests 离线 wheel 后重启。")


__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
