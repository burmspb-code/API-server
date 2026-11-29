"""ASGI entry point for the API service."""

from src.app import create_app

app = create_app()
