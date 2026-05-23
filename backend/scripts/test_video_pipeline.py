"""Test the video processing pipeline on a 2-min clip."""
import os
import sys
import asyncio
import json
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.video_service import VideoProcessor
from app.services.speech_service import SpeechToTextService

VIDEO_PATH = r"D:\finalexam\video\test_clip_20min.mp4"
OUTPUT_DIR = r"D:\finalexam\output\test_pipeline"


async def main():
    print("=" * 60)
    print("Video Pipeline Test")
    print("=" * 60)

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    processor = VideoProcessor()

    # Step 1: Get duration
    print("\n[1/4] Getting video duration...")
    duration = processor.get_duration(VIDEO_PATH)
    print(f"  Duration: {duration:.1f}s ({duration/60:.1f}min)")

    # Step 2: Extract audio
    print("\n[2/4] Extracting audio...")
    t0 = time.time()
    audio_path = await processor.extract_audio(VIDEO_PATH, OUTPUT_DIR)
    audio_size = os.path.getsize(audio_path)
    print(f"  Audio: {audio_path}")
    print(f"  Size: {audio_size/1024/1024:.1f}MB")
    print(f"  Time: {time.time()-t0:.1f}s")

    # Step 3: Transcribe
    print("\n[3/4] Transcribing audio...")
    t0 = time.time()
    stt = SpeechToTextService(model_name="base")
    transcript = await stt.transcribe(audio_path)
    print(f"  Backend: {stt._backend}")
    print(f"  Text length: {len(transcript['full_text'])} chars")
    print(f"  Segments: {len(transcript['segments'])}")
    print(f"  Time: {time.time()-t0:.1f}s")

    # Show first few segments
    print("\n  First 5 segments:")
    for seg in transcript["segments"][:5]:
        start_str = f"{int(seg['start']//60):02d}:{int(seg['start']%60):02d}"
        print(f"    [{start_str}] {seg['text'][:100]}")

    # Step 4: Screenshot test
    print("\n[4/4] Extracting test screenshots...")
    screenshot_dir = os.path.join(OUTPUT_DIR, "screenshots")
    # Take screenshots at 30s and 60s
    screenshots = await processor.extract_screenshots(
        VIDEO_PATH, [30.0, 60.0], screenshot_dir
    )
    print(f"  Screenshots extracted: {len(screenshots)}")
    for s in screenshots:
        print(f"    {s['image_path']}")

    # Summary
    print("\n" + "=" * 60)
    print("Pipeline Test COMPLETE")
    print(f"  Duration: {duration:.1f}s")
    print(f"  Transcribed: {len(transcript['full_text'])} chars")
    print(f"  Segments: {len(transcript['segments'])}")
    print(f"  Screenshots: {len(screenshots)}")
    print("=" * 60)

    return transcript


if __name__ == "__main__":
    asyncio.run(main())
