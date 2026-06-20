"""Chat endpoints for Gemini-powered AI conversations."""

import json
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.gemini_chat_engine import (
    process_chat,
    stream_chat,
    get_chat_history,
    clear_chat_history,
    check_gemini_status,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    user_id: int
    message: str
    data_source: str = "csv"


@router.get("/status")
async def chat_status():
    """Check if Gemini API is reachable."""
    return await check_gemini_status()


@router.post("/message")
async def send_message(req: ChatRequest):
    """Send a message and get a complete response."""
    reply = await process_chat(req.user_id, req.message, req.data_source)
    return {"reply": reply, "user_id": req.user_id}


@router.post("/stream")
async def stream_message(req: ChatRequest):
    """Send a message and get a streaming SSE response with thinking + text."""
    async def event_generator():
        async for event in stream_chat(req.user_id, req.message, req.data_source):
            # event is {"type": "thinking"|"text", "token": str}
            yield f"data: {json.dumps(event)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/history/{user_id}")
async def get_history(user_id: int):
    """Get conversation history for a user."""
    return {"user_id": user_id, "messages": get_chat_history(user_id)}


@router.delete("/history/{user_id}")
async def delete_history(user_id: int):
    """Clear conversation history for a user."""
    clear_chat_history(user_id)
    return {"success": True, "user_id": user_id}
