"""Speech-to-text service using openai-whisper with faster-whisper fallback."""
import os
import json
import asyncio
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class SpeechToTextService:
    """Transcribes audio to text with timestamps using Whisper."""

    def __init__(self, model_name: str = "base"):
        self._model = None
        self._model_name = model_name
        self._backend = None  # "openai-whisper" or "faster-whisper"

    def _load_model(self):
        if self._model is not None:
            return self._model

        # Try openai-whisper first
        try:
            import whisper
            logger.info(f"Loading openai-whisper model '{self._model_name}'...")
            self._model = whisper.load_model(self._model_name)
            self._backend = "openai-whisper"
            logger.info("openai-whisper model loaded successfully")
            return self._model
        except ImportError:
            logger.info("openai-whisper not installed, trying faster-whisper...")
        except Exception as e:
            logger.warning(f"openai-whisper load failed: {e}, trying faster-whisper...")

        # Fallback to faster-whisper
        try:
            from faster_whisper import WhisperModel
            logger.info(f"Loading faster-whisper model '{self._model_name}'...")
            self._model = WhisperModel(
                self._model_name, device="cpu", compute_type="int8"
            )
            self._backend = "faster-whisper"
            logger.info("faster-whisper model loaded successfully")
            return self._model
        except ImportError:
            logger.error("Neither openai-whisper nor faster-whisper is installed")
        except Exception as e:
            logger.error(f"faster-whisper load failed: {e}")

        return None

    async def transcribe(self, audio_path: str) -> dict:
        """Transcribe audio file. Returns dict with segments and full text."""
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        file_size = os.path.getsize(audio_path)
        if file_size < 100:
            raise ValueError(f"Audio file too small ({file_size} bytes)")

        model = await asyncio.to_thread(self._load_model)
        if model is None:
            raise RuntimeError(
                "Whisper model not available. Install with: pip install openai-whisper"
            )

        logger.info(f"Transcribing {file_size/1024/1024:.1f}MB audio...")
        result = await asyncio.to_thread(self._transcribe_with_backend, audio_path)
        logger.info(f"Transcription complete: {len(result['full_text'])} chars, "
                     f"{len(result['segments'])} segments")
        return result

    def _transcribe_with_backend(self, audio_path: str) -> dict:
        if self._backend == "faster-whisper":
            return self._transcribe_faster(audio_path)
        else:
            return self._transcribe_openai(audio_path)

    def _transcribe_openai(self, audio_path: str) -> dict:
        result = self._model.transcribe(
            audio_path,
            language="zh",
            task="transcribe",
            verbose=False,
            fp16=False,  # Better compatibility on CPU
        )
        segments = []
        for seg in result.get("segments", []):
            segments.append({
                "start": seg.get("start", 0),
                "end": seg.get("end", 0),
                "text": seg.get("text", "").strip(),
            })
        full_text = " ".join(s["text"] for s in segments)
        return {
            "full_text": full_text,
            "segments": segments,
            "language": result.get("language", "zh"),
        }

    def _transcribe_faster(self, audio_path: str) -> dict:
        segments_list = []
        gen, info = self._model.transcribe(audio_path, language="zh")
        for segment in gen:
            segments_list.append({
                "start": segment.start,
                "end": segment.end,
                "text": segment.text.strip(),
            })
        full_text = " ".join(s["text"] for s in segments_list)
        return {
            "full_text": full_text,
            "segments": segments_list,
            "language": info.language if hasattr(info, 'language') else "zh",
        }
