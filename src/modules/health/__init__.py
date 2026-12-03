"""Модуль здоровья сервиса и настраиваемых проверок сервера."""

from src.core.modules import ModuleSpec
from src.modules.health.api.routes import register_check_routes, router
from src.modules.health.config import HealthSettings
from src.modules.health.manifest import MANIFEST

MODULE = ModuleSpec(
    name=MANIFEST.name,
    prefix=MANIFEST.prefix,
    router=router,
    settings_type=HealthSettings,
    instructions=MANIFEST.instructions,
    register=register_check_routes,
    manifest=MANIFEST,
)
