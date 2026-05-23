# Final Exam Review System (期末复习系统)

A comprehensive exam review system that transforms course materials (PPT, PDF, DOCX) into condensed study guides with AI-powered question extraction and an interactive quiz platform.

## Project Structure

```
├── start.py              # Unified launcher (backend + frontend)
├── start.bat             # Windows batch launcher
├── main.py               # CLI entry point → delegates to generator/
├── requirements.txt      # Python dependencies
├── .env.example          # Environment config template
│
├── generator/            # Standalone review material generator
│   ├── config.py         # Generator configuration
│   ├── main.py           # Core pipeline (parse → classify → extract → generate)
│   ├── llm/              # DeepSeek LLM client
│   ├── parsers/          # Document parsers (PPTX, PDF, DOCX, images)
│   ├── processors/       # Content processing (classify, organize, extract questions)
│   ├── output/           # Output generators (Markdown, DOCX, PDF)
│   └── quiz/             # Flask-based quiz web server
│
├── backend/              # FastAPI backend (REST API)
│   ├── app/
│   │   ├── routes/       # API endpoints (auth, quiz, materials, questions, etc.)
│   │   ├── services/     # Business logic (LLM agent, video, speech, etc.)
│   │   ├── parsing/      # Document parsing pipeline
│   │   ├── schemas/      # Pydantic data models
│   │   └── models.py     # SQLAlchemy ORM models
│   ├── config/           # Backend configuration
│   ├── scripts/          # Migration and seed scripts
│   └── tests/            # Backend tests
│
├── frontend/             # React + TypeScript + Vite SPA
│   ├── src/              # Frontend source code
│   ├── public/           # Static assets
│   └── package.json      # Node dependencies
│
├── scripts/              # Utility scripts
└── output/               # Generated output files (runtime)
```

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+
- [DeepSeek API key](https://platform.deepseek.com/) (for AI features)

### Setup

```bash
# 1. Clone and enter project
cd finalexam

# 2. Configure environment
cp .env.example .env
# Edit .env and set your DEEPSEEK_API_KEY

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. Install frontend dependencies
cd frontend && npm install && cd ..
```

### Running the Web App

```bash
# Option A: Unified launcher
python start.py

# Option B: Start services individually
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
cd frontend && npx vite --host 0.0.0.0 --port 3000
```

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000/docs
- **Default login**: admin / admin123

### Using the Generator CLI

```bash
# Generate review materials from course files
python main.py --input ./课程资料 --subject "工程材料"

# Run in local-only mode (no LLM)
python main.py --input ./课程资料 --no-llm

# Start quiz platform only
python main.py --quiz-only -i ./测试 -s "工程材料"

# Or run as a module
python -m generator --input ./课程资料 --subject "工程材料"
```

## Features

- **Document Parsing**: Extract text and images from PPTX, PDF, DOCX, and image files
- **AI Content Organization**: Use LLM to condense course materials into structured study guides
- **Question Extraction**: Automatically extract and classify questions (multiple choice, true/false, fill-in-blank, short answer)
- **Smart Question Selection**: Select the most representative exercises for each chapter
- **Multi-format Output**: Generate Markdown, DOCX, and PDF review guides
- **Interactive Quiz Platform**: Web-based quiz with random question selection
- **Spaced Repetition**: Intelligent review scheduling for wrong answers
- **Video Learning**: Support for video-based course materials
- **Agent-based Study**: AI tutoring agent for personalized learning

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | FastAPI, SQLAlchemy, SQLite |
| Frontend | React 18, TypeScript, Vite |
| AI/LLM | DeepSeek API (OpenAI-compatible) |
| Document Parsing | python-docx, python-pptx, PyMuPDF, pdfplumber |
| Quiz Server | Flask |
| Auth | JWT (python-jose + passlib) |

## License

This project is for educational use.
