"""Тесты разбора параметров мастер-плейлиста HLS."""

from src.modules.camera.domain.hls import parse_master_info


def test_parse_master_info_reads_params_and_url() -> None:
    """Разбор возвращает кодек, битрейт, разрешение и URL плейлиста."""
    text = (
        "#EXTM3U\n"
        '#EXT-X-STREAM-INF:BANDWIDTH=192000,CODECS="hvc1.1.6.L153.B0",RESOLUTION=1280x720\n'
        "/api/mib/camera/live/hls/playlist.m3u8?id=abc123&token=t\n"
    )
    info = parse_master_info(text)

    assert info is not None
    assert info["codec"] == "hvc1.1.6.L153.B0"
    assert info["bitrate_bps"] == 192000
    assert info["width"] == 1280
    assert info["height"] == 720
    assert info["playlist_id"] == "abc123"
    assert str(info["playlist_url"]).endswith("?id=abc123&token=t")


def test_parse_master_info_skips_comments_and_missing_params() -> None:
    """Комментарии не мешают разбору, отсутствующие поля остаются пустыми."""
    text = (
        "#EXTM3U\n"
        "#EXT-X-VERSION:3\n"
        "#EXT-X-STREAM-INF:CODECS=avc1\n"
        "/api/mib/camera/live/hls/playlist.m3u8?id=xyz\n"
    )
    info = parse_master_info(text)

    assert info is not None
    assert info["codec"] == "avc1"
    assert info["bitrate_bps"] is None
    assert "width" not in info


def test_parse_master_info_returns_none_without_stream() -> None:
    """Без строки EXT-X-STREAM-INF параметров нет."""
    assert parse_master_info("#EXTM3U\n") is None


def test_parse_master_info_returns_none_without_id() -> None:
    """Без идентификатора плейлиста параметры не отдаются."""
    text = "#EXT-X-STREAM-INF:BANDWIDTH=100\n/playlist.m3u8\n"
    assert parse_master_info(text) is None
