"""ASGI-точка входа в API-сервис."""

from src.app import create_app

app = create_app()
