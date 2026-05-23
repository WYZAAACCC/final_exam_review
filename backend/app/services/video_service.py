"""Video processing service: extract audio, transcribe, analyze with LLM."""
import os
import re
import json
import subprocess
import asyncio
import tempfile
from pathlib import Path
from datetime import datetime


class VideoProcessor:
    """Handles video file processing pipeline."""

    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        self.ffmpeg = ffmpeg_path

    def get_duration(self, video_path: str) -> float:
        """Get video duration in seconds using ffprobe."""
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-show_entries",
                    "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
                    video_path,
                ],
                capture_output=True, text=True, timeout=30,
            )
            return float(result.stdout.strip())
        except Exception:
            return 0.0

    async def extract_audio(self, video_path: str, output_dir: str) -> str:
        """Extract audio from video as WAV for whisper processing."""
        os.makedirs(output_dir, exist_ok=True)
        video_name = Path(video_path).stem
        audio_path = os.path.join(output_dir, f"{video_name}_audio.wav")

        cmd = [
            self.ffmpeg, "-i", video_path,
            "-vn", "-acodec", "pcm_s16le",
            "-ar", "16000", "-ac", "1",
            "-y", audio_path,
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg audio extraction failed: {stderr.decode()}")

        return audio_path

    async def extract_screenshots(
        self, video_path: str, timestamps: list[float], output_dir: str
    ) -> list[dict]:
        """Extract screenshots at given timestamps."""
        os.makedirs(output_dir, exist_ok=True)
        screenshots = []

        for i, ts in enumerate(timestamps):
            start = max(0, ts - 3)
            img_name = f"screenshot_{int(ts)}s_{i}.jpg"
            img_path = os.path.join(output_dir, img_name)

            cmd = [
                self.ffmpeg, "-ss", str(start), "-i", video_path,
                "-vframes", "1", "-q:v", "2", "-y", img_path,
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await proc.communicate()

            if os.path.exists(img_path):
                screenshots.append({
                    "timestamp_seconds": ts,
                    "image_path": img_path,
                    "description": "",
                })

        return screenshots

    async def extract_multi_screenshots(
        self, video_path: str, timestamps: list[float], output_dir: str, count: int = 3
    ) -> list[dict]:
        """Extract multiple frames around each timestamp."""
        os.makedirs(output_dir, exist_ok=True)
        all_screenshots = []

        for i, ts in enumerate(timestamps):
            for j in range(count):
                offset = (j - count // 2) * 2
                t = max(0, ts + offset)
                img_name = f"screenshot_{int(ts)}s_f{j}_{i}.jpg"
                img_path = os.path.join(output_dir, img_name)

                cmd = [
                    self.ffmpeg, "-ss", str(t), "-i", video_path,
                    "-vframes", "1", "-q:v", "2", "-y", img_path,
                ]
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                await proc.communicate()

                if os.path.exists(img_path):
                    all_screenshots.append({
                        "timestamp_seconds": ts,
                        "frame_offset": offset,
                        "image_path": img_path,
                    })

        return all_screenshots
