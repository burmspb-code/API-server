"""Перезапись относительных URI HLS-плейлиста на маршруты сервиса."""

from urllib.parse import parse_qsl, urlencode, urlsplit


def rewrite_playlist(text: str, target: str, token: str) -> str:
    """Заменить относительные URI строк на наш маршрут с токеном."""
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            lines.append(line)
            continue
        parts = urlsplit(stripped)
        if not parts.path.lstrip("/").startswith("hls/"):
            lines.append(line)
            continue
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query["token"] = token
        lines.append(f"{target}?{urlencode(query)}")
    return "\n".join(lines) + "\n"
