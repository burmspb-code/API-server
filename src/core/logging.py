"""Маскировка короткоживущих токенов в access-логах."""

from __future__ import annotations

import logging
import re

TOKEN_PATTERN = re.compile(r"([?&]token=)[^&\s]+", re.IGNORECASE)


def mask_token(text: str) -> str:
    """Заменить значение параметра token на звёздочки."""
    return TOKEN_PATTERN.sub(r"\1***", text)


class TokenMaskingFilter(logging.Filter):
    """Фильтр, который чистит token из сообщения и аргументов записи."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Заменить значение token в строковых полях записи."""
        if isinstance(record.msg, str):
            record.msg = mask_token(record.msg)
        if isinstance(record.args, dict):
            record.args = {
                key: mask_token(value) if isinstance(value, str) else value
                for key, value in record.args.items()
            }
        elif record.args:
            record.args = tuple(
                mask_token(arg) if isinstance(arg, str) else arg
                for arg in record.args
            )
        return True


def configure_logging() -> None:
    """Подключить фильтр маскировки к access-логу uvicorn один раз."""
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, TokenMaskingFilter) for item in logger.filters):
        logger.addFilter(TokenMaskingFilter())
