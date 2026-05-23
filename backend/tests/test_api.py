"""Comprehensive API tests for the exam review system."""
import pytest


class TestAuth:
    async def test_health(self, client):
        resp = await client.get("/api/v1/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    async def test_login(self, client):
        resp = await client.post("/api/v1/auth/login", json={
            "username": "admin",
            "password": "admin123",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data
        assert data["username"] == "admin"

    async def test_login_wrong_password(self, client):
        resp = await client.post("/api/v1/auth/login", json={
            "username": "admin",
            "password": "wrongpassword",
        })
        assert resp.status_code == 401

    async def test_register_duplicate(self, client):
        resp = await client.post("/api/v1/auth/register", json={
            "username": "admin",
            "password": "test1234",
        })
        assert resp.status_code == 409

    async def test_me(self, client, auth_headers):
        resp = await client.get("/api/v1/auth/me", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["username"] == "admin"

    async def test_me_no_auth(self, client):
        resp = await client.get("/api/v1/auth/me")
        assert resp.status_code == 401


class TestSubjects:
    async def test_list_subjects(self, client, auth_headers):
        resp = await client.get("/api/v1/subjects", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 2
        codes = [s["code"] for s in data]
        assert "shiwu" in codes
        assert "jingji" in codes

    async def test_subject_detail(self, client, auth_headers):
        resp = await client.get("/api/v1/subjects/shiwu", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "初级会计实务"
        assert len(data["chapters"]) > 0


class TestQuestions:
    async def test_list_questions(self, client, auth_headers):
        resp = await client.get("/api/v1/questions", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 800
        assert len(data["items"]) > 0

    async def test_filter_by_subject(self, client, auth_headers):
        resp = await client.get("/api/v1/questions?subject=shiwu", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] > 0
        for item in data["items"]:
            assert item["subject"] == "shiwu"

    async def test_filter_by_type(self, client, auth_headers):
        resp = await client.get("/api/v1/questions?type=single", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] > 0

    async def test_random_mode(self, client, auth_headers):
        resp1 = await client.get("/api/v1/questions?random=true&page_size=10", headers=auth_headers)
        resp2 = await client.get("/api/v1/questions?random=true&page_size=10", headers=auth_headers)
        # Check both work
        assert resp1.status_code == 200
        assert resp2.status_code == 200

    async def test_pagination(self, client, auth_headers):
        resp = await client.get("/api/v1/questions?page=1&page_size=5", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["items"]) <= 5
        assert data["page_size"] == 5

    async def test_get_single_question(self, client, auth_headers):
        resp = await client.get("/api/v1/questions/1", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == 1
        assert data["question_text"]

    async def test_question_not_found(self, client, auth_headers):
        resp = await client.get("/api/v1/questions/999999", headers=auth_headers)
        assert resp.status_code == 404

    async def test_submit_answer(self, client, auth_headers):
        # First get a question to know the correct answer
        q_resp = await client.get("/api/v1/questions/1", headers=auth_headers)
        q = q_resp.json()

        # Submit a correct answer
        resp = await client.post(
            f"/api/v1/questions/1/answer",
            json={"question_id": 1, "user_answer": q["correct_answer"], "current_index": 0},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        result = resp.json()
        assert "is_correct" in result
        assert result["question_id"] == 1


class TestQuiz:
    async def test_start_quiz(self, client, auth_headers):
        resp = await client.post("/api/v1/quiz/start", json={
            "mode": "normal",
            "subject": "shiwu",
        }, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_questions"] > 0
        assert len(data["questions"]) > 0
        return data["quiz_id"]

    async def test_quiz_lifecycle(self, client, auth_headers):
        # Start
        resp = await client.post("/api/v1/quiz/start", json={
            "mode": "sprint",
            "subject": "jingji",
        }, headers=auth_headers)
        assert resp.status_code == 200
        quiz_id = resp.json()["quiz_id"]
        questions = resp.json()["questions"]

        # Submit first answer
        q_resp = await client.get(f"/api/v1/questions/{questions[0]}", headers=auth_headers)
        correct = q_resp.json()["correct_answer"]

        resp = await client.post(
            f"/api/v1/quiz/{quiz_id}/submit",
            json={"question_id": questions[0], "user_answer": correct, "current_index": 0},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["is_correct"] is True

        # Complete
        resp = await client.post(f"/api/v1/quiz/{quiz_id}/complete", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["accuracy"] >= 0


class TestStats:
    async def test_overview(self, client, auth_headers):
        resp = await client.get("/api/v1/stats/overview", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "total_questions" in data

    async def test_by_subject(self, client, auth_headers):
        resp = await client.get("/api/v1/stats/by-subject", headers=auth_headers)
        assert resp.status_code == 200

    async def test_weak_points(self, client, auth_headers):
        resp = await client.get("/api/v1/stats/weak-points", headers=auth_headers)
        assert resp.status_code == 200

    async def test_history(self, client, auth_headers):
        resp = await client.get("/api/v1/stats/history", headers=auth_headers)
        assert resp.status_code == 200


class TestWrongBook:
    async def test_list_wrong_book(self, client, auth_headers):
        resp = await client.get("/api/v1/wrong-book", headers=auth_headers)
        assert resp.status_code == 200

    async def test_clear_wrong(self, client, auth_headers):
        # Submit a wrong answer first
        resp = await client.post("/api/v1/questions/1/answer", json={
            "question_id": 1, "user_answer": "WRONG_ANSWER", "current_index": 0,
        }, headers=auth_headers)

        # Check it appears in wrong book
        wb_resp = await client.get("/api/v1/wrong-book", headers=auth_headers)
        wrong_items = wb_resp.json().get("items", [])

        # Clear it
        resp = await client.post("/api/v1/wrong-book/1/clear", headers=auth_headers)
        assert resp.status_code == 200


class TestVideo:
    async def test_list_videos(self, client, auth_headers):
        resp = await client.get("/api/v1/video", headers=auth_headers)
        assert resp.status_code == 200

    async def test_video_not_found(self, client, auth_headers):
        resp = await client.get("/api/v1/video/99999/status", headers=auth_headers)
        assert resp.status_code == 404


class TestMaterials:
    async def test_list_materials(self, client, auth_headers):
        resp = await client.get("/api/v1/materials", headers=auth_headers)
        assert resp.status_code == 200

    async def test_material_not_found(self, client, auth_headers):
        resp = await client.get("/api/v1/materials/99999", headers=auth_headers)
        assert resp.status_code == 404


class TestEngineeringMaterials:
    """Tests for the new Engineering Materials subject."""

    async def test_subject_in_list(self, client, auth_headers):
        resp = await client.get("/api/v1/subjects", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 3
        codes = [s["code"] for s in data]
        assert "gongcheng" in codes

    async def test_subject_detail(self, client, auth_headers):
        resp = await client.get("/api/v1/subjects/gongcheng", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "工程材料学"
        assert data["question_count"] >= 70
        assert len(data["chapters"]) == 5

    async def test_filter_questions(self, client, auth_headers):
        resp = await client.get("/api/v1/questions?subject=gongcheng", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 70
        for item in data["items"]:
            assert item["subject"] == "gongcheng"

    async def test_question_types(self, client, auth_headers):
        resp = await client.get("/api/v1/questions?subject=gongcheng&type=名词解释", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 20

    async def test_start_quiz(self, client, auth_headers):
        resp = await client.post("/api/v1/quiz/start", json={
            "mode": "random",
            "subject": "gongcheng",
            "count": 5,
        }, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "random"
        assert data["total_questions"] == 5
        assert len(data["questions"]) == 5

    async def test_stats_by_subject(self, client, auth_headers):
        resp = await client.get("/api/v1/stats/by-subject", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        codes = [s["code"] for s in data]
        assert "gongcheng" in codes


class TestSources:
    async def test_list_sources(self, client, auth_headers):
        resp = await client.get("/api/v1/sources", headers=auth_headers)
        assert resp.status_code == 200

    async def test_chapters_from_data(self, client, auth_headers):
        resp = await client.get("/api/v1/chapters-from-data?subject=shiwu", headers=auth_headers)
        assert resp.status_code == 200
