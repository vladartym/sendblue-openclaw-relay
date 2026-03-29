import logging
import os
import subprocess
import tempfile
import uuid

logger = logging.getLogger(__name__)

MEDIA_DIR = os.environ.get("MEDIA_DIR", os.path.join(os.path.dirname(__file__), "media"))
RELAY_BASE_URL = os.environ.get("RELAY_BASE_URL", "http://localhost:8000")


def convert_to_caf(source_path):
    dest_dir = os.path.join(MEDIA_DIR, "voice_notes")
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, f"{uuid.uuid4().hex}.caf")

    try:
        subprocess.run(
            ["ffmpeg", "-i", source_path, "-acodec", "libopus", "-b:a", "24k", "-y", dest_path],
            capture_output=True,
            timeout=30,
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        logger.error(f"ffmpeg CAF conversion failed: {e}")
        return None

    return dest_path


def convert_bytes_to_caf(audio_bytes, original_extension=""):
    suffix = original_extension if original_extension.startswith(".") else f".{original_extension}"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        return convert_to_caf(tmp_path)
    finally:
        os.unlink(tmp_path)


def convert_to_ogg(source_path):
    dest_dir = os.path.join(MEDIA_DIR, "voice_notes")
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, f"{uuid.uuid4().hex}.ogg")

    try:
        subprocess.run(
            ["ffmpeg", "-i", source_path, "-acodec", "libopus", "-b:a", "24k", "-y", dest_path],
            capture_output=True,
            timeout=30,
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        logger.error(f"ffmpeg OGG conversion failed: {e}")
        return None

    return dest_path


def convert_bytes_to_ogg(audio_bytes, original_extension=""):
    suffix = original_extension if original_extension.startswith(".") else f".{original_extension}"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        return convert_to_ogg(tmp_path)
    finally:
        os.unlink(tmp_path)


def media_url(file_path):
    rel = os.path.relpath(file_path, MEDIA_DIR)
    base = RELAY_BASE_URL.rstrip("/")
    return f"{base}/media/{rel}"
