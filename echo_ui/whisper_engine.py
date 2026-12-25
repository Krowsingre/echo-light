from __future__ import annotations

import json
import os
import platform
import queue
import subprocess
import sys
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

import psutil

APP_ENGINE_VERSION = "0.3.2"
TARGET_SPEED = 6.0


@dataclass(frozen=True)
class HardwareInfo:
    cpu_name: str
    physical_cores: int
    logical_cores: int
    memory_gb: float
    gpu_names: tuple[str, ...]
    cuda_device_count: int
    platform: str

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TranscriptionProfile:
    model_size: str = "small"
    beam_size: int = 1
    batch_size: int = 8
    cpu_threads: int = 5
    num_workers: int = 2
    chunks: int = 2
    compute_type: str = "int8"
    device: str = "cpu"

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class TranscriptionResult:
    source_media: str
    output_dir: str
    media_duration_seconds: float
    decode_seconds: float
    model_load_seconds: float
    warmup_seconds: float
    inference_seconds: float
    output_write_seconds: float
    total_wall_seconds: float
    inference_speed: float
    end_to_end_speed: float
    estimated_hour_minutes_inference: float
    estimated_hour_minutes_end_to_end: float
    target_met_end_to_end: bool
    language: str
    language_probability: float
    split_time_seconds: float
    split_context_seconds: float
    timeline_adjustments: int
    timeline_adjustment_seconds: float
    seam_anomaly_count: int
    seam_anomaly_seconds: float
    subtitle_cue_count: int
    segment_count: int
    word_count: int
    txt_path: str
    srt_path: str
    vtt_path: str
    report_json_path: str
    summary_path: str
    profile: dict
    error: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


class CancelledError(RuntimeError):
    pass


def _run_text_command(args: list[str]) -> str:
    try:
        result = subprocess.run(
            args,
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0),
        )
        return (result.stdout or "").strip()
    except Exception:
        return ""


def _windows_cim_value(class_name: str, property_name: str) -> list[str]:
    if os.name != "nt":
        return []
    command = f"Get-CimInstance {class_name} | ForEach-Object {{ $_.{property_name} }}"
    output = _run_text_command(["powershell", "-NoProfile", "-Command", command])
    return [line.strip() for line in output.splitlines() if line.strip()]


def _package_version(package_name: str) -> str:
    try:
        from importlib.metadata import version
        return version(package_name)
    except Exception:
        return "unknown"


def software_versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "faster-whisper": _package_version("faster-whisper"),
        "ctranslate2": _package_version("ctranslate2"),
        "av": _package_version("av"),
        "numpy": _package_version("numpy"),
        "PyQt6": _package_version("PyQt6"),
        "psutil": _package_version("psutil"),
    }


def detect_hardware() -> HardwareInfo:
    cpu_names = _windows_cim_value("Win32_Processor", "Name")
    cpu_name = cpu_names[0] if cpu_names else (platform.processor() or platform.machine() or "Unknown CPU")
    physical = psutil.cpu_count(logical=False) or 1
    logical = psutil.cpu_count(logical=True) or physical
    memory_gb = round(psutil.virtual_memory().total / (1024 ** 3), 1)
    gpu_names = _windows_cim_value("Win32_VideoController", "Name")
    cuda_count = 0
    try:
        import ctranslate2
        cuda_count = int(ctranslate2.get_cuda_device_count())
    except Exception:
        cuda_count = 0
    return HardwareInfo(
        cpu_name=cpu_name,
        physical_cores=physical,
        logical_cores=logical,
        memory_gb=memory_gb,
        gpu_names=tuple(gpu_names),
        cuda_device_count=cuda_count,
        platform=f"{platform.system()} {platform.release()} ({platform.machine()})",
    )


def optimized_cpu_profile(hw: HardwareInfo) -> TranscriptionProfile:
    # The reference Vivobook benchmark established 5 threads x 2 workers as the
    # fastest stable topology. Scale down conservatively on smaller CPUs.
    threads = 5 if hw.physical_cores >= 10 else max(1, hw.physical_cores // 2)
    return TranscriptionProfile(cpu_threads=threads)


def format_clock(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    whole = int(seconds)
    hours, rem = divmod(whole, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


class TranscriptionEngine:
    """GUI-side controller. Native inference runs in one isolated child process."""

    def __init__(self, hardware: Optional[HardwareInfo] = None):
        self.hardware = hardware or detect_hardware()
        self.profile = optimized_cpu_profile(self.hardware)
        self._active_process: Optional[subprocess.Popen] = None

    def cancel(self) -> None:
        process = self._active_process
        if process and process.poll() is None:
            try:
                process.terminate()
            except Exception:
                pass

    def transcribe(
        self,
        media_path: str | Path,
        output_dir: str | Path,
        language: Optional[str] = None,
        progress: Optional[Callable[[float, str], None]] = None,
        log: Optional[Callable[[str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> TranscriptionResult:
        media_path = Path(media_path)
        output_dir = Path(output_dir)
        progress = progress or (lambda _p, _s: None)
        log = log or (lambda _s: None)
        cancel_event = cancel_event or threading.Event()

        if not media_path.is_file():
            raise FileNotFoundError(media_path)
        output_dir.mkdir(parents=True, exist_ok=True)

        request_path = output_dir / ".ghostwhisper_request.json"
        result_path = output_dir / ".ghostwhisper_result.json"
        worker_log = output_dir / "transcription.log"
        fault_log = output_dir / "native_fault.log"
        for old in (result_path,):
            try:
                old.unlink(missing_ok=True)
            except Exception:
                pass

        # Keep each run's diagnostics self-contained.
        for diagnostic in (worker_log, fault_log):
            try:
                diagnostic.write_text("", encoding="utf-8")
            except Exception:
                pass

        request = {
            "app_engine_version": APP_ENGINE_VERSION,
            "media_path": str(media_path),
            "output_dir": str(output_dir),
            "language": language,
            "target_speed": TARGET_SPEED,
            "profile": self.profile.as_dict(),
            "hardware": self.hardware.as_dict(),
            "software": software_versions(),
        }
        request_path.write_text(json.dumps(request, indent=2), encoding="utf-8")

        if getattr(sys, "frozen", False):
            worker_command = [sys.executable, "--transcribe-worker"]
        else:
            worker_command = [sys.executable, str(Path(__file__).with_name("transcribe_worker.py"))]
        args = [
            *worker_command,
            "--request", str(request_path),
            "--result", str(result_path),
            "--log", str(worker_log),
            "--fault-log", str(fault_log),
        ]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self._active_process = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creationflags,
        )

        output_queue: queue.Queue[str | None] = queue.Queue()

        def read_output() -> None:
            process = self._active_process
            if process is None or process.stdout is None:
                output_queue.put(None)
                return
            try:
                for raw_line in process.stdout:
                    output_queue.put(raw_line)
            finally:
                output_queue.put(None)

        reader = threading.Thread(target=read_output, name="ghostwhisper-worker-output", daemon=True)
        reader.start()

        def handle_line(raw_line: str) -> None:
            line = raw_line.rstrip("\r\n")
            if line.startswith("GWJSON "):
                try:
                    event = json.loads(line[7:])
                    kind = event.get("type")
                    if kind == "progress":
                        progress(float(event.get("percent", 0.0)), str(event.get("message", "")))
                    elif kind == "log":
                        log(str(event.get("message", "")))
                    return
                except Exception:
                    pass
            if line:
                log(line)

        try:
            stream_closed = False
            while True:
                if cancel_event.is_set():
                    log("Cancellation requested. Terminating transcription worker...")
                    self.cancel()
                    try:
                        self._active_process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        self._active_process.kill()
                        self._active_process.wait(timeout=5)
                    raise CancelledError("Transcription cancelled")

                try:
                    item = output_queue.get(timeout=0.10)
                    if item is None:
                        stream_closed = True
                    else:
                        handle_line(item)
                except queue.Empty:
                    pass

                if self._active_process.poll() is not None and stream_closed:
                    break

            # Drain any final lines queued just before process exit.
            while True:
                try:
                    item = output_queue.get_nowait()
                except queue.Empty:
                    break
                if item is not None:
                    handle_line(item)

            exit_code = self._active_process.returncode
        finally:
            self._active_process = None

        if result_path.is_file():
            payload = json.loads(result_path.read_text(encoding="utf-8"))
            result = TranscriptionResult(**payload)
            if result.error:
                raise RuntimeError(result.error)
            if exit_code not in (0, None):
                raise RuntimeError(f"Transcription worker exited with code {exit_code}")
            progress(100.0, "Transcription complete")
            return result

        detail = f"Transcription worker exited with code {exit_code} before writing a result."
        if fault_log.is_file() and fault_log.stat().st_size:
            detail += f" Native fault details were saved to {fault_log.name}."
        raise RuntimeError(detail)
