"""Модуль камеры: статус, события, live и управление профилем."""

from src.core.modules import ModuleSpec
from src.modules.camera.routes import router
from src.modules.camera.settings import CameraSettings

MODULE = ModuleSpec(
    name="camera",
    prefix="/api/mib",
    router=router,
    settings_type=CameraSettings,
    instructions="src/modules/camera/README.md",
)
