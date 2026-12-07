"""Перезапись URI HLS-плейлиста и разбор параметров мастер-плейлиста."""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit

SOURCE_PATHS = frozenset({"playlist.m3u8", "segment.ts", "segment.m4s", "init.mp4"})
ATTRIBUTE_PATTERN = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)')


def _is_source_uri(path: str) -> bool:
    """Определить, является ли путь строкой плейлиста go2rtc."""
    cleaned = path.lstrip("/")
    if cleaned.startswith("hls/"):
        cleaned = cleaned[4:]
    return cleaned in SOURCE_PATHS


def rewrite_playlist(text: str, target: str, token: str) -> str:
    """Заменить URI go2rtc в плейлисте на маршрут сервиса с токеном."""
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            lines.append(line)
            continue
        parts = urlsplit(stripped)
        if parts.scheme or parts.netloc or not _is_source_uri(parts.path):
            lines.append(line)
            continue
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query["token"] = token
        lines.append(f"{target}?{urlencode(query)}")
    return "\n".join(lines) + "\n"


def _parse_attributes(raw: str) -> dict[str, str]:
    """Разобрать атрибуты строки EXT-X-STREAM-INF в словарь."""
    return {key: value.strip('"') for key, value in ATTRIBUTE_PATTERN.findall(raw)}


def parse_master_info(text: str) -> dict[str, object] | None:
    """Извлечь параметры потока и URL медиа-плейлиста из мастер-плейлиста."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("#EXT-X-STREAM-INF:"):
            continue
        attributes = _parse_attributes(stripped.split(":", 1)[1])
        uri = next(
            (
                item.strip()
                for item in lines[index + 1 :]
                if item.strip() and not item.strip().startswith("#")
            ),
            "",
        )
        if not uri:
            return None
        query = dict(parse_qsl(urlsplit(uri).query, keep_blank_values=True))
        playlist_id = query.get("id")
        if not playlist_id:
            return None
        bitrate = attributes.get("BANDWIDTH", "")
        info: dict[str, object] = {
            "codec": attributes.get("CODECS", ""),
            "bitrate_bps": int(bitrate) if bitrate.isdigit() else None,
            "playlist_id": playlist_id,
            "playlist_url": uri,
        }
        resolution = attributes.get("RESOLUTION", "")
        width, separator, height = resolution.partition("x")
        if separator and width.isdigit() and height.isdigit():
            info["width"] = int(width)
            info["height"] = int(height)
        return info
    return None
