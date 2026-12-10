"""Offline microphone transcription through a bundled whisper.cpp runner."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


RUNNER = Path("/usr/lib/optycore/voice/whisper-cli")
MODEL = Path("/usr/share/optycore/models/ggml-tiny.bin")


def available(runner: Path = RUNNER, model: Path = MODEL) -> bool:
    return runner.is_file() and model.is_file() and runner.stat().st_mode & 0o111 != 0


def transcribe(raw: bytes, content_type: str, *, runner: Path = RUNNER,
               model: Path = MODEL, converter: str = "ffmpeg") -> str:
    kind = content_type.split(";", 1)[0].lower().strip()
    if kind not in ("audio/webm", "audio/ogg") or not 128 <= len(raw) <= 8 * 1024 * 1024:
        raise ValueError("Voice input must be an 8 MiB or smaller WebM/Ogg recording.")
    if not available(runner, model):
        raise ValueError("The offline speech engine is not installed.")
    with tempfile.TemporaryDirectory(prefix="optycore-voice-") as temp:
        root = Path(temp)
        source = root / ("recording.webm" if kind == "audio/webm" else "recording.ogg")
        wav = root / "recording.wav"
        result = root / "transcript"
        source.write_bytes(raw)
        try:
            decoded = subprocess.run([converter, "-nostdin", "-hide_banner", "-loglevel", "error",
                                      "-y", "-i", str(source), "-t", "25", "-ar", "16000", "-ac", "1",
                                      "-acodec", "pcm_s16le", str(wav)],
                                     capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("The recording could not be decoded.") from exc
        if decoded.returncode or not wav.is_file() or wav.stat().st_size < 1000:
            raise ValueError("The recording could not be decoded.")
        environment = os.environ.copy()
        environment["LD_LIBRARY_PATH"] = str(runner.parent)
        try:
            run = subprocess.run([str(runner), "-m", str(model), "-f", str(wav), "-nt", "-np",
                                  "-ng", "-otxt", "-of", str(result)],
                                 env=environment, capture_output=True, timeout=120, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("Offline speech recognition failed.") from exc
        transcript = result.with_suffix(".txt")
        if run.returncode or not transcript.is_file():
            raise ValueError("Offline speech recognition failed.")
        text = transcript.read_text(encoding="utf-8").strip()
        if not text or len(text) > 4_000:
            raise ValueError("No clear speech was recognised.")
        return text
