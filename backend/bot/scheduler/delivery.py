import asyncio
import logging
from dataclasses import dataclass
from time import monotonic

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup

from backend.core.models import NotificationStatus

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Result:
    status: NotificationStatus
    error: str | None = None

    @property
    def retry(self) -> bool:
        return self.error == "TelegramRetryAfter"


class TelegramSender:
    """Share Telegram's cooldown between scheduler jobs in the single polling process."""

    def __init__(self) -> None:
        self.resume_at = 0.0

    @property
    def paused(self) -> bool:
        return monotonic() < self.resume_at

    async def send(
        self, bot: Bot, tg_id: int, text: str, keyboard: InlineKeyboardMarkup | None = None
    ) -> Result:
        if self.paused:
            return Result(NotificationStatus.FAILED, "TelegramRetryAfter")
        try:
            async with asyncio.timeout(10):
                await bot.send_message(tg_id, text, reply_markup=keyboard, parse_mode=None)
        except TelegramRetryAfter as exc:
            self.resume_at = max(self.resume_at, monotonic() + exc.retry_after + 1)
            logger.warning("Telegram cooldown seconds=%s", exc.retry_after)
            return Result(NotificationStatus.FAILED, "TelegramRetryAfter")
        except TelegramForbiddenError:
            return Result(NotificationStatus.BLOCKED, "TelegramForbiddenError")
        except TelegramBadRequest as exc:
            logger.warning("Telegram rejected message (%s)", type(exc).__name__)
            return Result(NotificationStatus.FAILED, type(exc).__name__)
        except Exception as exc:
            # Unknown delivery outcome. Avoid an immediate duplicate and pause the batch.
            self.resume_at = max(self.resume_at, monotonic() + 30)
            logger.error("Unconfirmed delivery (%s)", type(exc).__name__)
            return Result(NotificationStatus.FAILED, type(exc).__name__)
        return Result(NotificationStatus.SENT)


sender = TelegramSender()
