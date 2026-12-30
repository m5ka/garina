"""Spoken recordings of headwords, example sentences and citations: checking, encoding, serving.

The browser turns what the microphone gave it (each records another format) into plain samples
and sends those as a WAV file of exactly one shape (frontend/src/lib/audio.js). So no audio
decoder ever runs on an upload: the header is compared with the only one accepted, and LAME makes
an MP3, which every browser plays, from the samples. Nothing else of the upload is kept.
Files are named after a random hex string and never change: a new take is a new recording.
"""

import datetime as dt
import secrets
import struct
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

# keep in step with frontend/src/lib/audio.js, and MAX_BYTES with frontend/Caddyfile (@recording)
RATE = 24_000  # samples a second: everything up to 12 kHz, ample for speech
MAX_SECONDS = 30
MIN_SECONDS = 0.1
BIT_RATE = 64  # kbit/s: 8 KB a second
_HEADER = struct.Struct("<4sI4s4sIHHIIHH4sI")
MAX_BYTES = _HEADER.size + MAX_SECONDS * RATE * 2
UNUSED_FOR = dt.timedelta(days=1)


class RecordingError(ValueError):
    pass


def folder() -> Path:
    path = Path(settings.GARINA_RECORDINGS_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def path_for(name: str) -> Path:
    return folder() / f"{name}.mp3"


def url_for(name: str) -> str:
    return f"/api/recording-files/{name}.mp3"


def _samples(upload) -> bytes:
    """The samples of a WAV file: 16-bit mono at RATE with nothing but its header before them."""
    if upload.size > MAX_BYTES:
        raise RecordingError(f"The recording is too long (at most {MAX_SECONDS} seconds).")
    data = upload.read()
    size = len(data) - _HEADER.size
    if size < 0 or data[:_HEADER.size] != _HEADER.pack(
            b"RIFF", len(data) - 8, b"WAVE", b"fmt ", 16, 1, 1, RATE, RATE * 2, 2, 16, b"data", size) or size % 2:
        raise RecordingError("That file is not a recording made on this site.")
    if size < MIN_SECONDS * RATE * 2:
        raise RecordingError("The recording is too short.")
    return data[_HEADER.size:]


def _mp3(samples: bytes) -> bytes:
    import lameenc

    encoder = lameenc.Encoder()
    encoder.set_in_sample_rate(RATE)
    encoder.set_channels(1)
    encoder.set_bit_rate(BIT_RATE)
    encoder.set_quality(2)
    encoder.silence()  # (no messages on the console)
    return bytes(encoder.encode(samples) + encoder.flush())


def store_upload(upload, *, user=None):
    from .models import Recording

    samples = _samples(upload)
    _clear_unused()
    name = secrets.token_hex(16)
    partial = folder() / f"{name}.partial"
    partial.write_bytes(_mp3(samples))
    partial.replace(path_for(name))
    return Recording.objects.create(name=name, duration=len(samples) * 1000 // (RATE * 2), uploaded_by=user)


def used_by(entry) -> set[int]:
    """The recordings an entry has: its own and those of its sentences."""
    from .models import Citation, Example

    ids = {entry.recording_id}
    for model in (Example, Citation):
        ids.update(model.objects.filter(gloss__part_of_speech__entry=entry).values_list("recording_id", flat=True))
    return ids - {None}


def delete_unused(ids=None) -> None:
    """Delete those of these recordings (None: of all) that nothing uses any more. Their files go
    once the transaction this is part of has succeeded."""
    from .models import Recording

    unused = Recording.objects.filter(entries=None, examples=None, citations=None)
    if ids is not None:
        unused = unused.filter(pk__in=ids)
    else:
        unused = unused.filter(uploaded_at__lt=timezone.now() - UNUSED_FOR)
    for recording in unused:
        path = path_for(recording.name)
        recording.delete()
        transaction.on_commit(lambda path=path: path.unlink(missing_ok=True))


def _clear_unused() -> None:
    """Takes that were recorded again, or left in an editor closed without saving."""
    with transaction.atomic():
        delete_unused()


def serialize(recording) -> dict | None:
    if recording is None:
        return None
    return {"id": recording.id, "url": url_for(recording.name), "duration": recording.duration}
