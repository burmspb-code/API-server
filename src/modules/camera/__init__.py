"""Модуль камеры: статус, события, live и управление профилем."""

from src.core.modules import ModuleSpec
from src.modules.camera.api.routes import router
from src.modules.camera.config import CameraSettings
from src.modules.camera.manifest import MANIFEST

MODULE = ModuleSpec(
    name=MANIFEST.name,
    prefix=MANIFEST.prefix,
    router=router,
    settings_type=CameraSettings,
    instructions=MANIFEST.instructions,
    manifest=MANIFEST,
)
