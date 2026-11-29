"""Модуль здоровья сервиса и настраиваемых проверок сервера."""

from src.core.modules import ModuleSpec
from src.modules.health.routes import register_check_routes, router
from src.modules.health.settings import HealthSettings

MODULE = ModuleSpec(
    name="health",
    prefix="/api/mib",
    router=router,
    settings_type=HealthSettings,
    instructions="src/modules/health/README.md",
    register=register_check_routes,
)
