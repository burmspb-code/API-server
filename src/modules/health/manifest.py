"""Описание модуля здоровья сервиса для каталога приложения."""

from src import __version__
from src.core.modules import EndpointSpec, ModuleManifest

MANIFEST = ModuleManifest(
    name="health",
    prefix="/api/mib/health",
    version=__version__,
    title="Здоровье сервиса",
    description="Self-check сервиса и настраиваемые проверки сервера.",
    instructions="src/modules/health/README.md",
    endpoints=(
        EndpointSpec(
            key="self_check",
            path="/api/mib/health",
            title="Состояние сервиса",
            description="Дешёвый self-check без токена.",
            is_panel=False,
        ),
        EndpointSpec(
            key="checks",
            path="/api/mib/health/checks",
            title="Проверки сервера",
            description="Список настроенных проверок без их выполнения.",
            panel_group="health",
            sort_order=10,
        ),
    ),
)
