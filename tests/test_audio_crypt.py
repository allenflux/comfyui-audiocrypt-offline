import importlib.util
import hashlib
import hmac
import math
import os
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad


TEST_ROOT = tempfile.TemporaryDirectory(prefix="audiocrypt_tests_")
FOLDER_PATHS = types.ModuleType("folder_paths")
FOLDER_PATHS.get_input_directory = lambda: os.path.join(TEST_ROOT.name, "input")
FOLDER_PATHS.get_output_directory = lambda: os.path.join(TEST_ROOT.name, "output")
FOLDER_PATHS.get_temp_directory = lambda: os.path.join(TEST_ROOT.name, "temp")
sys.modules.setdefault("folder_paths", FOLDER_PATHS)

MODULE_PATH = Path(__file__).resolve().parents[1] / "audio_crypt.py"
SPEC = importlib.util.spec_from_file_location("audiocrypt_under_test", MODULE_PATH)
AUDIO_CRYPT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIO_CRYPT)


class _FakeArray:
    def __init__(self, values):
        self.values = values

    def astype(self, dtype, copy=False):
        if dtype != "<f4":
            raise AssertionError(f"Unexpected dtype conversion: {dtype}")
        return self

    def tobytes(self):
        return b"".join(
            struct.pack("<f", float(value)) for row in self.values for value in row
        )


class _FakeTensor:
    """Small torch.Tensor stand-in for exercising the output node without torch."""

    def __init__(self, values):
        self.values = values

    @property
    def shape(self):
        shape = []
        current = self.values
        while isinstance(current, list):
            shape.append(len(current))
            current = current[0] if current else None
        return tuple(shape)

    def dim(self):
        return len(self.shape)

    def unsqueeze(self, dimension):
        if dimension != 0:
            raise AssertionError("The test tensor only implements unsqueeze(0).")
        return _FakeTensor([self.values])

    def numel(self):
        total = 1
        for size in self.shape:
            total *= size
        return total

    def __iter__(self):
        return iter(_FakeTensor(value) for value in self.values)

    def detach(self):
        return self

    def cpu(self):
        return self

    def float(self):
        return self

    def contiguous(self):
        return self

    def transpose(self, first, second):
        if self.dim() != 2 or (first, second) != (0, 1):
            raise AssertionError("Unexpected transpose in test tensor.")
        return _FakeTensor([list(row) for row in zip(*self.values)])

    def numpy(self):
        return _FakeArray(self.values)


def _reference_videocrypt_encrypt(media, extension, key, algorithm):
    """Independent copy of the current VideoCrypt container algorithm."""
    master_key = hashlib.sha256(key.encode()).digest()
    salt = os.urandom(16)
    file_key = hmac.new(master_key, salt, hashlib.sha256).digest()
    plaintext = extension.upper().ljust(16).encode("utf-8") + media
    output = algorithm.ljust(16).encode("utf-8") + salt
    if algorithm == "AES-CBC":
        cipher = AES.new(file_key, AES.MODE_CBC)
        return output + cipher.iv + cipher.encrypt(pad(plaintext, AES.block_size))
    cipher = AES.new(file_key, AES.MODE_GCM)
    ciphertext, tag = cipher.encrypt_and_digest(plaintext)
    return output + cipher.nonce + tag + ciphertext


def _reference_videocrypt_decrypt(encrypted, key):
    master_key = hashlib.sha256(key.encode()).digest()
    algorithm = encrypted[:16].strip().decode("utf-8")
    salt = encrypted[16:32]
    payload = encrypted[32:]
    file_key = hmac.new(master_key, salt, hashlib.sha256).digest()
    if algorithm == "AES-CBC":
        cipher = AES.new(file_key, AES.MODE_CBC, iv=payload[:16])
        plaintext = unpad(cipher.decrypt(payload[16:]), AES.block_size)
    else:
        cipher = AES.new(file_key, AES.MODE_GCM, nonce=payload[:16])
        plaintext = cipher.decrypt_and_verify(payload[32:], payload[16:32])
    return plaintext[:16].strip().decode("utf-8").lower(), plaintext[16:]


class CryptoProtocolTests(unittest.TestCase):
    def test_gcm_and_cbc_round_trip(self):
        media = b"fLaC\x00synthetic-audio" * 32
        for algorithm in AUDIO_CRYPT.ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                encrypted = AUDIO_CRYPT._encrypt_media_bytes(
                    media, "flac", "correct horse", algorithm
                )
                extension, decrypted = AUDIO_CRYPT._decrypt_media_bytes(
                    encrypted, "correct horse"
                )
                self.assertEqual(extension, "flac")
                self.assertEqual(decrypted, media)
                self.assertEqual(encrypted[:16].rstrip(b" ").decode("ascii"), algorithm)

    def test_is_bidirectionally_compatible_with_videocrypt_container(self):
        media = b"ID3\x04reference-media" * 16
        for algorithm in AUDIO_CRYPT.ALGORITHMS:
            with self.subTest(
                algorithm=algorithm, direction="VideoCrypt-to-AudioCrypt"
            ):
                reference_file = _reference_videocrypt_encrypt(
                    media, "mp3", "shared-key", algorithm
                )
                self.assertEqual(
                    AUDIO_CRYPT._decrypt_media_bytes(reference_file, "shared-key"),
                    ("mp3", media),
                )

            with self.subTest(
                algorithm=algorithm, direction="AudioCrypt-to-VideoCrypt"
            ):
                audio_crypt_file = AUDIO_CRYPT._encrypt_media_bytes(
                    media, "mp3", "shared-key", algorithm
                )
                self.assertEqual(
                    _reference_videocrypt_decrypt(audio_crypt_file, "shared-key"),
                    ("mp3", media),
                )

    def test_gcm_rejects_wrong_key_and_tampering(self):
        encrypted = AUDIO_CRYPT._encrypt_media_bytes(
            b"RIFFdata", "wav", "secret", "AES-GCM"
        )
        with self.assertRaisesRegex(ValueError, "wrong or the file is damaged"):
            AUDIO_CRYPT._decrypt_media_bytes(encrypted, "not-secret")

        tampered = bytearray(encrypted)
        tampered[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "wrong or the file is damaged"):
            AUDIO_CRYPT._decrypt_media_bytes(bytes(tampered), "secret")

    def test_rejects_unsupported_format_and_truncated_file(self):
        with self.assertRaisesRegex(ValueError, "Unsupported audio extension"):
            AUDIO_CRYPT._encrypt_media_bytes(b"data", "mp4", "key")
        with self.assertRaisesRegex(ValueError, "truncated"):
            AUDIO_CRYPT._decrypt_media_bytes(b"short", "key")


class FileHandlingTests(unittest.TestCase):
    def setUp(self):
        for getter in (
            FOLDER_PATHS.get_input_directory,
            FOLDER_PATHS.get_output_directory,
            FOLDER_PATHS.get_temp_directory,
        ):
            os.makedirs(getter(), exist_ok=True)

    def test_unique_numbering_does_not_overwrite(self):
        output = FOLDER_PATHS.get_output_directory()
        first, _ = AUDIO_CRYPT._write_unique_bytes(output, "AudioCrypt", ".bin", b"one")
        second, _ = AUDIO_CRYPT._write_unique_bytes(
            output, "AudioCrypt", ".bin", b"two"
        )
        self.assertEqual(os.path.basename(first), "AudioCrypt_00001.bin")
        self.assertEqual(os.path.basename(second), "AudioCrypt_00002.bin")
        self.assertEqual(Path(first).read_bytes(), b"one")

    def test_output_subfolder_stays_inside_output(self):
        path, display = AUDIO_CRYPT._safe_output_directory("encrypted/audio")
        self.assertEqual(display, "encrypted/audio")
        self.assertEqual(
            os.path.commonpath(
                [
                    os.path.realpath(path),
                    os.path.realpath(FOLDER_PATHS.get_output_directory()),
                ]
            ),
            os.path.realpath(FOLDER_PATHS.get_output_directory()),
        )
        with self.assertRaisesRegex(ValueError, "cannot escape"):
            AUDIO_CRYPT._safe_output_directory("../escape")

    def test_rejects_unsafe_prefix_and_symlink_input(self):
        with self.assertRaisesRegex(ValueError, "at most 128 printable"):
            AUDIO_CRYPT._safe_filename_prefix("bad/name")
        with self.assertRaisesRegex(ValueError, "at most 128 printable"):
            AUDIO_CRYPT._safe_filename_prefix("bad\nname")

        target = Path(FOLDER_PATHS.get_input_directory()) / "target.bin"
        target.write_bytes(b"encrypted")
        link = Path(FOLDER_PATHS.get_input_directory()) / "link.bin"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links are unavailable on this platform.")
        with self.assertRaisesRegex(ValueError, "cannot be opened safely"):
            AUDIO_CRYPT._read_local_encrypted_file(str(link))


class _FakeResponse:
    def __init__(self, chunks, headers=None):
        self._chunks = chunks
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size):
        yield from self._chunks


class DownloadTests(unittest.TestCase):
    def test_streaming_limit_and_empty_response(self):
        with (
            mock.patch.object(AUDIO_CRYPT, "MAX_ENCRYPTED_FILE_SIZE", 4),
            mock.patch.object(
                AUDIO_CRYPT.requests,
                "get",
                return_value=_FakeResponse([b"123", b"45"]),
            ),
        ):
            with self.assertRaisesRegex(ValueError, "safety limit"):
                AUDIO_CRYPT._download_encrypted_file("https://example.test/audio.bin")

        with mock.patch.object(
            AUDIO_CRYPT.requests, "get", return_value=_FakeResponse([])
        ):
            with self.assertRaisesRegex(ValueError, "empty"):
                AUDIO_CRYPT._download_encrypted_file("https://example.test/empty.bin")


class AudioEncodingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.ffmpeg = AUDIO_CRYPT._get_ffmpeg_executable()
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc))

    def test_all_documented_formats_encode_and_probe(self):
        sample_rate = 48000
        duration = 0.08
        frames = int(sample_rate * duration)
        pcm = bytearray()
        for index in range(frames):
            sample = 0.2 * math.sin(2.0 * math.pi * 440.0 * index / sample_rate)
            pcm.extend(struct.pack("<ff", sample, sample))

        with tempfile.TemporaryDirectory(prefix="audiocrypt_formats_") as directory:
            for extension in sorted(AUDIO_CRYPT.SUPPORTED_EXTENSIONS):
                with self.subTest(extension=extension):
                    output_path = os.path.join(directory, f"test.{extension}")
                    AUDIO_CRYPT._encode_pcm_bytes_to_file(
                        bytes(pcm), sample_rate, 2, extension, "192k", output_path
                    )
                    self.assertGreater(os.path.getsize(output_path), 0)
                    probe = subprocess.run(
                        [
                            self.ffmpeg,
                            "-v",
                            "error",
                            "-i",
                            output_path,
                            "-f",
                            "null",
                            "-",
                        ],
                        capture_output=True,
                        timeout=60,
                    )
                    self.assertEqual(
                        probe.returncode,
                        0,
                        probe.stderr.decode("utf-8", errors="replace"),
                    )

    def test_formats_accept_low_and_high_input_sample_rates(self):
        with tempfile.TemporaryDirectory(prefix="audiocrypt_rates_") as directory:
            for sample_rate in (8000, 96000):
                frames = int(sample_rate * 0.04)
                pcm = bytearray()
                for index in range(frames):
                    sample = 0.2 * math.sin(2.0 * math.pi * 440.0 * index / sample_rate)
                    pcm.extend(struct.pack("<ff", sample, sample))

                for extension in sorted(AUDIO_CRYPT.SUPPORTED_EXTENSIONS):
                    with self.subTest(sample_rate=sample_rate, extension=extension):
                        output_path = os.path.join(
                            directory, f"test_{sample_rate}.{extension}"
                        )
                        AUDIO_CRYPT._encode_pcm_bytes_to_file(
                            bytes(pcm),
                            sample_rate,
                            2,
                            extension,
                            "192k",
                            output_path,
                        )
                        probe = subprocess.run(
                            [
                                self.ffmpeg,
                                "-v",
                                "error",
                                "-i",
                                output_path,
                                "-f",
                                "null",
                                "-",
                            ],
                            capture_output=True,
                            timeout=60,
                        )
                        self.assertEqual(
                            probe.returncode,
                            0,
                            probe.stderr.decode("utf-8", errors="replace"),
                        )

    def test_every_bitrate_dropdown_value_encodes(self):
        sample_rate = 48000
        with tempfile.TemporaryDirectory(prefix="audiocrypt_bitrates_") as directory:
            for channels in (1, 2):
                pcm = bytearray()
                for index in range(1024):
                    sample = 0.2 * math.sin(2.0 * math.pi * 440.0 * index / sample_rate)
                    pcm.extend(
                        struct.pack("<" + "f" * channels, *([sample] * channels))
                    )

                for extension in sorted(AUDIO_CRYPT.SUPPORTED_EXTENSIONS):
                    for bitrate in AUDIO_CRYPT.BITRATE_OPTIONS:
                        with self.subTest(
                            channels=channels, extension=extension, bitrate=bitrate
                        ):
                            output_path = os.path.join(
                                directory,
                                f"test_{channels}ch_{bitrate}.{extension}",
                            )
                            AUDIO_CRYPT._encode_pcm_bytes_to_file(
                                bytes(pcm),
                                sample_rate,
                                channels,
                                extension,
                                bitrate,
                                output_path,
                            )
                            self.assertGreater(os.path.getsize(output_path), 0)

    def test_six_channel_audio_encodes_in_every_format(self):
        channels = 6
        sample_rate = 48000
        pcm = bytearray()
        for index in range(1024):
            sample = 0.1 * math.sin(2.0 * math.pi * 440.0 * index / sample_rate)
            pcm.extend(struct.pack("<" + "f" * channels, *([sample] * channels)))

        with tempfile.TemporaryDirectory(prefix="audiocrypt_channels_") as directory:
            for extension in sorted(AUDIO_CRYPT.SUPPORTED_EXTENSIONS):
                with self.subTest(extension=extension):
                    output_path = os.path.join(directory, f"test_6ch.{extension}")
                    AUDIO_CRYPT._encode_pcm_bytes_to_file(
                        bytes(pcm),
                        sample_rate,
                        channels,
                        extension,
                        "192k",
                        output_path,
                    )
                    self.assertGreater(os.path.getsize(output_path), 0)

    def test_audio_encrypt_node_handles_batch_and_bypass(self):
        frames = 256
        batches = []
        for frequency in (220.0, 440.0):
            samples = [
                0.2 * math.sin(2.0 * math.pi * frequency * index / 48000)
                for index in range(frames)
            ]
            batches.append([samples])
        audio = {"waveform": _FakeTensor(batches), "sample_rate": 48000}
        node = AUDIO_CRYPT.AudioEncrypt()

        plain_result = node.encrypt_audio(
            audio,
            False,
            "",
            "audio/wav",
            filename_prefix="NodePlain",
            subfolder="node-tests",
        )
        plain_paths = plain_result["result"][0]
        self.assertEqual(len(plain_paths), 2)
        self.assertEqual(len(plain_result["ui"]["audio"]), 2)
        for path in plain_paths:
            self.assertEqual(Path(path).suffix, ".wav")
            self.assertTrue(Path(path).read_bytes().startswith(b"RIFF"))

        encrypted_result = node.encrypt_audio(
            audio,
            True,
            "node-key",
            "audio/flac",
            filename_prefix="NodeEncrypted",
            subfolder="node-tests",
        )
        encrypted_paths = encrypted_result["result"][0]
        self.assertEqual(len(encrypted_paths), 2)
        self.assertEqual(AUDIO_CRYPT.AudioEncrypt.OUTPUT_IS_LIST, (True,))
        for path in encrypted_paths:
            extension, media = AUDIO_CRYPT._decrypt_media_bytes(
                Path(path).read_bytes(), "node-key"
            )
            self.assertEqual(extension, "flac")
            self.assertTrue(media.startswith(b"fLaC"))

    def test_encrypted_output_uses_audio_ui_descriptor(self):
        audio = {
            "waveform": _FakeTensor([[[0.0] * 256]]),
            "sample_rate": 48000,
        }

        encrypted_result = AUDIO_CRYPT.AudioEncrypt().encrypt_audio(
            audio,
            True,
            "node-key",
            "audio/wav",
            filename_prefix="EncryptedAudioUI",
            subfolder="node-tests",
        )
        encrypted_paths = encrypted_result["result"][0]
        expected_audio_ui = [
            {
                "filename": os.path.basename(path),
                "subfolder": "node-tests",
                "type": "output",
            }
            for path in encrypted_paths
        ]

        self.assertEqual(encrypted_result["ui"], {"audio": expected_audio_ui})

    def test_audio_encrypt_rolls_back_earlier_batch_files_on_failure(self):
        def failing_batch(*_args, **_kwargs):
            yield b"first-encoded-item"
            raise RuntimeError("second batch failed")

        output_directory = Path(FOLDER_PATHS.get_output_directory()) / "rollback-tests"
        with mock.patch.object(
            AUDIO_CRYPT, "_encode_audio_batch", side_effect=failing_batch
        ):
            with self.assertRaisesRegex(RuntimeError, "second batch failed"):
                AUDIO_CRYPT.AudioEncrypt().encrypt_audio(
                    None,
                    False,
                    "",
                    "audio/wav",
                    filename_prefix="RollbackTest",
                    subfolder="rollback-tests",
                )
        self.assertEqual(list(output_directory.glob("RollbackTest_*")), [])


class DecryptNodeTests(unittest.TestCase):
    def setUp(self):
        for getter in (
            FOLDER_PATHS.get_input_directory,
            FOLDER_PATHS.get_output_directory,
            FOLDER_PATHS.get_temp_directory,
        ):
            os.makedirs(getter(), exist_ok=True)
        self.media = b"RIFFsynthetic-wave"
        self.encrypted = AUDIO_CRYPT._encrypt_media_bytes(
            self.media, "wav", "decrypt-key"
        )
        self.fake_audio = {"waveform": "decoded", "sample_rate": 48000}

    def test_file_path_url_and_batch_nodes(self):
        encrypted_path = Path(FOLDER_PATHS.get_output_directory()) / "DecryptNode.bin"
        encrypted_path.write_bytes(self.encrypted)

        with mock.patch.object(
            AUDIO_CRYPT, "_load_audio_file", return_value=self.fake_audio
        ):
            file_result = AUDIO_CRYPT.AudioDecryptFromFile().decrypt_audio(
                "output/DecryptNode.bin", "decrypt-key"
            )
            self.assertEqual(file_result["result"][0], self.fake_audio)
            self.assertEqual(Path(file_result["result"][1]).read_bytes(), self.media)

            path_result = AUDIO_CRYPT.AudioDecryptFromPath().decrypt_audio(
                str(encrypted_path), "decrypt-key"
            )
            self.assertEqual(path_result["result"][0], self.fake_audio)

            with mock.patch.object(
                AUDIO_CRYPT, "_download_encrypted_file", return_value=self.encrypted
            ):
                url_result = AUDIO_CRYPT.AudioDecryptFromPath().decrypt_audio(
                    "https://example.test/remote.bin", "decrypt-key"
                )
            self.assertEqual(url_result["result"][0], self.fake_audio)

            batch_directory = Path(TEST_ROOT.name) / "batch"
            batch_directory.mkdir(exist_ok=True)
            (batch_directory / "valid.bin").write_bytes(self.encrypted)
            (batch_directory / "invalid.bin").write_bytes(b"broken")
            with mock.patch("builtins.print"):
                batch_result = AUDIO_CRYPT.AudioDecryptBatch().decrypt_batch(
                    str(batch_directory), "decrypt-key"
                )
            self.assertEqual(batch_result["result"][0], [self.fake_audio])
            self.assertEqual(len(batch_result["result"][1]), 1)
            self.assertEqual(AUDIO_CRYPT.AudioDecryptBatch.OUTPUT_IS_LIST, (True, True))

    def test_batch_rejects_empty_directory(self):
        with self.assertRaisesRegex(ValueError, "cannot be empty"):
            AUDIO_CRYPT.AudioDecryptBatch().decrypt_batch("", "decrypt-key")


if __name__ == "__main__":
    unittest.main()
