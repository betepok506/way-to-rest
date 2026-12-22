"""Запуск напоминаний о событиях: один раз для cron или циклом."""

import argparse
import asyncio

from app.application.use_cases.notifications import SendEventRemindersUseCase
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.logging import configure_logging, get_logger
from app.infrastructure.persistence.database import build_engine, build_sessionmaker
from app.infrastructure.persistence.repositories.notification_repository import (
    SqlNotificationRepository,
)
from app.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.tracing import configure_tracing, get_tracer, shutdown_tracing

logger = get_logger(__name__)


def _configure(settings: Settings) -> None:
    configure_logging(
        environment=settings.environment,
        level=settings.log_level,
        log_format=settings.log_format,
    )
    configure_tracing(
        service_name=settings.app_name,
        environment=settings.environment,
        otlp_endpoint=settings.tracing_otlp_endpoint,
    )


async def _run_batch(settings: Settings) -> int:
    engine = build_engine(settings.database_url_plain, pool_size=settings.db_pool_size)
    try:
        sessionmaker = build_sessionmaker(engine)
        async with sessionmaker() as session:
            use_case = SendEventRemindersUseCase(
                notifications=SqlNotificationRepository(session),
                uow=SqlAlchemyUnitOfWork(session),
                logger=logger,
                tracer=get_tracer(),
            )
            return await use_case.execute()
    finally:
        await engine.dispose()


async def run_once() -> int:
    settings = get_settings()
    _configure(settings)
    try:
        count = await _run_batch(settings)
        logger.info("notifications.reminders.cli_completed", inserted=count)
        return count
    finally:
        shutdown_tracing()


async def run_forever(interval_minutes: int) -> None:
    settings = get_settings()
    _configure(settings)
    try:
        while True:
            count = await _run_batch(settings)
            logger.info(
                "notifications.reminders.cli_completed",
                inserted=count,
                interval_minutes=interval_minutes,
            )
            await asyncio.sleep(interval_minutes * 60)
    finally:
        shutdown_tracing()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Создаёт напоминания о событиях, начинающихся в ближайшие 24 часа.",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Запускать бесконечно с интервалом из настроек.",
    )
    args = parser.parse_args()
    if args.loop:
        interval = get_settings().notification_reminder_interval_minutes
        asyncio.run(run_forever(interval))
    else:
        asyncio.run(run_once())


if __name__ == "__main__":
    main()
