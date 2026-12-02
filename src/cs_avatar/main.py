import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from cs_avatar.api.auth import router as auth_router
from cs_avatar.api.rooms import router as rooms_router
from cs_avatar.auth.steam_openid import configure_steam_openid_fetcher
from cs_avatar.config import Settings
from cs_avatar.persistence.models import Room, RoomMember, RoomStatus
from cs_avatar.room_avatar_presets import PresetCatalogError, load_preset_catalog
from cs_avatar.rooms.connections import RoomConnectionManager
from cs_avatar.safe_logging import configure_safe_logging

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_safe_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        active_settings = app.state.settings or Settings()
        app.state.settings = active_settings
        configure_steam_openid_fetcher()
        engine = create_async_engine(active_settings.database_url, pool_pre_ping=True)
        app.state.engine = engine
        app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
        app.state.room_connections = RoomConnectionManager()
        try:
            app.state.preset_catalog = load_preset_catalog()
        except PresetCatalogError as exc:
            app.state.preset_catalog = None
            logger.error("Room avatar preset catalog is unavailable: %s", exc)
        try:
            async with app.state.session_factory() as session:
                await session.execute(
                    update(Room)
                    .where(Room.status == RoomStatus.ACTIVE)
                    .values(status=RoomStatus.CLOSED, closed_at=datetime.now(UTC))
                )
                await session.execute(
                    delete(RoomMember).where(
                        RoomMember.room_id.in_(select(Room.id).where(
                            Room.status == RoomStatus.CLOSED
                        ))
                    )
                )
                await session.commit()
            yield
        finally:
            await app.state.room_connections.close_all()
            await engine.dispose()

    app = FastAPI(title="CS Avatar", lifespan=lifespan)
    app.state.settings = settings
    app.include_router(auth_router, prefix="/api/v1/auth")
    app.include_router(rooms_router, prefix="/api/v1")
    return app


app = create_app()
