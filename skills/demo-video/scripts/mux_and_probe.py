#!/usr/bin/env python3
"""Wrapper determinista sin dependencias sobre ffmpeg/ffprobe para demos en vídeo.

Soporta:
- probe: inspecciona resolución, fps, duración y pistas vía ffprobe.
- proxy-720p: genera borrador rápido 720p (silenciado por defecto para headless).
- mux: mezcla vídeo con locución normalizada (loudnorm) y BGM con ducking (-18 a -24 dB).
- --dry-run: construye y muestra el comando exacto sin ejecutarlo.
- --self-test: valida constructores y parseo 100% offline sin vídeos de muestra.
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def parse_fps(raw: str | None) -> float | None:
    if not raw or raw in {"0/0", "N/A"}:
        return None
    if "/" in raw:
        num_s, den_s = raw.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            return round(num / den, 3) if den != 0 else None
        except ValueError:
            return None
    try:
        return round(float(raw), 3)
    except ValueError:
        return None


def parse_ffprobe_payload(payload: dict[str, Any]) -> dict[str, Any]:
    fmt = payload.get("format") or {}
    streams = payload.get("streams") or []

    video_info: dict[str, Any] | None = None
    audio_info: dict[str, Any] | None = None

    for stream in streams:
        codec_type = stream.get("codec_type")
        if codec_type == "video" and video_info is None:
            fps = parse_fps(stream.get("avg_frame_rate")) or parse_fps(stream.get("r_frame_rate"))
            video_info = {
                "codec": stream.get("codec_name"),
                "width": stream.get("width"),
                "height": stream.get("height"),
                "fps": fps,
                "pix_fmt": stream.get("pix_fmt"),
            }
        elif codec_type == "audio" and audio_info is None:
            sr = stream.get("sample_rate")
            audio_info = {
                "codec": stream.get("codec_name"),
                "sample_rate": int(sr) if isinstance(sr, str) and sr.isdigit() else sr,
                "channels": stream.get("channels"),
                "channel_layout": stream.get("channel_layout"),
            }

    def _to_float(val: Any) -> float | None:
        try:
            return round(float(val), 3)
        except (TypeError, ValueError):
            return None

    def _to_int(val: Any) -> int | None:
        try:
            return int(val)
        except (TypeError, ValueError):
            return None

    return {
        "filename": fmt.get("filename"),
        "format_name": fmt.get("format_name"),
        "duration_sec": _to_float(fmt.get("duration")),
        "size_bytes": _to_int(fmt.get("size")),
        "bit_rate": _to_int(fmt.get("bit_rate")),
        "stream_count": len(streams),
        "video": video_info,
        "audio": audio_info,
    }


def build_probe_cmd(media_path: str, ffprobe_bin: str = "ffprobe") -> list[str]:
    return [
        ffprobe_bin,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        media_path,
    ]


def build_proxy_720p_cmd(
    input_path: str,
    output_path: str,
    fps: int = 30,
    crf: int = 26,
    preset: str = "veryfast",
    mute: bool = True,
    ffmpeg_bin: str = "ffmpeg",
) -> list[str]:
    if fps <= 0 or fps > 120:
        raise ValueError(f"fps fuera de rango (1..120): {fps}")
    if crf < 14 or crf > 40:
        raise ValueError(f"crf fuera de rango (14..40): {crf}")

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        input_path,
        "-vf",
        "scale=-2:720:flags=lanczos",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]
    if mute:
        cmd.append("-an")
    else:
        cmd.extend(["-c:a", "aac", "-b:a", "128k"])
    cmd.append(output_path)
    return cmd


def build_mux_cmd(
    video_path: str,
    output_path: str,
    voice_path: str | None = None,
    bgm_path: str | None = None,
    duck_db: float = -20.0,
    target_lufs: float = -16.0,
    ffmpeg_bin: str = "ffmpeg",
) -> tuple[list[str], list[str]]:
    if not voice_path and not bgm_path:
        raise ValueError("Debes indicar al menos --voice o --bgm para ejecutar mux.")
    if duck_db > -6.0 or duck_db < -36.0:
        raise ValueError(f"--duck-db fuera de rango seguro (-36 a -6 dB): {duck_db}")
    if target_lufs > -8.0 or target_lufs < -30.0:
        raise ValueError(f"--target-lufs fuera de rango (-30 a -8 LUFS): {target_lufs}")

    warnings: list[str] = []
    if voice_path and bgm_path and not (-24.0 <= duck_db <= -18.0):
        warnings.append(
            f"duck_db={duck_db} dB está fuera del rango recomendado (-24 a -18 dB bajo voz)."
        )

    cmd = [ffmpeg_bin, "-y", "-i", video_path]
    if voice_path and bgm_path:
        cmd.extend(["-i", voice_path, "-i", bgm_path])
        filter_complex = (
            f"[1:a]loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11,asplit=2[v_mix][v_sc];"
            f"[2:a]volume={duck_db:.1f}dB[bgm_att];"
            "[bgm_att][v_sc]sidechaincompress=threshold=0.03:ratio=6:attack=25:release=250[bgm_duck];"
            "[v_mix][bgm_duck]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
    elif voice_path:
        cmd.extend(["-i", voice_path])
        filter_complex = f"[1:a]loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11[aout]"
    else:
        assert bgm_path is not None
        cmd.extend(["-i", bgm_path])
        filter_complex = f"[1:a]volume={duck_db:.1f}dB[aout]"

    cmd.extend(
        [
            "-filter_complex",
            filter_complex,
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            output_path,
        ]
    )
    return cmd, warnings


def _require_binary(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise FileNotFoundError(f"No se encontró '{name}' en PATH.")
    return found


def run_probe(media_path: str, dry_run: bool) -> dict[str, Any]:
    ffprobe_bin = "ffprobe" if dry_run else _require_binary("ffprobe")
    cmd = build_probe_cmd(media_path, ffprobe_bin=ffprobe_bin)
    if dry_run:
        return {
            "action": "probe",
            "dry_run": True,
            "command": cmd,
            "shell_preview": shlex.join(cmd),
        }
    if not Path(media_path).is_file():
        raise FileNotFoundError(f"Archivo multimedia no encontrado: {media_path}")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe falló ({proc.returncode}): {proc.stderr.strip()}")
    payload = json.loads(proc.stdout)
    return {
        "action": "probe",
        "dry_run": False,
        "command": cmd,
        "summary": parse_ffprobe_payload(payload),
    }


def run_proxy_720p(args: argparse.Namespace) -> dict[str, Any]:
    ffmpeg_bin = "ffmpeg" if args.dry_run else _require_binary("ffmpeg")
    mute = not args.keep_audio
    cmd = build_proxy_720p_cmd(
        args.input,
        args.output,
        fps=args.fps,
        crf=args.crf,
        preset=args.preset,
        mute=mute,
        ffmpeg_bin=ffmpeg_bin,
    )
    result: dict[str, Any] = {
        "action": "proxy-720p",
        "dry_run": args.dry_run,
        "muted": mute,
        "command": cmd,
        "shell_preview": shlex.join(cmd),
    }
    if args.dry_run:
        return result
    if not Path(args.input).is_file():
        raise FileNotFoundError(f"Vídeo de entrada no encontrado: {args.input}")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg proxy-720p falló ({proc.returncode}): {proc.stderr.strip()}")
    if shutil.which("ffprobe"):
        result["probe"] = run_probe(args.output, dry_run=False)["summary"]
    return result


def run_mux(args: argparse.Namespace) -> dict[str, Any]:
    ffmpeg_bin = "ffmpeg" if args.dry_run else _require_binary("ffmpeg")
    cmd, warnings = build_mux_cmd(
        args.video,
        args.output,
        voice_path=args.voice,
        bgm_path=args.bgm,
        duck_db=args.duck_db,
        target_lufs=args.target_lufs,
        ffmpeg_bin=ffmpeg_bin,
    )
    result: dict[str, Any] = {
        "action": "mux",
        "dry_run": args.dry_run,
        "warnings": warnings,
        "command": cmd,
        "shell_preview": shlex.join(cmd),
    }
    if args.dry_run:
        return result
    for label, path_val in (("video", args.video), ("voice", args.voice), ("bgm", args.bgm)):
        if path_val and not Path(path_val).is_file():
            raise FileNotFoundError(f"Archivo de {label} no encontrado: {path_val}")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg mux falló ({proc.returncode}): {proc.stderr.strip()}")
    if shutil.which("ffprobe"):
        result["probe"] = run_probe(args.output, dry_run=False)["summary"]
    return result


def run_self_test() -> int:
    # 1. Prueba del constructor probe
    p_cmd = build_probe_cmd("demo.mp4")
    assert p_cmd[0] == "ffprobe" and "-show_streams" in p_cmd and p_cmd[-1] == "demo.mp4"

    # 2. Prueba de parseo ffprobe con payload simulado
    mock_payload = {
        "format": {
            "filename": "demo.mp4",
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
            "duration": "28.450000",
            "size": "2457600",
            "bit_rate": "691000",
        },
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1280,
                "height": 720,
                "avg_frame_rate": "30000/1001",
                "pix_fmt": "yuv420p",
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
                "channel_layout": "stereo",
            },
        ],
    }
    parsed = parse_ffprobe_payload(mock_payload)
    assert parsed["duration_sec"] == 28.45
    assert parsed["video"]["width"] == 1280 and parsed["video"]["height"] == 720
    assert parsed["video"]["fps"] == 29.97
    assert parsed["audio"]["sample_rate"] == 48000

    # 3. Prueba de proxy-720p (silenciado por defecto)
    proxy_cmd = build_proxy_720p_cmd("raw.mp4", "draft_720p.mp4")
    assert "scale=-2:720:flags=lanczos" in proxy_cmd
    assert "-an" in proxy_cmd
    assert "+faststart" in proxy_cmd

    # 4. Prueba de mux voz + BGM con ducking normalizado
    mux_cmd, warns = build_mux_cmd(
        "video.mp4", "out.mp4", voice_path="voice.wav", bgm_path="bgm.mp3", duck_db=-20.0
    )
    assert warns == []
    fc_idx = mux_cmd.index("-filter_complex") + 1
    fc = mux_cmd[fc_idx]
    assert "loudnorm=I=-16.0" in fc
    assert "volume=-20.0dB" in fc
    assert "sidechaincompress" in fc
    assert "amix=inputs=2" in fc

    # 5. Prueba de validaciones defensivas
    _, warns_range = build_mux_cmd(
        "video.mp4", "out.mp4", voice_path="voice.wav", bgm_path="bgm.mp3", duck_db=-12.0
    )
    assert len(warns_range) == 1

    for bad_call in (
        lambda: build_mux_cmd("video.mp4", "out.mp4"),
        lambda: build_mux_cmd("video.mp4", "out.mp4", bgm_path="bgm.mp3", duck_db=-2.0),
    ):
        failed = False
        try:
            bad_call()
        except ValueError:
            failed = True
        assert failed, "Se esperaba ValueError en validación defensiva"

    # 6. Prueba de dry-run end-to-end
    dry_res = run_probe("sample.mp4", dry_run=True)
    assert dry_res["dry_run"] is True and "ffprobe" in dry_res["shell_preview"]

    print("OK: mux_and_probe.py self-test superado (probe, proxy-720p, mux, validaciones).")
    return 0


def format_text(result: dict[str, Any]) -> str:
    lines = [f"[{result['action']}] dry_run={result['dry_run']}"]
    if "shell_preview" in result:
        lines.append(f"cmd: {result['shell_preview']}")
    for warn in result.get("warnings") or []:
        lines.append(f"AVISO: {warn}")
    summary = result.get("summary") or result.get("probe")
    if isinstance(summary, dict):
        vid = summary.get("video") or {}
        aud = summary.get("audio") or {}
        lines.append(
            f"media: dur={summary.get('duration_sec')}s size={summary.get('size_bytes')}B "
            f"video={vid.get('width')}x{vid.get('height')}@{vid.get('fps')}fps({vid.get('codec')}) "
            f"audio={aud.get('codec')}@{aud.get('sample_rate')}Hz({aud.get('channels')}ch)"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Wrapper sin dependencias de ffmpeg/ffprobe para demos en vídeo."
    )
    parser.add_argument("--self-test", action="store_true", help="Ejecuta autocomprobación offline.")
    sub = parser.add_subparsers(dest="command")

    p_probe = sub.add_parser("probe", help="Inspecciona un archivo multimedia con ffprobe.")
    p_probe.add_argument("media", help="Ruta del archivo multimedia.")
    p_probe.add_argument("--dry-run", action="store_true", help="Solo muestra el comando.")
    p_probe.add_argument("--json", action="store_true", help="Salida estructurada en JSON.")

    p_proxy = sub.add_parser("proxy-720p", help="Genera borrador rápido 720p.")
    p_proxy.add_argument("input", help="Vídeo de entrada.")
    p_proxy.add_argument("output", help="Vídeo de salida 720p.")
    p_proxy.add_argument("--fps", type=int, default=30, help="FPS objetivo (por defecto 30).")
    p_proxy.add_argument("--crf", type=int, default=26, help="Calidad CRF (por defecto 26).")
    p_proxy.add_argument("--preset", default="veryfast", help="Preset x264 (por defecto veryfast).")
    p_proxy.add_argument("--keep-audio", action="store_true", help="Conservar audio (por defecto silenciado).")
    p_proxy.add_argument("--dry-run", action="store_true", help="Solo muestra el comando.")
    p_proxy.add_argument("--json", action="store_true", help="Salida estructurada en JSON.")

    p_mux = sub.add_parser("mux", help="Mezcla vídeo con locución normalizada y/o BGM con ducking.")
    p_mux.add_argument("video", help="Vídeo base.")
    p_mux.add_argument("output", help="MP4 de salida.")
    p_mux.add_argument("--voice", help="Pista de locución o TTS.")
    p_mux.add_argument("--bgm", help="Pista de música de fondo.")
    p_mux.add_argument("--duck-db", type=float, default=-20.0, help="Atenuación BGM en dB (-24 a -18 recomendado).")
    p_mux.add_argument("--target-lufs", type=float, default=-16.0, help="Objetivo LUFS de voz (por defecto -16).")
    p_mux.add_argument("--dry-run", action="store_true", help="Solo muestra el comando.")
    p_mux.add_argument("--json", action="store_true", help="Salida estructurada en JSON.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    if not args.command:
        parser.print_help()
        return 2

    try:
        if args.command == "probe":
            result = run_probe(args.media, dry_run=args.dry_run)
        elif args.command == "proxy-720p":
            result = run_proxy_720p(args)
        elif args.command == "mux":
            result = run_mux(args)
        else:
            parser.error(f"Subcomando desconocido: {args.command}")
            return 2
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if getattr(args, "json", False):
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(format_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
