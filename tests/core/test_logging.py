"""Тесты маскировки токенов в access-логах."""

import logging

from src.core.logging import TokenMaskingFilter, configure_logging, mask_token


def test_mask_token_replaces_value() -> None:
    """Значение token заменяется, остальные параметры сохраняются."""
    assert (
        mask_token("GET /live/main.m3u8?token=secret123&n=1")
        == "GET /live/main.m3u8?token=***&n=1"
    )
    assert mask_token("/events?n=1&token=secret123") == "/events?n=1&token=***"
    assert mask_token("/events?token=secret123") == "/events?token=***"


def test_mask_token_keeps_ordinary_query() -> None:
    """Запрос без token не изменяется."""
    text = "/events?limit=50&before=1795857423"
    assert mask_token(text) == text


def test_filter_sanitizes_log_record() -> None:
    """Фильтр чистит аргументы записи access-лога."""
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "test.py",
        1,
        '%s - "%s %s HTTP/%s" %d',
        (
            "127.0.0.1",
            "GET",
            "/api/mib/camera/live/main.m3u8?token=secret123&n=1",
            "1.1",
            200,
        ),
        None,
    )

    assert TokenMaskingFilter().filter(record) is True
    assert record.args[2] == "/api/mib/camera/live/main.m3u8?token=***&n=1"


def test_configure_logging_is_idempotent() -> None:
    """Повторная настройка не добавляет фильтры."""
    configure_logging()
    configure_logging()

    logger = logging.getLogger("uvicorn.access")
    filters = [item for item in logger.filters if isinstance(item, TokenMaskingFilter)]
    assert len(filters) == 1
