import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def bearer(token):
    return {"Authorization": "Bearer " + token}


def test_match_contract(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/matches").json()["matches"][0]["id"] == "demo"
    signup = {"email": "fan@example.com", "password": "fan-password", "name": "Fan", "role": "admin"}
    response = client.post("/api/auth/signup", json=signup)
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "fan"
    fan = bearer(response.json()["token"])
    assert client.post("/api/auth/signup", json=signup).status_code == 409
    assert client.post("/api/auth/login", json={"email": signup["email"], "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": signup["email"], "password": signup["password"]}).status_code == 200
    assert client.post("/api/matches/demo/simulate", headers=fan).status_code == 403
    admin = client.post("/api/auth/login", json={
        "email": "admin@example.com", "password": "test-admin-password",
    }).json()["token"]
    admin = bearer(admin)
    assert client.get("/api/matches/demo/cycles").json()["cycles"][0]["status"] == "live"
    assert client.post("/api/matches/demo/cycles/next", headers=fan).status_code == 403
    assert client.post("/api/matches/demo/cycles/next", headers=admin).status_code == 409

    prediction = {"innings": 1, "over": 0, "bucket": "6-10"}
    assert client.post("/api/matches/demo/predictions", headers=fan, json=prediction).status_code == 201
    assert client.post("/api/matches/demo/predictions", headers=fan, json=prediction).status_code == 409
    assert client.post("/api/matches/demo/predictions", headers=fan,
                       json={**prediction, "bucket": "invalid"}).status_code == 422
    first = client.post("/api/matches/demo/simulate", headers=admin, json={"runs_batter": 1})
    assert first.status_code == 201
    assert first.json()["seq"] == 1
    assert first.json()["batter"] == "R. Sharma"
    assert first.json()["scorecard"]["next_batter"] == "S. Gill"
    assert client.post("/api/matches/demo/simulate", headers=admin,
                       json={"batter": "R. Sharma"}).status_code == 422
    assert client.post("/api/matches/demo/predictions", headers=fan,
                       json=prediction).status_code == 409
    with client.websocket_connect("/ws?matchId=demo&since=0") as socket:
        assert socket.receive_json()["seq"] == 1
    with client.websocket_connect(f"/ws?matchId=demo&since=0&token={fan['Authorization'].split()[1]}") as socket:
        assert socket.receive_json()["seq"] == 1
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws?matchId=demo&since=0&token=invalid-token") as socket:
            socket.receive_json()
    assert exc_info.value.code == 1008
    for _ in range(5):
        assert client.post("/api/matches/demo/simulate", headers=admin,
                           json={"runs_batter": 1}).status_code == 201
    assert [b["seq"] for b in client.get("/api/matches/demo/balls?since=3").json()["balls"]] == [4, 5, 6]
    assert client.get("/api/matches/demo/leaderboard").json()["leaderboard"][0]["points"] == 10
    assert client.post("/api/matches/demo/ask", json={"question": "Current score?"}).json()["answer"].startswith("The score is 6/0")
    assert client.post("/api/matches/demo/ask", json={"question": "What is the weather?"}).json()["answer"] == "I cannot answer that from the current match data."
    assert client.post("/api/matches/demo/chat", headers=fan, json={"text": "shit"}).status_code == 422
    for _ in range(4):
        assert client.post("/api/matches/demo/chat", headers=fan, json={"text": "Great shot!"}).status_code == 201
    assert client.post("/api/matches/demo/chat", headers=fan, json={"text": "One more"}).status_code == 429
    assert len(client.get("/api/matches/demo/chat").json()["messages"]) == 4

    for delivery in ({"runs_extras": 1, "extra_type": "wide"},
                     {"runs_batter": 4, "runs_extras": 1, "extra_type": "noball"},
                     {"is_wicket": True, "wicket_type": "caught"}):
        assert client.post("/api/matches/demo/simulate", headers=admin, json=delivery).status_code == 201
    overs = client.get("/api/matches/demo/overs?cycle=1&innings=1").json()
    assert [o["over"] for o in overs["overs"]] == [1, 0]
    current, completed = overs["overs"]
    assert (current["runs"], current["wickets"], current["extras"], current["legal_balls"]) == (6, 1, 2, 1)
    assert current["status"] == "in_progress"
    assert [b["is_legal"] for b in current["deliveries"]] == [False, False, True]
    assert completed["status"] == "complete"
    assert completed["runs"] == 6
    assert client.get("/api/matches/demo/overs?innings=2").json()["overs"] == []
    assert client.get("/api/matches/demo/overs?cycle=2").status_code == 404
    assert client.get("/api/matches/demo/overs?innings=3").status_code == 422
    assert client.get("/api/matches/demo/summaries").json() == {"summaries": []}
