import hashlib
import hmac
import itertools
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import wave
from urllib.parse import unquote, urlparse

import folder_paths
import requests


HEADER_SIZE = 16
SALT_SIZE = 16
GCM_NONCE_SIZE = 16
GCM_TAG_SIZE = 16
MAX_ENCRYPTED_FILE_SIZE = 512 * 1024 * 1024
REMOTE_TOTAL_TIMEOUT_SECONDS = 300

AUDIO_FORMATS = {
    "audio/flac": "flac",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/m4a": "m4a",
    "audio/ogg": "ogg",
    "audio/opus": "opus",
    "audio/aac": "aac",
    "audio/webm": "webm",
    "audio/wma": "wma",
}
SUPPORTED_EXTENSIONS = frozenset(AUDIO_FORMATS.values())
BITRATE_OPTIONS = ["64k", "96k", "128k", "192k", "256k", "320k"]
ALGORITHMS = ("AES-GCM", "AES-CBC")


def _padded_header(value, field_name):
    try:
        encoded = value.encode("ascii")
    except (AttributeError, UnicodeEncodeError) as exc:
        raise ValueError(f"{field_name} must contain ASCII characters only.") from exc
    if not encoded or len(encoded) > HEADER_SIZE:
        raise ValueError(
            f"{field_name} must be between 1 and {HEADER_SIZE} ASCII bytes."
        )
    return encoded.ljust(HEADER_SIZE, b" ")


def _require_key(key):
    if not isinstance(key, str) or not key:
        raise ValueError("AudioCrypt 缺少节点参数 key。请填写加密密钥，解密时使用生成文件时填写的同一密钥。")


def _load_crypto():
    try:
        from Crypto.Cipher import AES
        from Crypto.Util.Padding import pad, unpad
    except ImportError as exc:
        raise RuntimeError(
            "AudioCrypt 缺少加解密依赖 pycryptodome。请在 ComfyUI 的 Python 环境中安装 pycryptodome 离线 wheel。"
        ) from exc
    return AES, pad, unpad


def _derive_file_key(key, salt):
    _require_key(key)
    master_key = hashlib.sha256(key.encode("utf-8")).digest()
    return hmac.new(master_key, salt, hashlib.sha256).digest()


def _encrypt_media_bytes(media_bytes, extension, key, algorithm="AES-GCM"):
    """Encrypt bytes using the same on-disk container as VideoCrypt."""
    extension = str(extension).lower().lstrip(".")
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported audio extension: {extension}")
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unsupported encryption algorithm: {algorithm}")
    if not isinstance(media_bytes, (bytes, bytearray)) or not media_bytes:
        raise ValueError("Encoded audio is empty.")

    salt = os.urandom(SALT_SIZE)
    file_key = _derive_file_key(key, salt)
    AES, pad, _ = _load_crypto()
    plaintext = _padded_header(extension.upper(), "Audio format") + bytes(media_bytes)
    container = bytearray(_padded_header(algorithm, "Algorithm"))
    container.extend(salt)

    if algorithm == "AES-CBC":
        cipher = AES.new(file_key, AES.MODE_CBC)
        container.extend(cipher.iv)
        container.extend(cipher.encrypt(pad(plaintext, AES.block_size)))
    else:
        nonce = os.urandom(GCM_NONCE_SIZE)
        cipher = AES.new(file_key, AES.MODE_GCM, nonce=nonce, mac_len=GCM_TAG_SIZE)
        ciphertext, tag = cipher.encrypt_and_digest(plaintext)
        container.extend(nonce)
        container.extend(tag)
        container.extend(ciphertext)

    return bytes(container)


def _decode_ascii_header(value, field_name):
    try:
        decoded = value.rstrip(b" ").decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid {field_name} header.") from exc
    if not decoded:
        raise ValueError(f"Missing {field_name} header.")
    return decoded


def _decrypt_media_bytes(encrypted_content, key):
    """Return ``(extension, media_bytes)`` from a VideoCrypt-compatible file."""
    if not isinstance(encrypted_content, (bytes, bytearray)):
        raise ValueError("Encrypted content must be bytes.")
    encrypted_content = bytes(encrypted_content)
    if len(encrypted_content) < HEADER_SIZE + SALT_SIZE:
        raise ValueError("Encrypted file is truncated before the salt.")

    algorithm = _decode_ascii_header(encrypted_content[:HEADER_SIZE], "algorithm")
    if algorithm not in ALGORITHMS:
        raise ValueError("Encrypted file has an unsupported algorithm header.")

    salt = encrypted_content[HEADER_SIZE : HEADER_SIZE + SALT_SIZE]
    encrypted_payload = encrypted_content[HEADER_SIZE + SALT_SIZE :]
    file_key = _derive_file_key(key, salt)

    AES, _, unpad = _load_crypto()
    if algorithm == "AES-CBC":
        if len(encrypted_payload) < AES.block_size * 3:
            raise ValueError("AES-CBC payload is truncated.")
        iv = encrypted_payload[: AES.block_size]
        ciphertext = encrypted_payload[AES.block_size :]
        if not ciphertext or len(ciphertext) % AES.block_size:
            raise ValueError("AES-CBC ciphertext has an invalid length.")
        try:
            cipher = AES.new(file_key, AES.MODE_CBC, iv=iv)
            plaintext = unpad(cipher.decrypt(ciphertext), AES.block_size)
        except ValueError as exc:
            raise ValueError(
                "Decryption failed: the key is wrong or the file is damaged."
            ) from exc
    else:
        minimum = GCM_NONCE_SIZE + GCM_TAG_SIZE + HEADER_SIZE + 1
        if len(encrypted_payload) < minimum:
            raise ValueError("AES-GCM payload is truncated.")
        nonce = encrypted_payload[:GCM_NONCE_SIZE]
        tag = encrypted_payload[GCM_NONCE_SIZE : GCM_NONCE_SIZE + GCM_TAG_SIZE]
        ciphertext = encrypted_payload[GCM_NONCE_SIZE + GCM_TAG_SIZE :]
        try:
            cipher = AES.new(file_key, AES.MODE_GCM, nonce=nonce, mac_len=GCM_TAG_SIZE)
            plaintext = cipher.decrypt_and_verify(ciphertext, tag)
        except ValueError as exc:
            raise ValueError(
                "Decryption failed: the key is wrong or the file is damaged."
            ) from exc

    if len(plaintext) < HEADER_SIZE:
        raise ValueError("Decrypted payload is missing its audio format header.")
    extension = (
        _decode_ascii_header(plaintext[:HEADER_SIZE], "audio format")
        .lower()
        .lstrip(".")
    )
    if not re.fullmatch(r"[a-z0-9]{1,16}", extension or ""):
        raise ValueError("Decrypted audio format header is invalid.")
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Encrypted file contains unsupported audio format: {extension}"
        )

    media_bytes = plaintext[HEADER_SIZE:]
    if not media_bytes:
        raise ValueError("Decrypted audio payload is empty.")
    return extension, media_bytes


def _get_ffmpeg_executable():
    try:
        import imageio_ffmpeg

        executable = imageio_ffmpeg.get_ffmpeg_exe()
        if executable and os.path.isfile(executable):
            return executable
    except Exception:
        pass

    executable = shutil.which("ffmpeg")
    if executable:
        return executable
    raise RuntimeError(
        "AudioCrypt 缺少 ffmpeg。请把 ffmpeg 可执行文件所在目录加入 ComfyUI 进程的 PATH，"
        "或在 ComfyUI 的 Python 环境中安装适用于本机的 imageio-ffmpeg 离线 wheel。"
    )


def _cap_bitrate(bitrate, maximum_kbps):
    requested_kbps = int(bitrate.removesuffix("k"))
    return bitrate if requested_kbps <= maximum_kbps else f"{maximum_kbps}k"


def _codec_arguments(extension, bitrate, sample_rate, channels):
    if bitrate not in BITRATE_OPTIONS:
        raise ValueError(f"Unsupported bitrate: {bitrate}")

    if extension == "wav":
        return ["-c:a", "pcm_s16le"]
    if extension == "flac":
        return ["-c:a", "flac"]

    channel_arguments = ["-ac", "2"] if channels > 2 else []
    if extension == "mp3":
        return [
            "-ar",
            "48000",
            *channel_arguments,
            "-c:a",
            "libmp3lame",
            "-b:a",
            bitrate,
        ]
    if extension == "m4a":
        return [
            "-ar",
            "48000",
            *channel_arguments,
            "-c:a",
            "aac",
            "-b:a",
            bitrate,
            "-movflags",
            "+faststart",
        ]
    if extension == "ogg":
        effective_bitrate = _cap_bitrate(bitrate, 192) if channels == 1 else bitrate
        return [
            "-ar",
            "48000",
            *channel_arguments,
            "-c:a",
            "libvorbis",
            "-b:a",
            effective_bitrate,
        ]
    if extension == "opus":
        effective_bitrate = _cap_bitrate(bitrate, 256) if channels == 1 else bitrate
        return [
            "-ar",
            "48000",
            *channel_arguments,
            "-c:a",
            "libopus",
            "-b:a",
            effective_bitrate,
            "-f",
            "opus",
        ]
    if extension == "aac":
        return [
            "-ar",
            "48000",
            *channel_arguments,
            "-c:a",
            "aac",
            "-b:a",
            bitrate,
            "-f",
            "adts",
        ]
    if extension == "webm":
        effective_bitrate = _cap_bitrate(bitrate, 256) if channels == 1 else bitrate
        return [
            "-ar",
            "48000",
            *channel_arguments,
            "-c:a",
            "libopus",
            "-b:a",
            effective_bitrate,
        ]
    if extension == "wma":
        return [
            "-ar",
            "48000",
            *channel_arguments,
            "-c:a",
            "wmav2",
            "-b:a",
            bitrate,
        ]
    raise ValueError(f"Unsupported audio extension: {extension}")


def _encode_pcm_bytes_to_file(
    pcm_bytes, sample_rate, channels, extension, bitrate, output_path
):
    ffmpeg = _get_ffmpeg_executable()
    command = [
        ffmpeg,
        "-v",
        "error",
        "-nostdin",
        "-y",
        "-f",
        "f32le",
        "-ar",
        str(sample_rate),
        "-ac",
        str(channels),
        "-i",
        "pipe:0",
        "-vn",
        "-map_metadata",
        "-1",
        *_codec_arguments(extension, bitrate, sample_rate, channels),
        output_path,
    ]
    try:
        process = subprocess.run(
            command, input=pcm_bytes, capture_output=True, timeout=600
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"FFmpeg timed out while encoding {extension} audio."
        ) from exc
    except OSError as exc:
        raise RuntimeError(f"Failed to start FFmpeg: {exc}") from exc

    if process.returncode != 0:
        stderr = process.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"FFmpeg failed to encode {extension} audio: {stderr[-4000:]}"
        )
    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"FFmpeg produced an empty {extension} file.")


def _normalise_audio(audio):
    if (
        not isinstance(audio, dict)
        or "waveform" not in audio
        or "sample_rate" not in audio
    ):
        raise ValueError(
            'Audio must be a ComfyUI AUDIO dictionary with "waveform" and "sample_rate".'
        )
    waveform = audio["waveform"]
    if waveform is None or not hasattr(waveform, "dim"):
        raise ValueError("Audio waveform must be a torch.Tensor.")

    dimensions = waveform.dim()
    if dimensions == 1:
        waveform = waveform.unsqueeze(0).unsqueeze(0)
    elif dimensions == 2:
        waveform = waveform.unsqueeze(0)
    elif dimensions != 3:
        raise ValueError(
            f"Audio waveform must have shape (B,C,T); received {tuple(waveform.shape)}."
        )

    if (
        waveform.numel() == 0
        or waveform.shape[0] < 1
        or waveform.shape[1] < 1
        or waveform.shape[2] < 1
    ):
        raise ValueError("Audio waveform is empty.")
    if waveform.shape[1] > 8:
        raise ValueError(
            f"Audio has too many channels: {waveform.shape[1]} (maximum 8)."
        )

    try:
        sample_rate = int(audio["sample_rate"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Audio sample_rate must be a positive integer.") from exc
    if sample_rate <= 0 or sample_rate > 768000:
        raise ValueError(
            f"Audio sample_rate is outside the supported range: {sample_rate}"
        )
    return waveform, sample_rate


def _encode_audio_batch(audio, extension, bitrate):
    waveform, sample_rate = _normalise_audio(audio)
    temp_directory = folder_paths.get_temp_directory()
    os.makedirs(temp_directory, exist_ok=True)

    for batch_item in waveform:
        item = batch_item.detach().cpu().float().contiguous()
        channels = int(item.shape[0])
        interleaved = (
            item.transpose(0, 1).contiguous().numpy().astype("<f4", copy=False)
        )
        pcm_bytes = interleaved.tobytes()

        descriptor, temp_path = tempfile.mkstemp(
            prefix="audiocrypt_encode_", suffix=f".{extension}", dir=temp_directory
        )
        os.close(descriptor)
        try:
            _encode_pcm_bytes_to_file(
                pcm_bytes, sample_rate, channels, extension, bitrate, temp_path
            )
            with open(temp_path, "rb") as encoded_file:
                encoded_size = os.fstat(encoded_file.fileno()).st_size
                if encoded_size > MAX_ENCRYPTED_FILE_SIZE:
                    raise ValueError(
                        f"Encoded audio exceeds the "
                        f"{MAX_ENCRYPTED_FILE_SIZE // (1024 * 1024)} MB safety limit."
                    )
                encoded_audio = encoded_file.read(MAX_ENCRYPTED_FILE_SIZE + 1)
                if len(encoded_audio) > MAX_ENCRYPTED_FILE_SIZE:
                    raise ValueError(
                        f"Encoded audio exceeds the "
                        f"{MAX_ENCRYPTED_FILE_SIZE // (1024 * 1024)} MB safety limit."
                    )
        finally:
            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass
        yield encoded_audio


def _safe_output_directory(subfolder):
    base_directory = os.path.realpath(folder_paths.get_output_directory())
    raw_subfolder = str(subfolder or "").strip()
    if not raw_subfolder:
        os.makedirs(base_directory, exist_ok=True)
        return base_directory, ""
    if "\x00" in raw_subfolder or os.path.isabs(raw_subfolder):
        raise ValueError(
            "subfolder must be a relative path inside the ComfyUI output directory."
        )

    normalised = os.path.normpath(raw_subfolder.replace("\\", os.sep))
    if normalised in ("", "."):
        os.makedirs(base_directory, exist_ok=True)
        return base_directory, ""
    if normalised == ".." or normalised.startswith(".." + os.sep):
        raise ValueError("subfolder cannot escape the ComfyUI output directory.")

    output_directory = os.path.realpath(os.path.join(base_directory, normalised))
    try:
        is_inside = (
            os.path.commonpath([base_directory, output_directory]) == base_directory
        )
    except ValueError:
        is_inside = False
    if not is_inside:
        raise ValueError("subfolder cannot escape the ComfyUI output directory.")
    os.makedirs(output_directory, exist_ok=True)
    return output_directory, normalised.replace(os.sep, "/")


def _safe_filename_prefix(filename_prefix):
    prefix = str(filename_prefix or "").strip()
    if not prefix:
        raise ValueError("filename_prefix cannot be empty.")
    if (
        prefix in (".", "..")
        or len(prefix) > 128
        or any(ord(character) < 32 for character in prefix)
        or "/" in prefix
        or "\\" in prefix
    ):
        raise ValueError(
            "filename_prefix must be a filename of at most 128 printable characters, not a path."
        )
    return prefix


def _write_unique_bytes(output_directory, filename_prefix, extension, content):
    filename_prefix = _safe_filename_prefix(filename_prefix)
    if not extension.startswith("."):
        extension = "." + extension

    for counter in itertools.count(1):
        filename = f"{filename_prefix}_{counter:05}{extension}"
        output_path = os.path.join(output_directory, filename)
        try:
            descriptor = os.open(
                output_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644
            )
        except FileExistsError:
            continue

        try:
            with os.fdopen(descriptor, "wb") as output_file:
                output_file.write(content)
        except Exception:
            try:
                os.remove(output_path)
            except FileNotFoundError:
                pass
            raise
        return output_path, filename


def _load_with_torchaudio(audio_path):
    try:
        import torchaudio
    except (ImportError, OSError):
        return None

    last_error = None
    for backend in ("soundfile", "ffmpeg", "sox", None):
        try:
            if backend is None:
                return torchaudio.load(audio_path)
            return torchaudio.load(audio_path, backend=backend)
        except TypeError:
            try:
                return torchaudio.load(audio_path)
            except Exception as exc:
                last_error = exc
                break
        except Exception as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    return None


def _load_with_soundfile(audio_path):
    try:
        import soundfile as sf
        import torch
    except (ImportError, OSError):
        return None

    data, sample_rate = sf.read(audio_path, always_2d=True, dtype="float32")
    waveform = torch.from_numpy(data.T.copy())
    return waveform, int(sample_rate)


def _convert_to_pcm_wav(audio_path):
    temp_directory = folder_paths.get_temp_directory()
    os.makedirs(temp_directory, exist_ok=True)
    descriptor, wav_path = tempfile.mkstemp(
        prefix="audiocrypt_decode_", suffix=".wav", dir=temp_directory
    )
    os.close(descriptor)
    command = [
        _get_ffmpeg_executable(),
        "-v",
        "error",
        "-nostdin",
        "-y",
        "-i",
        audio_path,
        "-vn",
        "-c:a",
        "pcm_s16le",
        wav_path,
    ]
    try:
        process = subprocess.run(command, capture_output=True, timeout=600)
        if process.returncode != 0:
            stderr = process.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"FFmpeg could not decode audio: {stderr[-4000:]}")
        return wav_path
    except Exception:
        try:
            os.remove(wav_path)
        except FileNotFoundError:
            pass
        raise


def _load_pcm_wav(wav_path):
    import torch

    with wave.open(wav_path, "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_rate = wav_file.getframerate()
        sample_width = wav_file.getsampwidth()
        frame_count = wav_file.getnframes()
        pcm_bytes = wav_file.readframes(frame_count)
    if sample_width != 2:
        raise ValueError(
            f"Expected 16-bit PCM WAV, received {sample_width * 8}-bit audio."
        )
    if not pcm_bytes:
        raise ValueError("Decoded WAV is empty.")

    waveform = torch.frombuffer(bytearray(pcm_bytes), dtype=torch.int16)
    waveform = waveform.reshape(-1, channels).transpose(0, 1).float() / 32768.0
    return waveform.contiguous(), int(sample_rate)


def _normalise_loaded_audio(waveform, sample_rate):
    if waveform.dim() == 1:
        waveform = waveform.unsqueeze(0)
    if waveform.dim() == 2:
        waveform = waveform.unsqueeze(0)
    if waveform.dim() != 3 or waveform.numel() == 0:
        raise ValueError("Decoded audio did not produce a non-empty (B,C,T) waveform.")
    return {"waveform": waveform.float().contiguous(), "sample_rate": int(sample_rate)}


def _load_audio_file(audio_path):
    errors = []
    try:
        result = _load_with_torchaudio(audio_path)
        if result is not None:
            return _normalise_loaded_audio(*result)
    except Exception as exc:
        errors.append(f"torchaudio: {exc}")

    try:
        result = _load_with_soundfile(audio_path)
        if result is not None:
            return _normalise_loaded_audio(*result)
    except Exception as exc:
        errors.append(f"soundfile: {exc}")

    converted_path = None
    try:
        converted_path = _convert_to_pcm_wav(audio_path)
        return _normalise_loaded_audio(*_load_pcm_wav(converted_path))
    except Exception as exc:
        errors.append(f"ffmpeg: {exc}")
    finally:
        if converted_path:
            try:
                os.remove(converted_path)
            except FileNotFoundError:
                pass

    raise RuntimeError("Unable to load decrypted audio. " + " | ".join(errors))


def _safe_temp_prefix(filename_prefix):
    prefix = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(filename_prefix or "decrypted_audio"))
    return prefix[:80].strip("._") or "decrypted_audio"


def _decrypt_to_audio(encrypted_content, key, filename_prefix):
    extension, media_bytes = _decrypt_media_bytes(encrypted_content, key)
    temp_directory = folder_paths.get_temp_directory()
    os.makedirs(temp_directory, exist_ok=True)
    descriptor, audio_path = tempfile.mkstemp(
        prefix=_safe_temp_prefix(filename_prefix) + "_",
        suffix=f".{extension}",
        dir=temp_directory,
    )
    try:
        with os.fdopen(descriptor, "wb") as audio_file:
            audio_file.write(media_bytes)
        audio = _load_audio_file(audio_path)
    except Exception:
        try:
            os.remove(audio_path)
        except FileNotFoundError:
            pass
        raise
    return audio, audio_path


def _temp_ui_result(audio_path):
    return {
        "filename": os.path.basename(audio_path),
        "subfolder": "",
        "type": "temp",
    }


def _list_encrypted_files():
    files = []
    for label, root_directory in (
        ("input", folder_paths.get_input_directory()),
        ("output", folder_paths.get_output_directory()),
    ):
        if not os.path.isdir(root_directory):
            continue
        for root, _, filenames in os.walk(root_directory):
            for filename in filenames:
                if filename.lower().endswith(".bin"):
                    relative_path = os.path.relpath(
                        os.path.join(root, filename), root_directory
                    )
                    files.append(f"{label}/{relative_path.replace(os.sep, '/')}")
    return sorted(files)


def _resolve_encrypted_selection(encrypted_file):
    value = str(encrypted_file or "")
    if "/" not in value:
        raise ValueError("Select an encrypted file from the input or output directory.")
    label, relative_path = value.split("/", 1)
    roots = {
        "input": folder_paths.get_input_directory(),
        "output": folder_paths.get_output_directory(),
    }
    if label not in roots:
        raise ValueError("Encrypted file must be selected from input or output.")

    root_directory = os.path.realpath(roots[label])
    candidate = os.path.realpath(
        os.path.join(root_directory, relative_path.replace("/", os.sep))
    )
    try:
        is_inside = os.path.commonpath([root_directory, candidate]) == root_directory
    except ValueError:
        is_inside = False
    if not is_inside:
        raise ValueError("Encrypted file path escapes its ComfyUI directory.")
    if not os.path.isfile(candidate):
        raise FileNotFoundError(f"Encrypted file not found: {candidate}")
    return candidate


def _read_local_encrypted_file(file_path):
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(file_path, flags)
    except FileNotFoundError:
        raise FileNotFoundError(f"Encrypted file not found: {file_path}") from None
    except OSError as exc:
        raise ValueError(
            f"Encrypted file cannot be opened safely: {file_path}"
        ) from exc

    try:
        file_stat = os.fstat(descriptor)
        if not stat.S_ISREG(file_stat.st_mode):
            raise ValueError("Encrypted input must be a regular file.")
        if file_stat.st_size <= 0:
            raise ValueError(f"Encrypted file is empty: {file_path}")
        if file_stat.st_size > MAX_ENCRYPTED_FILE_SIZE:
            raise ValueError(
                f"Encrypted file exceeds the "
                f"{MAX_ENCRYPTED_FILE_SIZE // (1024 * 1024)} MB safety limit."
            )

        content = bytearray()
        with os.fdopen(descriptor, "rb") as encrypted_file:
            descriptor = None
            while True:
                chunk = encrypted_file.read(64 * 1024)
                if not chunk:
                    break
                content.extend(chunk)
                if len(content) > MAX_ENCRYPTED_FILE_SIZE:
                    raise ValueError(
                        f"Encrypted file exceeds the "
                        f"{MAX_ENCRYPTED_FILE_SIZE // (1024 * 1024)} MB safety limit."
                    )
        return bytes(content)
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _download_encrypted_file(url):
    headers = {
        "User-Agent": "ComfyUI-AudioCrypt/1.0",
        "Accept": "application/octet-stream,*/*",
    }
    started_at = time.monotonic()
    try:
        with requests.get(
            url, stream=True, headers=headers, timeout=(10, 180)
        ) as response:
            response.raise_for_status()
            content_length = response.headers.get("Content-Length")
            if content_length:
                try:
                    declared_size = int(content_length)
                except ValueError:
                    declared_size = None
                if (
                    declared_size is not None
                    and declared_size > MAX_ENCRYPTED_FILE_SIZE
                ):
                    raise ValueError(
                        f"Remote encrypted file exceeds the "
                        f"{MAX_ENCRYPTED_FILE_SIZE // (1024 * 1024)} MB safety limit."
                    )
            content = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                if time.monotonic() - started_at > REMOTE_TOTAL_TIMEOUT_SECONDS:
                    raise TimeoutError(
                        f"Remote encrypted file download exceeded "
                        f"{REMOTE_TOTAL_TIMEOUT_SECONDS} seconds."
                    )
                content.extend(chunk)
                if len(content) > MAX_ENCRYPTED_FILE_SIZE:
                    raise ValueError(
                        f"Remote encrypted file exceeds the "
                        f"{MAX_ENCRYPTED_FILE_SIZE // (1024 * 1024)} MB safety limit."
                    )
    except requests.RequestException as exc:
        raise RuntimeError(f"Failed to download encrypted audio: {exc}") from exc
    if not content:
        raise ValueError("Remote encrypted file is empty.")
    return bytes(content)


class AudioEncrypt:
    OUTPUT_NODE = True
    OUTPUT_IS_LIST = (True,)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "encrypt": ("BOOLEAN", {"default": True}),
                "key": ("STRING", {"multiline": False, "default": ""}),
                "format": (list(AUDIO_FORMATS), {"default": "audio/flac"}),
            },
            "optional": {
                "algorithm": (list(ALGORITHMS), {"default": "AES-GCM"}),
                "bitrate": (BITRATE_OPTIONS, {"default": "192k"}),
                "filename_prefix": ("STRING", {"default": "AudioCrypt"}),
                "subfolder": ("STRING", {"default": ""}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("file_paths",)
    FUNCTION = "encrypt_audio"
    CATEGORY = "AudioCrypt"

    def encrypt_audio(
        self,
        audio,
        encrypt,
        key,
        format,
        algorithm="AES-GCM",
        bitrate="192k",
        filename_prefix="AudioCrypt",
        subfolder="",
    ):
        if format not in AUDIO_FORMATS:
            raise ValueError(f"Unsupported audio format: {format}")
        if encrypt:
            _require_key(key)
            _load_crypto()
        if algorithm not in ALGORITHMS:
            raise ValueError(f"Unsupported encryption algorithm: {algorithm}")
        if bitrate not in BITRATE_OPTIONS:
            raise ValueError(f"Unsupported bitrate: {bitrate}")

        extension = AUDIO_FORMATS[format]
        output_directory, display_subfolder = _safe_output_directory(subfolder)
        filename_prefix = _safe_filename_prefix(filename_prefix)
        encoded_batch = _encode_audio_batch(audio, extension, bitrate)
        output_paths = []
        ui_audio = []

        try:
            for media_bytes in encoded_batch:
                maximum_media_size = (
                    MAX_ENCRYPTED_FILE_SIZE - 96 if encrypt else MAX_ENCRYPTED_FILE_SIZE
                )
                if len(media_bytes) > maximum_media_size:
                    raise ValueError(
                        f"Encoded audio is too large for the "
                        f"{MAX_ENCRYPTED_FILE_SIZE // (1024 * 1024)} MB output limit."
                    )
                if encrypt:
                    output_bytes = _encrypt_media_bytes(
                        media_bytes, extension, key, algorithm
                    )
                    output_extension = ".bin"
                else:
                    output_bytes = media_bytes
                    output_extension = f".{extension}"
                if len(output_bytes) > MAX_ENCRYPTED_FILE_SIZE:
                    raise ValueError(
                        f"Encoded output exceeds the "
                        f"{MAX_ENCRYPTED_FILE_SIZE // (1024 * 1024)} MB safety limit."
                    )

                output_path, filename = _write_unique_bytes(
                    output_directory, filename_prefix, output_extension, output_bytes
                )
                output_paths.append(output_path)
                ui_audio.append(
                    {
                        "filename": filename,
                        "subfolder": display_subfolder,
                        "type": "output",
                    }
                )
        except Exception:
            for output_path in reversed(output_paths):
                try:
                    os.remove(output_path)
                except OSError as exc:
                    print(
                        f"### AudioCrypt: Could not roll back partial output "
                        f"{output_path}: {exc}"
                    )
            raise

        return {"ui": {"audio": ui_audio}, "result": (output_paths,)}


class AudioDecryptShared:
    def _decrypt_content(
        self, encrypted_content, key, filename_prefix="decrypted_audio"
    ):
        _require_key(key)
        audio, audio_path = _decrypt_to_audio(encrypted_content, key, filename_prefix)
        return {
            "ui": {"audio": [_temp_ui_result(audio_path)]},
            "result": (audio, audio_path),
        }


class AudioDecryptFromFile(AudioDecryptShared):
    @classmethod
    def INPUT_TYPES(cls):
        files = _list_encrypted_files()
        if not files:
            files = ["No .bin files found"]
        return {
            "required": {
                "encrypted_file": (files,),
                "key": ("STRING", {"multiline": False, "default": ""}),
            }
        }

    RETURN_TYPES = ("AUDIO", "STRING")
    RETURN_NAMES = ("audio", "audio_path")
    FUNCTION = "decrypt_audio"
    CATEGORY = "AudioCrypt"

    def decrypt_audio(self, encrypted_file, key):
        _require_key(key)
        _load_crypto()
        encrypted_path = _resolve_encrypted_selection(encrypted_file)
        encrypted_content = _read_local_encrypted_file(encrypted_path)
        filename_prefix = os.path.splitext(os.path.basename(encrypted_path))[0]
        return self._decrypt_content(encrypted_content, key, filename_prefix)


class AudioDecryptFromPath(AudioDecryptShared):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "url_or_path": ("STRING", {"multiline": False, "default": ""}),
                "key": ("STRING", {"multiline": False, "default": ""}),
            }
        }

    RETURN_TYPES = ("AUDIO", "STRING")
    RETURN_NAMES = ("audio", "audio_path")
    FUNCTION = "decrypt_audio"
    CATEGORY = "AudioCrypt"

    def decrypt_audio(self, url_or_path, key):
        _require_key(key)
        _load_crypto()
        value = str(url_or_path or "").strip()
        if not value:
            raise ValueError("URL/Path cannot be empty.")
        parsed = urlparse(value)
        if parsed.scheme.lower() in ("http", "https"):
            encrypted_content = _download_encrypted_file(value)
            url_filename = os.path.basename(unquote(parsed.path))
            filename_prefix = os.path.splitext(url_filename)[0] or "decrypted_audio"
        else:
            encrypted_path = os.path.abspath(os.path.expanduser(value))
            encrypted_content = _read_local_encrypted_file(encrypted_path)
            filename_prefix = os.path.splitext(os.path.basename(encrypted_path))[0]
        return self._decrypt_content(encrypted_content, key, filename_prefix)


class AudioDecryptBatch:
    OUTPUT_IS_LIST = (True, True)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "directory": ("STRING", {"multiline": False, "default": ""}),
                "key": ("STRING", {"multiline": False, "default": ""}),
            }
        }

    RETURN_TYPES = ("AUDIO", "STRING")
    RETURN_NAMES = ("audios", "audio_paths")
    FUNCTION = "decrypt_batch"
    CATEGORY = "AudioCrypt"

    def decrypt_batch(self, directory, key):
        _require_key(key)
        _load_crypto()
        directory = str(directory or "").strip()
        if not directory:
            raise ValueError("Directory cannot be empty.")
        directory = os.path.abspath(os.path.expanduser(directory))
        if not os.path.isdir(directory):
            raise FileNotFoundError(f"Directory not found: {directory}")

        audio_items = []
        audio_paths = []
        ui_results = []
        encrypted_paths = []
        for root, _, filenames in os.walk(directory):
            for filename in filenames:
                if filename.lower().endswith(".bin"):
                    encrypted_paths.append(os.path.join(root, filename))

        for encrypted_path in sorted(encrypted_paths):
            try:
                content = _read_local_encrypted_file(encrypted_path)
                prefix = os.path.splitext(os.path.basename(encrypted_path))[0]
                audio, audio_path = _decrypt_to_audio(content, key, prefix)
                audio_items.append(audio)
                audio_paths.append(audio_path)
                ui_results.append(_temp_ui_result(audio_path))
            except Exception as exc:
                print(
                    f"### AudioCrypt: Failed to decrypt {encrypted_path}; skipping. Error: {exc}"
                )

        return {
            "ui": {"audio": ui_results},
            "result": (audio_items, audio_paths),
        }
