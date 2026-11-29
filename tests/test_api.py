from pathlib import Path

from fastapi.testclient import TestClient
import app.main as main


def test_task_and_habit_workflows(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    main.init_db()

    with TestClient(main.app) as client:
        created = client.post("/api/tasks", json={"title": "Write tests"})
        assert created.status_code == 201
        task_id = created.json()["id"]

        assert client.get("/api/tasks").json()[0]["title"] == "Write tests"
        updated = client.patch(f"/api/tasks/{task_id}", json={"done": True})
        assert updated.status_code == 200
        assert updated.json()["done"] is True

        habit = client.post("/api/habits", json={"name": "Walk"})
        assert habit.status_code == 201
        habit_id = habit.json()["id"]
        assert client.post(f"/api/habits/{habit_id}/checkin").status_code == 200
        assert client.get("/api/habits").json()[0]["checked"] is True

        summary = client.get("/api/summary").json()
        assert summary["tasks_completed"] == 1
        assert summary["habits_completed_today"] == 1

        assert client.delete(f"/api/tasks/{task_id}").status_code == 204
        assert client.delete(f"/api/tasks/{task_id}").status_code == 404


def test_validation_and_missing_records(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    main.init_db()

    with TestClient(main.app) as client:
        assert client.post("/api/tasks", json={"title": "   "}).status_code == 422
        assert client.patch("/api/tasks/999", json={"done": True}).status_code == 404
        assert client.post("/api/habits/999/checkin").status_code == 404
        assert client.post("/api/habits", json={"name": "Read"}).status_code == 201
        assert client.post("/api/habits", json={"name": "Read"}).status_code == 409
