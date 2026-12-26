import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import admin_user, current_user
from app.core.rate_limit import allow_chat
from app.core.security import access_token, decode_token, hash_password, verify_password
from app.database import get_db
from app.models import ChatMessage, InningsSummary, Match, Prediction, User, timestamp
from app.schemas import AskInput, ChatInput, Delivery, Login, Predict, Signup
from app.services.ai_service import moderate
from app.services.cache import (
    get_leaderboard_cache, get_match_cache, set_leaderboard_cache, set_match_cache,
)
from app.services.match_qa import answer_match
from app.services.events import bus
from app.services.cycle_history import cycle_history
from app.services.lifecycle import prediction_status
from app.services.matches import (
    begin_next_cycle, current_card, get_match, ingest, match_frame, match_locks, replay,
)
from app.services.overs import over_history
from app.services.predictions import leaderboard
from app.services.ws_manager import stream_match

router = APIRouter(prefix="/api")
socket_router = APIRouter()


def user_view(user):
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role}


def auth_view(user):
    return {"token": access_token(user), "user": user_view(user)}


def chat_view(message):
    return {"type": "chat", "id": message.id, "match_id": message.match_id,
            "user_id": message.user_id, "user_name": message.user_name,
            "text": message.text, "created_at": timestamp(message.created_at)}


def prediction_view(p, match=None):
    return {"id": p.id, "match_id": p.match_id, "cycle": p.cycle, "innings": p.innings,
            "over": p.over_num, "bucket": p.bucket, "points_awarded": p.points_awarded,
            "status": prediction_status(p, match) if match else "pending"}


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/ready")
async def ready(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        if bus.redis:
            await bus.redis.ping()
    except Exception as exc:
        raise HTTPException(503, "Required database or Redis service is unavailable") from exc
    return {"status": "ready"}


@router.post("/auth/signup", status_code=201)
async def signup(body: Signup, db: AsyncSession = Depends(get_db)):
    email = str(body.email).lower()
    if await db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already exists")
    user = User(email=email, name=body.name, role="fan",
                password_hash=await asyncio.to_thread(hash_password, body.password))
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Email already exists")
    return auth_view(user)


@router.post("/auth/login")
async def login(body: Login, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == str(body.email).lower()))
    if not user or not await asyncio.to_thread(verify_password, body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    return auth_view(user)


@router.get("/auth/me")
async def me(user=Depends(current_user)):
    return user_view(user)


@router.get("/matches")
async def matches(db: AsyncSession = Depends(get_db)):
    rows = (await db.scalars(select(Match).order_by(Match.id))).all()
    frames = []
    for m in rows:
        cached = await get_match_cache(m.id)
        if cached is not None:
            frames.append(cached)
        else:
            frame = match_frame(m, await current_card(db, m))
            await set_match_cache(m.id, frame)
            frames.append(frame)
    return {"matches": frames}


@router.get("/matches/{match_id}")
async def match_detail(match_id: str, db: AsyncSession = Depends(get_db)):
    cached = await get_match_cache(match_id)
    if cached is not None:
        return cached
    match = await get_match(db, match_id)
    frame = match_frame(match, await current_card(db, match))
    await set_match_cache(match_id, frame)
    return frame


@router.get("/matches/{match_id}/balls")
async def balls(match_id: str, since: int = Query(0, ge=0), db: AsyncSession = Depends(get_db)):
    await get_match(db, match_id)
    return {"balls": await replay(db, match_id, since)}


@router.get("/matches/{match_id}/cycles")
async def cycles(match_id: str, limit: int = Query(10, ge=1, le=100),
                 db: AsyncSession = Depends(get_db)):
    match = await get_match(db, match_id)
    return {"match_id": match_id, "cycles": await cycle_history(db, match, limit)}


@router.get("/matches/{match_id}/overs")
async def overs(match_id: str, cycle: int | None = Query(None, ge=1),
                innings: int | None = Query(None, ge=1, le=2),
                db: AsyncSession = Depends(get_db)):
    match = await get_match(db, match_id)
    cycle = cycle or match.cycle
    innings = innings or match.current_innings
    if cycle > match.cycle:
        raise HTTPException(404, "Cycle not found")
    return {"match_id": match_id, "cycle": cycle, "innings": innings,
            "overs": await over_history(db, match, cycle, innings)}


@router.post("/matches/{match_id}/simulate", status_code=201)
async def simulate(match_id: str, body: Delivery | None = None,
                   user=Depends(admin_user), db: AsyncSession = Depends(get_db)):
    return await ingest(db, match_id, body)


@router.post("/matches/{match_id}/cycles/next")
async def next_cycle(match_id: str, user=Depends(admin_user), db: AsyncSession = Depends(get_db)):
    return await begin_next_cycle(db, match_id)


@router.post("/matches/{match_id}/predictions", status_code=201)
async def predict(match_id: str, body: Predict, user=Depends(current_user),
                  db: AsyncSession = Depends(get_db)):
    from app.models import Ball

    async with match_locks[match_id]:
        match = await get_match(db, match_id, lock=True)
        started = await db.scalar(select(Ball.id).where(
            Ball.match_id == match_id, Ball.cycle == match.cycle,
            Ball.innings == body.innings, Ball.over_num == body.over,
        ).limit(1))
        if (match.status != "live" or body.innings != match.current_innings
                or body.over < match.current_over or body.over >= match.format_overs or started):
            raise HTTPException(409, "Over already started; predictions locked")
        prediction = Prediction(user_id=user.id, match_id=match_id, cycle=match.cycle,
                                innings=body.innings, over_num=body.over, bucket=body.bucket)
        db.add(prediction)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(409, "Prediction already submitted for this over")
        return prediction_view(prediction)


@router.get("/matches/{match_id}/predictions/me")
async def my_predictions(match_id: str, cycle: int | None = Query(None, ge=1),
                         user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    match = await get_match(db, match_id)
    if cycle is not None and cycle > match.cycle:
        raise HTTPException(404, "Cycle not found")
    rows = (await db.scalars(select(Prediction).where(
        Prediction.match_id == match_id, Prediction.cycle == (cycle or match.cycle), Prediction.user_id == user.id,
    ).order_by(Prediction.id.desc()))).all()
    return {"predictions": [prediction_view(p, match) for p in rows]}


@router.get("/matches/{match_id}/leaderboard")
async def board(match_id: str, limit: int = Query(20, ge=1, le=100),
                db: AsyncSession = Depends(get_db)):
    match = await get_match(db, match_id)
    cached = await get_leaderboard_cache(match_id, match.cycle, limit)
    if cached is not None:
        return {"match_id": match_id, "leaderboard": cached}
    entries = await leaderboard(db, match_id, match.cycle, limit)
    await set_leaderboard_cache(match_id, match.cycle, limit, entries)
    return {"match_id": match_id, "leaderboard": entries}


@router.post("/matches/{match_id}/chat", status_code=201)
async def send_chat(match_id: str, body: ChatInput, user=Depends(current_user),
                    db: AsyncSession = Depends(get_db)):
    await get_match(db, match_id)
    try:
        allowed = await allow_chat(user.id, bus.redis)
    except Exception as exc:
        raise HTTPException(503, "Chat rate limiter unavailable") from exc
    if not allowed:
        raise HTTPException(429, "Please wait before sending more messages")
    await moderate(body.text)
    message = ChatMessage(match_id=match_id, user_id=user.id, user_name=user.name, text=body.text)
    db.add(message)
    await db.commit()
    event = chat_view(message)
    await bus.publish(match_id, event)
    return event


@router.get("/matches/{match_id}/chat")
async def chat_history(match_id: str, limit: int = Query(50, ge=1, le=100),
                       db: AsyncSession = Depends(get_db)):
    await get_match(db, match_id)
    rows = (await db.scalars(select(ChatMessage).where(ChatMessage.match_id == match_id)
                             .order_by(ChatMessage.id.desc()).limit(limit))).all()
    return {"messages": [chat_view(m) for m in reversed(rows)]}


@router.post("/matches/{match_id}/ask")
async def ask(match_id: str, body: AskInput, db: AsyncSession = Depends(get_db)):
    match = await get_match(db, match_id)
    return {"answer": await answer_match(db, match, body.question)}


@router.get("/matches/{match_id}/summaries")
async def summaries(match_id: str, db: AsyncSession = Depends(get_db)):
    match = await get_match(db, match_id)
    rows = (await db.scalars(select(InningsSummary).where(
        InningsSummary.match_id == match_id, InningsSummary.cycle == match.cycle,
    ).order_by(InningsSummary.innings))).all()
    return {"summaries": [{"type": "innings_summary", "match_id": match_id, "cycle": s.cycle,
                           "innings": s.innings, "highlights": s.highlights} for s in rows]}


@socket_router.websocket("/ws")
async def websocket(
    socket: WebSocket,
    matchId: str = "demo",
    since: int = Query(0, ge=0),
    token: str | None = None,
):
    if token is not None and not decode_token(token):
        await socket.close(code=1008)
        return
    async with get_session() as db:
        match = await db.get(Match, matchId)
        valid = match is not None and since <= match.last_seq
    if not valid:
        await socket.close(code=1008)
        return
    await stream_match(socket, matchId, since)


def get_session():
    from app.database import Session
    return Session()
