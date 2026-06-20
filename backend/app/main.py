from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import (
    admin,
    chat,
    health,
    insights,
    recommendations,
    telegram,
    transactions,
    upload,
    users,
)
from app.config import settings
from app.services.telegram_bot import start_bot, stop_bot


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start Telegram bot on startup, stop on shutdown."""
    bot_started = False
    if settings.enable_telegram_bot and settings.telegram_bot_token:
        await start_bot()
        bot_started = True

    yield

    if bot_started:
        await stop_bot()

app = FastAPI(
    title="InvestAI",
    description="AI-Powered Shariah-Compliant Investment Assistant",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routes
app.include_router(health.router, prefix="/api")
app.include_router(upload.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(transactions.router, prefix="/api")
app.include_router(recommendations.router, prefix="/api")
app.include_router(telegram.router, prefix="/api")
app.include_router(insights.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
