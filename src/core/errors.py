"""Единые ответы об ошибках ядра."""

from fastapi import HTTPException, status


def unauthorized(detail: str = "Not authenticated") -> HTTPException:
    """Сформировать ответ 401 с вызовом Bearer."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )
