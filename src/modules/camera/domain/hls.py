"""Перезапись относительных URI HLS-плейлиста на маршруты сервиса."""

from urllib.parse import parse_qsl, urlencode, urlsplit

SOURCE_PATHS = frozenset({"playlist.m3u8", "segment.ts", "segment.m4s", "init.mp4"})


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
