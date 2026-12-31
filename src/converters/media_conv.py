"""Video & Audio conversions using bundled static FFmpeg with live progress."""
from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional

from ..config import AppSettings
from .base import (
    CREATE_NO_WINDOW,
    ConversionError,
    ProgressCallback,
    find_ffmpeg,
    make_unique_output_path,
)

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_OUT_TIME_RE = re.compile(r"out_time_ms=(\d+)")


def _probe_duration_seconds(ffmpeg: Path, src: Path) -> float:
    proc = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-i", str(src)],
        cwd=tempfile.gettempdir(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )
    m = _DURATION_RE.search(proc.stderr or "")
    if not m:
        return 0.0
    h, mi, s = float(m.group(1)), float(m.group(2)), float(m.group(3))
    return h * 3600.0 + mi * 60.0 + s


def _run_ffmpeg_with_progress(
    ffmpeg: Path,
    args: List[str],
    total_sec: float,
    on_progress: Optional[ProgressCallback],
    label: str,
) -> None:
    cmd = [
        str(ffmpeg),
        "-hide_banner",
        "-y",
        "-nostdin",
        "-progress",
        "pipe:1",
        "-loglevel",
        "error",
        *args,
    ]
    proc = subprocess.Popen(
        cmd,
        cwd=tempfile.gettempdir(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )

    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if line.startswith("out_time_ms=") and total_sec > 0.1 and on_progress:
            m = _OUT_TIME_RE.match(line)
            if m:
                sec = int(m.group(1)) / 1_000_000.0
                pct = min(98, max(5, int((sec / total_sec) * 95) + 3))
                on_progress(pct, label)

    stderr_out = proc.stderr.read() if proc.stderr else ""
    ret = proc.wait()
    if ret != 0:
        err_msg = (stderr_out or "").strip().splitlines()
        short_err = err_msg[-1] if err_msg else f"FFmpeg 退出碼 {ret}"
        raise ConversionError(f"影音轉檔失敗：{short_err}")


def convert_media(
    src: Path,
    target_id: str,
    settings: AppSettings,
    on_progress: Optional[ProgressCallback] = None,
) -> Path:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise ConversionError("找不到內建 FFmpeg 元件，請重新安裝 QuickConvert。")

    if on_progress:
        on_progress(3, f"分析媒體檔案 {src.name}")
    total_sec = _probe_duration_seconds(ffmpeg, src)

    if target_id == "aud_mp3":
        out = make_unique_output_path(src, ".mp3")
        args = ["-i", str(src), "-vn", "-c:a", "libmp3lame", "-b:a", settings.mp3_bitrate, str(out)]
        label = "轉換為 MP3 音訊..."
    elif target_id == "aud_wav":
        out = make_unique_output_path(src, ".wav")
        args = ["-i", str(src), "-vn", "-c:a", "pcm_s16le", str(out)]
        label = "轉換為 WAV 無損音訊..."
    elif target_id == "aud_flac":
        out = make_unique_output_path(src, ".flac")
        args = ["-i", str(src), "-vn", "-c:a", "flac", str(out)]
        label = "轉換為 FLAC 無損音訊..."
    elif target_id == "aud_m4a":
        out = make_unique_output_path(src, ".m4a")
        args = ["-i", str(src), "-vn", "-c:a", "aac", "-b:a", "256k", str(out)]
        label = "轉換為 M4A (AAC) 音訊..."
    elif target_id == "aud_ogg":
        out = make_unique_output_path(src, ".ogg")
        args = ["-i", str(src), "-vn", "-c:a", "libvorbis", "-q:a", "6", str(out)]
        label = "轉換為 OGG 音訊..."
    elif target_id == "aud_opus":
        out = make_unique_output_path(src, ".opus")
        args = ["-i", str(src), "-vn", "-c:a", "libopus", "-b:a", "192k", str(out)]
        label = "轉換為 OPUS 音訊..."
    elif target_id == "vid_mp4":
        out = make_unique_output_path(src, ".mp4")
        args = [
            "-i", str(src),
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(out),
        ]
        label = "轉換為 MP4 (H.264)..."
    elif target_id == "vid_mp4_small":
        out = make_unique_output_path(src, ".mp4", suffix="_small")
        args = [
            "-i", str(src),
            "-vf", "scale='min(1920,iw)':-2",
            "-c:v", "libx264", "-preset", "medium", "-crf", str(settings.video_crf_small), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
            str(out),
        ]
        label = "壓縮影片為小檔 MP4..."
    elif target_id == "vid_mkv":
        out = make_unique_output_path(src, ".mkv")
        args = [
            "-i", str(src),
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k",
            str(out),
        ]
        label = "轉換為 MKV 影片..."
    elif target_id == "vid_webm":
        out = make_unique_output_path(src, ".webm")
        args = [
            "-i", str(src),
            "-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0", "-row-mt", "1",
            "-c:a", "libopus", "-b:a", "128k",
            str(out),
        ]
        label = "轉換為 WebM 影片..."
    elif target_id == "vid_gif":
        out = make_unique_output_path(src, ".gif")
        vf = "fps=15,scale='min(640,iw)':-1:flags=lanczos,split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5"
        args = ["-i", str(src), "-vf", vf, "-loop", "0", str(out)]
        label = "產生高品質 GIF 動圖..."
    else:
        raise ConversionError(f"不支援的影音目標格式：{target_id}")

    _run_ffmpeg_with_progress(ffmpeg, args, total_sec, on_progress, label)
    if on_progress:
        on_progress(100, "影音轉檔完成")
    return out
