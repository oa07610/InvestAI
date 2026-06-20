import asyncio
import json
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional

from app.services.recommendation_engine_v2 import generate_recommendation

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


class RecommendationRequest(BaseModel):
    user_id: int
    source: str | None = None
    halal_preference: bool | None = None
    # New: user preferences & prompt
    user_prompt: str = ""
    goal: str | None = None              # growth | income | preservation
    horizon_years: int | None = None     # 1-40
    monthly_contribution: float | None = None


@router.post("/generate")
async def generate_recommendations(request: RecommendationRequest):
    """
    Main endpoint — triggers the 4-agent recommendation pipeline.

    Pipeline: Client Profiler → Market Researcher → Halal Screener → Portfolio Builder.
    Takes 15-45 seconds depending on LLM response time.
    """
    try:
        result = await asyncio.wait_for(
            generate_recommendation(
                request.user_id,
                source=request.source,
                halal_preference_override=request.halal_preference,
                user_prompt=request.user_prompt,
                goal=request.goal,
                horizon_years=request.horizon_years,
                monthly_contribution=request.monthly_contribution,
            ),
            timeout=300,
        )
        return result
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Pipeline timed out after 5 minutes. This usually means an LLM provider is slow or unreachable. Please retry.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Pipeline failed for user %s", request.user_id)
        raise HTTPException(status_code=500, detail=f"Recommendation failed: {str(e)}")


@router.post("/stream")
async def stream_recommendations(request: RecommendationRequest):
    """Stream real-time recommendation progress via Server-Sent Events."""
    queue: asyncio.Queue[dict] = asyncio.Queue()
    done = asyncio.Event()
    state: dict = {"result": None, "error": None, "status_code": 500}

    def on_progress(event: dict):
        queue.put_nowait(event)

    async def run_pipeline():
        try:
            state["result"] = await asyncio.wait_for(
                generate_recommendation(
                    request.user_id,
                    source=request.source,
                    halal_preference_override=request.halal_preference,
                    user_prompt=request.user_prompt,
                    goal=request.goal,
                    horizon_years=request.horizon_years,
                    monthly_contribution=request.monthly_contribution,
                    progress_callback=on_progress,
                ),
                timeout=300,
            )
        except asyncio.TimeoutError:
            state["error"] = "Pipeline timed out after 5 minutes. This usually means an LLM provider is slow or unreachable. Please retry."
            state["status_code"] = 504
        except ValueError as exc:
            state["error"] = str(exc)
            state["status_code"] = 400
        except Exception as exc:
            logger.exception("Pipeline failed for user %s", request.user_id)
            state["error"] = f"Recommendation failed: {str(exc)}"
            state["status_code"] = 500
        finally:
            done.set()

    asyncio.create_task(run_pipeline())

    async def event_generator():
        while True:
            if done.is_set() and queue.empty():
                break
            try:
                event = await asyncio.wait_for(queue.get(), timeout=1.0)
                yield f"data: {json.dumps(event)}\n\n"
            except asyncio.TimeoutError:
                heartbeat = {
                    "type": "heartbeat",
                    "stage": "system",
                    "message": "Recommendation pipeline running...",
                    "timestamp": datetime.utcnow().isoformat(),
                }
                yield f"data: {json.dumps(heartbeat)}\n\n"

        if state["error"] is not None:
            error_event = {
                "type": "error",
                "stage": "system",
                "message": state["error"],
                "status_code": state["status_code"],
                "timestamp": datetime.utcnow().isoformat(),
            }
            yield f"data: {json.dumps(error_event)}\n\n"
        else:
            result_event = {
                "type": "result",
                "stage": "system",
                "message": "Recommendation complete.",
                "data": state["result"],
                "timestamp": datetime.utcnow().isoformat(),
            }
            yield f"data: {json.dumps(result_event)}\n\n"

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
