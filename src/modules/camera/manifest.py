"""Описание модуля камеры для каталога приложения."""

from src import __version__
from src.core.modules import EndpointSpec, ModuleManifest

MANIFEST = ModuleManifest(
    name="camera",
    prefix="/api/mib/camera",
    version=__version__,
    title="Камера",
    description="Статус, события, live-поток и управление профилем.",
    instructions="src/modules/camera/README.md",
    client_description=(
        "Просмотр видео с камеры в реальном времени, тревожные фото и видео "
        "с возможностью сохранения на устройстве, проверка статуса камеры "
        "и постановка или снятие с охраны."
    ),
    endpoints=(
        EndpointSpec(
            key="status",
            path="/api/mib/camera/status",
            title="Статус камеры",
            description="Профиль, FPS, качество связи и размер очереди.",
            panel_group="camera",
            sort_order=0,
        ),
        EndpointSpec(
            key="events",
            path="/api/mib/camera/events",
            title="События",
            description="Последние события person с медиа-ссылками.",
            panel_group="camera",
            sort_order=10,
        ),
        EndpointSpec(
            key="snapshot",
            path="/api/mib/camera/events/{event_id}/snapshot.jpg",
            title="Снимок события",
            description="Байты JPEG без перекодирования.",
            is_panel=False,
            sort_order=20,
        ),
        EndpointSpec(
            key="clip",
            path="/api/mib/camera/events/{event_id}/clip.mp4",
            title="Клип события",
            description="Потоковый клип с поддержкой Range.",
            is_panel=False,
            sort_order=30,
        ),
        EndpointSpec(
            key="live_token",
            path="/api/mib/camera/live/token",
            title="Live-поток",
            description="Короткоживущий HLS-токен и URL основного потока.",
            panel_group="camera",
            sort_order=40,
        ),
        EndpointSpec(
            key="live_info",
            path="/api/mib/camera/live/info",
            title="Информация о потоке",
            description="Параметры текущего потока и готовая ссылка на плейлист.",
            panel_group="camera",
            sort_order=45,
        ),
        EndpointSpec(
            key="live_main",
            path="/api/mib/camera/live/main.m3u8",
            title="Основной поток",
            description="Мастер-плейлист основного потока.",
            is_panel=False,
            sort_order=50,
        ),
        EndpointSpec(
            key="live_sub",
            path="/api/mib/camera/live/sub.m3u8",
            title="Дополнительный поток",
            description="Мастер-плейлист дополнительного потока.",
            is_panel=False,
            sort_order=60,
        ),
        EndpointSpec(
            key="live_playlist",
            path="/api/mib/camera/live/hls/playlist.m3u8",
            title="Медиа-плейлист",
            description="Плейлист сегментов HLS.",
            is_panel=False,
            sort_order=70,
        ),
        EndpointSpec(
            key="live_segment",
            path="/api/mib/camera/live/hls/segment.ts",
            title="Сегмент HLS",
            description="Один сегмент потока без перекодирования.",
            is_panel=False,
            sort_order=80,
        ),
        EndpointSpec(
            key="control",
            path="/api/mib/camera/control",
            method="POST",
            title="Управление профилем",
            description="Смена профиля armed/disarmed с подтверждением.",
            panel_group="camera",
            sort_order=90,
        ),
    ),
)
