"""Video analysis routes: upload, process, and analyze lecture videos."""
import os
import json
import asyncio
import threading
import mimetypes
from pathlib import Path
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.database import get_db
from app.models import VideoAnalysis, LectureKeyPoint, VideoScreenshot, Question
from app.services.video_service import VideoProcessor
from app.services.speech_service import SpeechToTextService
from app.services.video_question_linker import VideoQuestionLinker
from config.settings import settings

router = APIRouter(prefix="/api/v1/video", tags=["video"])


def _get_db_sync():
    """Synchronous DB session for background tasks."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    engine = create_engine(
        settings.database_url.replace("sqlite+aiosqlite:///", "sqlite:///"),
        connect_args={"check_same_thread": False},
    )
    return Session(engine)


async def _process_video_bg(video_id: int, video_path: str, output_dir: str):
    """Background task: process video end-to-end."""
    db = _get_db_sync()
    try:
        va = db.query(VideoAnalysis).filter(VideoAnalysis.id == video_id).first()
        if not va:
            return

        processor = VideoProcessor()

        # Step 1: Get duration
        va.status = "extracting"
        va.progress = 5
        db.commit()
        duration = processor.get_duration(video_path)
        va.duration_seconds = duration

        # Step 2: Extract audio
        va.progress = 10
        db.commit()
        audio_path = await processor.extract_audio(video_path, output_dir)
        va.audio_path = audio_path
        va.progress = 30
        db.commit()

        # Step 3: Transcribe
        va.status = "transcribing"
        va.progress = 35
        db.commit()
        stt = SpeechToTextService()
        try:
            transcript = await stt.transcribe(audio_path)
            va.transcript_raw = transcript["full_text"]
        except Exception as e:
            va.status = "failed"
            va.error_message = f"Transcription failed: {e}"
            db.commit()
            db.close()
            return

        va.progress = 60
        db.commit()

        # Step 4: LLM Analysis
        va.status = "analyzing"
        va.progress = 65
        db.commit()

        segments_json = json.dumps(transcript.get("segments", []), ensure_ascii=False)
        analysis = await _analyze_transcript(va.transcript_raw, segments_json, va.subject or "课程")

        va.transcript_corrected = analysis.get("corrected_text", va.transcript_raw)
        va.progress = 85
        db.commit()

        # Step 5: Extract screenshots for uncertain key points
        key_points_data = analysis.get("key_points", [])
        uncertain_ts = [
            kp["timestamp_seconds"]
            for kp in key_points_data
            if kp.get("confidence", 1.0) < 0.7
        ]

        screenshot_dir = os.path.join(output_dir, "screenshots")
        if uncertain_ts:
            screenshots = await processor.extract_multi_screenshots(
                video_path, uncertain_ts, screenshot_dir, count=3
            )
        else:
            screenshots = []

        # Save key points to DB
        for kp in key_points_data:
            ts = kp.get("timestamp_seconds", 0)
            related_screenshots = [
                s for s in screenshots
                if abs(s["timestamp_seconds"] - ts) < 10
            ]

            point = LectureKeyPoint(
                video_analysis_id=video_id,
                timestamp_seconds=ts,
                timestamp_str=_format_timestamp(ts),
                content=kp.get("content", ""),
                key_point_type=kp.get("type", "key_point"),
                confidence=kp.get("confidence", 0.5),
                related_chapter=kp.get("related_chapter", ""),
                related_knowledge_point=kp.get("related_knowledge_point", ""),
                screenshot_paths=json.dumps(
                    [s["image_path"] for s in related_screenshots], ensure_ascii=False
                ) if related_screenshots else "",
            )
            db.add(point)

        # Save screenshots
        for s in screenshots:
            ss = VideoScreenshot(
                video_analysis_id=video_id,
                timestamp_seconds=s["timestamp_seconds"],
                image_path=s["image_path"],
            )
            db.add(ss)

        va.status = "completed"
        va.progress = 100
        va.completed_at = datetime.utcnow()
        db.commit()

    except Exception as e:
        try:
            va = db.query(VideoAnalysis).filter(VideoAnalysis.id == video_id).first()
            if va:
                va.status = "failed"
                va.error_message = str(e)
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


def _format_timestamp(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


async def _analyze_transcript(transcript_raw: str, segments_json: str, subject: str) -> dict:
    """Use LLM to analyze transcript and extract key points."""
    from openai import AsyncOpenAI
    from config.deepseek_config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

    if not DEEPSEEK_API_KEY:
        return _local_key_point_extraction(transcript_raw, segments_json)

    client = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

    text_preview = transcript_raw[:8000]
    segments_preview = segments_json[:4000]

    prompt = f"""你是一位资深教学分析专家。请分析以下{subject}课堂录音转写文本，完成以下任务：

1. **文本校正**：修正语音识别错误，特别是专业术语、人名、数字等。输出完整校正文本。

2. **重点内容提取**：识别老师强调的重点内容。判断标准：
   - 老师反复解释或放慢语速讲解的部分
   - 出现"一定要记住""考试常考""这个是重点""核心""关键"等强调词
   - 对比多个概念的异同
   - 总结性陈述

3. **难点识别**：找出老师花费较多时间解释的内容（通常表现为连续多个段落讲解同一概念）

4. **易考点标记**：结合常见考试题型，标注老师提到的易考点

请输出JSON格式：
{{
  "corrected_text": "校正后的全文",
  "key_points": [
    {{
      "timestamp_seconds": 时间戳秒数(浮点数),
      "content": "重点/难点/考点的内容描述",
      "type": "key_point/difficult_point/exam_focus/emphasis",
      "confidence": 0.0到1.0之间的置信度,
      "related_chapter": "关联章节名(如能推断)",
      "related_knowledge_point": "关联知识点(如能推断)"
    }}
  ],
  "summary": "本次课堂的核心内容总结(200字以内)"
}}

课堂转写文本（带时间戳）：
{text_preview}

时间戳片段数据：
{segments_preview}"""

    try:
        response = await client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=[
                {"role": "system", "content": f"你是{subject}教学分析专家。请严格按照JSON格式输出。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=4000,
        )
        content = response.choices[0].message.content
        import re
        json_match = re.search(r"\{[\s\S]*\}", content)
        if json_match:
            return json.loads(json_match.group())
        return {"corrected_text": transcript_raw, "key_points": [], "summary": ""}
    except Exception:
        return {"corrected_text": transcript_raw, "key_points": [], "summary": ""}


def _local_key_point_extraction(transcript: str, segments_json: str) -> dict:
    """Simple regex-based key point extraction when LLM unavailable."""
    key_points = []
    emphasis_keywords = [
        "一定要记住", "考试常考", "这个是重点", "核心", "关键", "必须掌握",
        "大家注意", "特别重要", "经常考", "容易出错", "一定要弄懂",
        "记下来", "划重点", "重中之重", "难点", "考点",
    ]

    try:
        segments = json.loads(segments_json) if isinstance(segments_json, str) else segments_json
    except json.JSONDecodeError:
        segments = []

    for seg in segments:
        text = seg.get("text", "")
        ts = seg.get("start", 0)
        for kw in emphasis_keywords:
            if kw in text:
                key_points.append({
                    "timestamp_seconds": ts,
                    "content": text[:200],
                    "type": "emphasis",
                    "confidence": 0.6,
                    "related_chapter": "",
                    "related_knowledge_point": "",
                })
                break

    return {"corrected_text": transcript, "key_points": key_points, "summary": ""}


# ---- API Endpoints ----

@router.post("/upload")
async def upload_video(
    file: UploadFile = File(...),
    subject: str = Query(""),
    db: AsyncSession = Depends(get_db),
):
    """Upload a lecture video for analysis."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in (".mp4", ".avi", ".mov", ".mkv", ".flv", ".wmv"):
        raise HTTPException(status_code=400, detail=f"Unsupported video format: {ext}")

    video_dir = settings.video_dir
    os.makedirs(video_dir, exist_ok=True)

    dest = os.path.join(video_dir, file.filename)
    with open(dest, "wb") as f:
        content = await file.read()
        f.write(content)

    va = VideoAnalysis(
        filename=file.filename,
        original_path=dest,
        subject=subject,
        status="uploaded",
    )
    db.add(va)
    await db.commit()
    await db.refresh(va)

    return {
        "id": va.id,
        "filename": va.filename,
        "status": va.status,
        "message": "Video uploaded. Use POST /api/v1/video/{id}/process to start analysis.",
    }


@router.post("/{video_id}/process")
async def process_video(
    video_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Start processing an uploaded video."""
    result = await db.execute(
        select(VideoAnalysis).where(VideoAnalysis.id == video_id)
    )
    va = result.scalar_one_or_none()
    if not va:
        raise HTTPException(status_code=404, detail="Video not found")
    if va.status in ("extracting", "transcribing", "analyzing"):
        raise HTTPException(status_code=400, detail="Video is already being processed")

    output_dir = os.path.join(settings.output_dir, f"video_{video_id}")
    os.makedirs(output_dir, exist_ok=True)

    va.status = "extracting"
    va.progress = 0
    va.error_message = ""
    await db.commit()

    background_tasks.add_task(_process_video_bg, video_id, va.original_path, output_dir)

    return {"id": video_id, "status": "processing", "message": "Video processing started"}


@router.get("/{video_id}/status")
async def get_video_status(video_id: int, db: AsyncSession = Depends(get_db)):
    """Get video processing status and results."""
    result = await db.execute(
        select(VideoAnalysis).where(VideoAnalysis.id == video_id)
    )
    va = result.scalar_one_or_none()
    if not va:
        raise HTTPException(status_code=404, detail="Video not found")

    key_points_result = await db.execute(
        select(LectureKeyPoint)
        .where(LectureKeyPoint.video_analysis_id == video_id)
        .order_by(LectureKeyPoint.timestamp_seconds)
    )
    key_points = key_points_result.scalars().all()

    screenshots_result = await db.execute(
        select(VideoScreenshot)
        .where(VideoScreenshot.video_analysis_id == video_id)
        .order_by(VideoScreenshot.timestamp_seconds)
    )
    screenshots = screenshots_result.scalars().all()

    return {
        "id": va.id,
        "filename": va.filename,
        "subject": va.subject,
        "status": va.status,
        "progress": va.progress,
        "duration_seconds": va.duration_seconds,
        "error_message": va.error_message,
        "transcript_raw": va.transcript_raw[:2000] if va.transcript_raw else "",
        "transcript_corrected": va.transcript_corrected[:2000] if va.transcript_corrected else "",
        "key_points": [
            {
                "id": kp.id,
                "timestamp_seconds": kp.timestamp_seconds,
                "timestamp_str": kp.timestamp_str,
                "content": kp.content,
                "type": kp.key_point_type,
                "confidence": kp.confidence,
                "related_chapter": kp.related_chapter,
                "related_knowledge_point": kp.related_knowledge_point,
                "screenshot_paths": json.loads(kp.screenshot_paths) if kp.screenshot_paths else [],
            }
            for kp in key_points
        ],
        "screenshots": [
            {
                "id": ss.id,
                "timestamp_seconds": ss.timestamp_seconds,
                "image_path": ss.image_path,
            }
            for ss in screenshots
        ],
        "created_at": va.created_at.isoformat() if va.created_at else None,
        "completed_at": va.completed_at.isoformat() if va.completed_at else None,
    }


@router.get("")
async def list_videos(
    subject: str = Query(None),
    status: str = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List all video analyses."""
    query = select(VideoAnalysis)
    if subject:
        query = query.where(VideoAnalysis.subject == subject)
    if status:
        query = query.where(VideoAnalysis.status == status)
    query = query.order_by(VideoAnalysis.created_at.desc())

    result = await db.execute(query)
    videos = result.scalars().all()

    return [
        {
            "id": v.id,
            "filename": v.filename,
            "subject": v.subject,
            "status": v.status,
            "progress": v.progress,
            "duration_seconds": v.duration_seconds,
            "created_at": v.created_at.isoformat() if v.created_at else None,
            "completed_at": v.completed_at.isoformat() if v.completed_at else None,
        }
        for v in videos
    ]


@router.post("/{video_id}/link-questions")
async def link_video_questions(video_id: int, db: AsyncSession = Depends(get_db)):
    """Match key points in a video to questions in the database."""
    result = await db.execute(
        select(VideoAnalysis).where(VideoAnalysis.id == video_id)
    )
    va = result.scalar_one_or_none()
    if not va:
        raise HTTPException(status_code=404, detail="Video not found")
    if va.status != "completed":
        raise HTTPException(status_code=400, detail="Video processing not yet completed")

    db_sync = _get_db_sync()
    try:
        linker = VideoQuestionLinker(db_sync)
        link_results = linker.link_all_for_video(video_id)
        return {
            "video_id": video_id,
            "key_points_linked": len(link_results),
            "total_matches": sum(r.match_count for r in link_results),
            "details": [
                {
                    "key_point_id": r.key_point_id,
                    "question_ids": r.matched_question_ids,
                    "match_count": r.match_count,
                }
                for r in link_results
            ],
        }
    finally:
        db_sync.close()


@router.get("/{video_id}/timeline")
async def get_video_timeline(video_id: int, db: AsyncSession = Depends(get_db)):
    """Get video timeline with key points and linked questions."""
    result = await db.execute(
        select(VideoAnalysis).where(VideoAnalysis.id == video_id)
    )
    va = result.scalar_one_or_none()
    if not va:
        raise HTTPException(status_code=404, detail="Video not found")

    key_points_result = await db.execute(
        select(LectureKeyPoint)
        .where(LectureKeyPoint.video_analysis_id == video_id)
        .order_by(LectureKeyPoint.timestamp_seconds)
    )
    key_points = key_points_result.scalars().all()

    screenshots_result = await db.execute(
        select(VideoScreenshot)
        .where(VideoScreenshot.video_analysis_id == video_id)
        .order_by(VideoScreenshot.timestamp_seconds)
    )
    screenshots = screenshots_result.scalars().all()

    timeline_items = []
    for kp in key_points:
        question_ids = json.loads(kp.related_question_ids) if kp.related_question_ids else []
        linked_questions = []
        if question_ids and len(question_ids) > 0:
            q_result = await db.execute(
                select(Question).where(Question.id.in_(question_ids))
            )
            questions = q_result.scalars().all()
            linked_questions = [
                {
                    "id": q.id,
                    "question_type": q.question_type,
                    "question_text": q.question_text[:150],
                    "correct_answer": q.correct_answer,
                }
                for q in questions
            ]

        kp_screenshots = json.loads(kp.screenshot_paths) if kp.screenshot_paths else []

        timeline_items.append({
            "id": kp.id,
            "timestamp_seconds": kp.timestamp_seconds,
            "timestamp_str": kp.timestamp_str,
            "content": kp.content,
            "type": kp.key_point_type,
            "confidence": kp.confidence,
            "related_chapter": kp.related_chapter,
            "related_knowledge_point": kp.related_knowledge_point,
            "screenshot_paths": kp_screenshots,
            "linked_questions": linked_questions,
        })

    return {
        "video_id": video_id,
        "filename": va.filename,
        "duration_seconds": va.duration_seconds,
        "status": va.status,
        "timeline": timeline_items,
        "all_screenshots": [
            {
                "id": ss.id,
                "timestamp_seconds": ss.timestamp_seconds,
                "image_path": ss.image_path,
            }
            for ss in screenshots
        ],
    }


@router.get("/{video_id}/stream")
async def stream_video(video_id: int, db: AsyncSession = Depends(get_db)):
    """Stream the video file for playback using FileResponse for proper range support."""
    from fastapi.responses import FileResponse

    result = await db.execute(
        select(VideoAnalysis).where(VideoAnalysis.id == video_id)
    )
    va = result.scalar_one_or_none()
    if not va:
        raise HTTPException(status_code=404, detail="Video not found")
    if not os.path.exists(va.original_path):
        raise HTTPException(status_code=404, detail="Video file not found on disk")

    file_path = va.original_path
    content_type, _ = mimetypes.guess_type(file_path)
    if not content_type:
        content_type = "video/mp4"

    return FileResponse(
        file_path,
        media_type=content_type,
        headers={
            "Accept-Ranges": "bytes",
            "Cache-Control": "max-age=3600",
        },
    )


@router.get("/screenshots/{filename:path}")
async def serve_screenshot(filename: str):
    """Serve a screenshot image file from the output directory."""
    from fastapi.responses import FileResponse
    output_dir = Path(settings.output_dir)
    img_path = None

    # Search for the file in output subdirectories
    for candidate in output_dir.rglob(filename):
        if candidate.is_file():
            img_path = candidate
            break

    if img_path is None:
        raise HTTPException(status_code=404, detail="Screenshot not found")

    return FileResponse(str(img_path))


@router.delete("/{video_id}")
async def delete_video(video_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a video analysis and its results."""
    result = await db.execute(
        select(VideoAnalysis).where(VideoAnalysis.id == video_id)
    )
    va = result.scalar_one_or_none()
    if not va:
        raise HTTPException(status_code=404, detail="Video not found")

    await db.execute(
        LectureKeyPoint.__table__.delete().where(
            LectureKeyPoint.video_analysis_id == video_id
        )
    )
    await db.execute(
        VideoScreenshot.__table__.delete().where(
            VideoScreenshot.video_analysis_id == video_id
        )
    )
    await db.delete(va)
    await db.commit()

    return {"status": "deleted", "id": video_id}
