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
    client_description=(
        "Проверка работы сервиса: доступно ли приложение и исправны ли его системы."
    ),
    endpoints=(
        EndpointSpec(
            key="checks",
            path="/api/mib/health/checks",
            title="Проверки сервера",
            description="Список настроенных проверок без их выполнения.",
            panel_group="health",
            sort_order=10,
        ),
        EndpointSpec(
            key="security",
            path="/api/mib/health/security",
            title="Безопасность сервера",
            description="Открытые порты, файервол, SSH и анализ журналов атак.",
            panel_group="health",
            sort_order=20,
        ),
    ),
)
