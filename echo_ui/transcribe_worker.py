from __future__ import annotations

import argparse
import faulthandler
import json
import math
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np

try:
    from echo_ui.whisper_engine import TARGET_SPEED, TranscriptionProfile, TranscriptionResult, format_clock
except ImportError:  # run as a script from source, with only this folder on the path
    from whisper_engine import TARGET_SPEED, TranscriptionProfile, TranscriptionResult, format_clock

SAMPLE_RATE = 16000
SEAM_TOLERANCE_SECONDS = 0.100
MAX_SUBTITLE_DURATION = 6.5
MAX_SUBTITLE_CHARS = 84
SUBTITLE_LINE_CHARS = 42


@dataclass
class SegmentRecord:
    start: float
    end: float
    text: str
    source_chunk: int = -1


def emit(event_type: str, **payload) -> None:
    message = {"type": event_type, **payload}
    print("GWJSON " + json.dumps(message, ensure_ascii=False), flush=True)


def append_log(path: Path, message: str) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def atomic_write_text(path: Path, text: str) -> None:
    """Write a complete file beside the destination, then atomically replace it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def choose_silence_aware_split(audio: np.ndarray) -> int:
    total = len(audio)
    if total < SAMPLE_RATE * 20:
        return max(1, total // 2)

    midpoint = total // 2
    search_radius = int(min(30.0, max(8.0, (total / SAMPLE_RATE) * 0.05)) * SAMPLE_RATE)
    left = max(int(total * 0.30), midpoint - search_radius)
    right = min(int(total * 0.70), midpoint + search_radius)
    if right <= left:
        return midpoint

    window = max(1, int(0.40 * SAMPLE_RATE))
    step = max(1, int(0.20 * SAMPLE_RATE))
    candidates: list[tuple[float, int]] = []
    sampled_energies: list[float] = []

    for center in range(left, right + 1, step):
        start = max(0, center - window // 2)
        end = min(total, start + window)
        clip = audio[start:end]
        if len(clip) == 0:
            continue
        energy = float(np.mean(np.abs(clip)))
        sampled_energies.append(energy)
        candidates.append((energy, center))

    if not candidates:
        return midpoint

    median_energy = float(np.median(sampled_energies)) if sampled_energies else 0.0
    distance_scale = max(1.0, float(search_radius))

    def score(item: tuple[float, int]) -> float:
        energy, center = item
        distance_penalty = abs(center - midpoint) / distance_scale
        return energy + (median_energy * 0.18 * distance_penalty)

    _, split = min(candidates, key=lambda item: (score(item), abs(item[1] - midpoint)))
    min_chunk = int(10 * SAMPLE_RATE)
    return max(min_chunk, min(total - min_chunk, split))


def format_srt_time(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000.0)))
    hours, rem = divmod(milliseconds, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def format_vtt_time(seconds: float) -> str:
    return format_srt_time(seconds).replace(",", ".")


def normalized_segment_text(text: str) -> str:
    return " ".join((text or "").strip().split())


def reconcile_chunk_records(
    first: list[SegmentRecord],
    second: list[SegmentRecord],
    split_time: float,
    media_duration: float,
) -> tuple[list[SegmentRecord], int, float, float, float, float, int, float]:
    """
    Preserve every model segment and correct only timestamps that numerically cross
    the known chunk boundary. No audio is duplicated and no transcript text is
    discarded or shifted to reconcile the seam.
    """
    corrections = 0
    correction_seconds = 0.0
    anomaly_count = 0
    anomaly_seconds = 0.0

    def note_correction(amount: float) -> None:
        nonlocal corrections, correction_seconds, anomaly_count, anomaly_seconds
        amount = max(0.0, float(amount))
        if amount <= 0.0:
            return
        corrections += 1
        correction_seconds += amount
        if amount > SEAM_TOLERANCE_SECONDS:
            anomaly_count += 1
            anomaly_seconds += amount

    first_fixed: list[SegmentRecord] = []
    for record in first:
        start = max(0.0, float(record.start))
        end = min(media_duration, max(start + 0.001, float(record.end)))
        if start > split_time:
            note_correction(start - split_time)
            start = max(0.0, split_time - 0.001)
        if end > split_time:
            note_correction(end - split_time)
            end = split_time
        if end <= start:
            start = max(0.0, end - 0.001)
        first_fixed.append(SegmentRecord(start, end, record.text, record.source_chunk))

    second_fixed: list[SegmentRecord] = []
    for record in second:
        start = max(0.0, float(record.start))
        end = min(media_duration, max(start + 0.001, float(record.end)))
        if start < split_time:
            note_correction(split_time - start)
            start = split_time
        if end <= start:
            end = min(media_duration, start + 0.001)
        if start >= media_duration:
            continue
        second_fixed.append(SegmentRecord(start, end, record.text, record.source_chunk))

    first_fixed.sort(key=lambda r: (r.start, r.end))
    second_fixed.sort(key=lambda r: (r.start, r.end))
    raw_left_end = float(first[-1].end) if first else split_time
    raw_right_start = float(second[0].start) if second else split_time
    raw_seam_gap = raw_right_start - raw_left_end
    seam_left_end = first_fixed[-1].end if first_fixed else split_time
    seam_right_start = second_fixed[0].start if second_fixed else split_time
    records = first_fixed + second_fixed
    return (
        records,
        corrections,
        correction_seconds,
        seam_left_end,
        seam_right_start,
        raw_seam_gap,
        anomaly_count,
        anomaly_seconds,
    )


def _split_text_parts(text: str, duration: float) -> list[str]:
    text = normalized_segment_text(text)
    if not text:
        return []
    words = text.split()

    # First guarantee the readability ceiling. A single unusually long token may
    # exceed MAX_SUBTITLE_CHARS, but ordinary text will not.
    parts: list[list[str]] = []
    current: list[str] = []
    current_chars = 0
    for word in words:
        addition = len(word) + (1 if current else 0)
        if current and current_chars + addition > MAX_SUBTITLE_CHARS:
            parts.append(current)
            current = [word]
            current_chars = len(word)
        else:
            current.append(word)
            current_chars += addition
    if current:
        parts.append(current)

    # Then create enough pieces to avoid very long subtitle dwell times when the
    # model returned a long segment. Split the largest splittable piece each time.
    desired = max(1, math.ceil(max(0.001, duration) / MAX_SUBTITLE_DURATION))
    desired = min(desired, max(1, len(words)))
    while len(parts) < desired:
        candidates = [(sum(len(w) for w in part), idx) for idx, part in enumerate(parts) if len(part) > 1]
        if not candidates:
            break
        _size, idx = max(candidates)
        part = parts[idx]
        total_chars = sum(len(w) for w in part) + len(part) - 1
        halfway = total_chars / 2.0
        running = 0
        split_at = 1
        for i, word in enumerate(part[:-1], start=1):
            running += len(word) + (1 if i > 1 else 0)
            if running >= halfway:
                split_at = i
                break
        left = part[:split_at]
        right = part[split_at:]
        if not left or not right:
            break
        parts[idx:idx + 1] = [left, right]

    return [" ".join(part) for part in parts if part]


def build_subtitle_cues(records: list[SegmentRecord]) -> list[SegmentRecord]:
    cues: list[SegmentRecord] = []
    for record in records:
        text = normalized_segment_text(record.text)
        if not text:
            continue
        duration = max(0.001, record.end - record.start)
        parts = _split_text_parts(text, duration)
        if not parts:
            continue
        weights = [max(1, len(part)) for part in parts]
        total_weight = sum(weights)
        consumed = 0
        for index, (part, weight) in enumerate(zip(parts, weights)):
            start = record.start + duration * (consumed / total_weight)
            consumed += weight
            if index == len(parts) - 1:
                end = record.end
            else:
                end = record.start + duration * (consumed / total_weight)
            # For sparse segments that cover long silence, do not leave a short
            # subtitle stuck on screen for the entire model segment duration.
            end = min(end, start + MAX_SUBTITLE_DURATION)
            cues.append(SegmentRecord(start, max(start + 0.001, end), part, record.source_chunk))
    return cues


def wrap_subtitle_text(text: str) -> str:
    text = normalized_segment_text(text)
    if len(text) <= SUBTITLE_LINE_CHARS:
        return text
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    chars = 0
    for word in words:
        addition = len(word) + (1 if current else 0)
        if current and chars + addition > SUBTITLE_LINE_CHARS and len(lines) < 1:
            lines.append(" ".join(current))
            current = [word]
            chars = len(word)
        else:
            current.append(word)
            chars += addition
    if current:
        lines.append(" ".join(current))
    return "\n".join(lines)


def write_outputs(
    output_dir: Path,
    stem: str,
    records: list[SegmentRecord],
) -> tuple[Path, Path, Path, int]:
    txt_path = output_dir / f"{stem}.txt"
    srt_path = output_dir / f"{stem}.srt"
    vtt_path = output_dir / f"{stem}.vtt"

    # TXT preserves the original model segment text. Subtitle-only splitting below
    # does not alter the transcript text or invoke Whisper again.
    texts = [normalized_segment_text(r.text) for r in records]
    texts = [t for t in texts if t]
    atomic_write_text(txt_path, "\n".join(texts) + ("\n" if texts else ""))

    subtitle_records = build_subtitle_cues(records)
    srt_lines: list[str] = []
    vtt_lines: list[str] = ["WEBVTT", ""]
    cue_index = 1
    for record in subtitle_records:
        text = normalized_segment_text(record.text)
        if not text:
            continue
        start = max(0.0, record.start)
        end = max(start + 0.001, record.end)
        display_text = wrap_subtitle_text(text)
        srt_lines.extend([
            str(cue_index),
            f"{format_srt_time(start)} --> {format_srt_time(end)}",
            display_text,
            "",
        ])
        vtt_lines.extend([
            f"{format_vtt_time(start)} --> {format_vtt_time(end)}",
            display_text,
            "",
        ])
        cue_index += 1

    atomic_write_text(srt_path, "\n".join(srt_lines))
    atomic_write_text(vtt_path, "\n".join(vtt_lines))
    return txt_path, srt_path, vtt_path, len(subtitle_records)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--fault-log", required=True)
    args = parser.parse_args()

    request_path = Path(args.request)
    result_path = Path(args.result)
    worker_log = Path(args.log)
    fault_log = Path(args.fault_log)
    request = json.loads(request_path.read_text(encoding="utf-8"))
    profile = TranscriptionProfile(**request["profile"])
    media_path = Path(request["media_path"])
    output_dir = Path(request["output_dir"])
    language = request.get("language") or None
    hardware = request.get("hardware", {})
    software = request.get("software", {})
    output_dir.mkdir(parents=True, exist_ok=True)

    fault_handle = fault_log.open("a", encoding="utf-8")
    faulthandler.enable(file=fault_handle, all_threads=True)

    total_started = time.perf_counter()
    media_duration = 0.0
    decode_seconds = 0.0
    model_load_seconds = 0.0
    warmup_seconds = 0.0
    inference_seconds = 0.0
    output_seconds = 0.0
    split_time_seconds = 0.0
    split_context_seconds = 0.0
    timeline_adjustments = 0
    timeline_adjustment_seconds = 0.0
    subtitle_cue_count = 0
    seam_anomaly_count = 0
    seam_anomaly_seconds = 0.0

    try:
        emit("progress", percent=1.0, message="Decoding media audio...")
        append_log(worker_log, f"GhostWhisper worker v{request.get('app_engine_version', '?')}")
        append_log(worker_log, f"Source: {media_path}")
        append_log(worker_log, f"Profile: {profile}")
        if not media_path.is_file():
            raise FileNotFoundError(media_path)

        from faster_whisper import BatchedInferencePipeline, WhisperModel
        from faster_whisper.audio import decode_audio

        started = time.perf_counter()
        audio = decode_audio(str(media_path), sampling_rate=SAMPLE_RATE)
        decode_seconds = time.perf_counter() - started
        media_duration = len(audio) / SAMPLE_RATE
        if media_duration < 2.0:
            raise RuntimeError("The media is too short to transcribe.")
        audio_mb = audio.nbytes / (1024 ** 2)
        append_log(worker_log, f"Decoded {media_duration:.2f}s of audio in {decode_seconds:.2f}s ({audio_mb:.1f} MiB)")
        emit("log", message=f"Decoded {format_clock(media_duration)} of audio in {decode_seconds:.1f}s")

        split_sample = choose_silence_aware_split(audio)
        split_time_seconds = split_sample / SAMPLE_RATE
        split_context_seconds = 0.0
        chunks = [audio[:split_sample], audio[split_sample:]]
        offsets = [0.0, split_time_seconds]
        durations = [len(chunk) / SAMPLE_RATE for chunk in chunks]
        append_log(
            worker_log,
            f"Silence-aware split at {split_time_seconds:.3f}s with no duplicated seam audio; "
            f"chunk durations {durations[0]:.2f}s / {durations[1]:.2f}s",
        )
        emit(
            "progress",
            percent=5.0,
            message=f"Split near silence at {format_clock(split_time_seconds)}",
        )

        emit("progress", percent=6.0, message=f"Loading Whisper model: {Path(profile.model_size).name}...")
        started = time.perf_counter()
        model = WhisperModel(
            profile.model_size,
            device=profile.device,
            compute_type=profile.compute_type,
            cpu_threads=profile.cpu_threads,
            num_workers=profile.num_workers,
        )
        model_load_seconds = time.perf_counter() - started
        append_log(worker_log, f"Model loaded in {model_load_seconds:.2f}s")

        emit("progress", percent=8.0, message="Warming transcription engine...")
        warm_audio = audio[: min(len(audio), 10 * SAMPLE_RATE)]
        started = time.perf_counter()
        warm_pipe = BatchedInferencePipeline(model=model)
        warm_segments, _warm_info = warm_pipe.transcribe(
            warm_audio,
            batch_size=profile.batch_size,
            beam_size=profile.beam_size,
            language=language,
            vad_filter=True,
            word_timestamps=False,
        )
        for _ in warm_segments:
            pass
        warmup_seconds = time.perf_counter() - started
        append_log(worker_log, f"Warmup completed in {warmup_seconds:.2f}s")

        emit("progress", percent=10.0, message="Transcribing two chunks in parallel...")
        progress_lock = threading.Lock()
        chunk_progress = [0.0, 0.0]
        total_work_duration = max(0.001, durations[0] + durations[1])

        def report_chunk_progress(index: int, value: float) -> None:
            with progress_lock:
                chunk_progress[index] = max(chunk_progress[index], min(1.0, value))
                aggregate = (
                    chunk_progress[0] * durations[0] + chunk_progress[1] * durations[1]
                ) / total_work_duration
                a, b = chunk_progress
            emit(
                "progress",
                percent=10.0 + aggregate * 84.0,
                message=f"Transcribing: A {a * 100.0:.0f}% | B {b * 100.0:.0f}% | overall {aggregate * 100.0:.0f}%",
            )

        def run_chunk(index: int):
            chunk = chunks[index]
            offset = offsets[index]
            duration = max(0.001, durations[index])
            pipeline = BatchedInferencePipeline(model=model)
            segments_iter, info = pipeline.transcribe(
                chunk,
                batch_size=profile.batch_size,
                beam_size=profile.beam_size,
                language=language,
                vad_filter=True,
                word_timestamps=False,
            )
            local_records: list[SegmentRecord] = []
            for segment in segments_iter:
                local_records.append(
                    SegmentRecord(
                        float(segment.start) + offset,
                        float(segment.end) + offset,
                        segment.text,
                        index,
                    )
                )
                report_chunk_progress(index, float(segment.end) / duration)
            report_chunk_progress(index, 1.0)
            return index, local_records, info

        started = time.perf_counter()
        collected = []
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="ghostwhisper") as pool:
            futures = [pool.submit(run_chunk, 0), pool.submit(run_chunk, 1)]
            for future in as_completed(futures):
                collected.append(future.result())
        inference_seconds = max(0.001, time.perf_counter() - started)
        collected.sort(key=lambda item: item[0])

        first_records = collected[0][1]
        second_records = collected[1][1]
        (
            records,
            timeline_adjustments,
            timeline_adjustment_seconds,
            seam_left_end,
            seam_right_start,
            raw_seam_gap,
            seam_anomaly_count,
            seam_anomaly_seconds,
        ) = reconcile_chunk_records(
            first_records,
            second_records,
            split_time_seconds,
            media_duration,
        )
        seam_gap = seam_right_start - seam_left_end
        append_log(
            worker_log,
            f"Seam boundary: raw_gap={raw_seam_gap:+.3f}s final_left_end={seam_left_end:.3f}s "
            f"final_right_start={seam_right_start:.3f}s final_gap={seam_gap:+.3f}s boundary_corrections={timeline_adjustments} "
            f"corrected={timeline_adjustment_seconds:.3f}s anomalies={seam_anomaly_count}",
        )
        if seam_anomaly_count:
            append_log(
                worker_log,
                f"SEAM ANOMALY: {seam_anomaly_count} boundary correction(s) exceeded "
                f"{SEAM_TOLERANCE_SECONDS:.3f}s; total anomalous correction {seam_anomaly_seconds:.3f}s",
            )
            emit(
                "log",
                message=(
                    f"Seam anomaly recorded: {seam_anomaly_count} correction(s) exceeded "
                    f"{SEAM_TOLERANCE_SECONDS * 1000:.0f} ms"
                ),
            )

        infos = [info for _idx, _records, info in collected if info is not None]
        detected_languages = [str(getattr(info, "language", "") or "") for info in infos]
        detected_probs = [float(getattr(info, "language_probability", 0.0) or 0.0) for info in infos]
        if language:
            detected_language = language
            language_probability = 1.0
        else:
            unique_languages = []
            for item in detected_languages:
                if item and item not in unique_languages:
                    unique_languages.append(item)
            detected_language = " / ".join(unique_languages)
            language_probability = max(detected_probs) if detected_probs else 0.0

        emit("progress", percent=95.0, message="Writing transcript and subtitle files safely...")
        started = time.perf_counter()
        txt_path, srt_path, vtt_path, subtitle_cue_count = write_outputs(output_dir, media_path.stem, records)
        output_seconds = time.perf_counter() - started

        total_wall = max(0.001, time.perf_counter() - total_started)
        inference_speed = media_duration / inference_seconds
        end_to_end_speed = media_duration / total_wall
        est_inference = 60.0 / inference_speed if inference_speed > 0 else math.inf
        est_e2e = 60.0 / end_to_end_speed if end_to_end_speed > 0 else math.inf
        text = " ".join(normalized_segment_text(r.text) for r in records if normalized_segment_text(r.text))
        word_count = len(text.split())

        report_json_path = output_dir / f"{media_path.stem}_transcription_report.json"
        summary_path = output_dir / f"{media_path.stem}_transcription_summary.txt"
        failure_path = output_dir / f"{media_path.stem}_failure_report.json"
        try:
            failure_path.unlink(missing_ok=True)
        except Exception:
            pass

        result = TranscriptionResult(
            source_media=str(media_path),
            output_dir=str(output_dir),
            media_duration_seconds=media_duration,
            decode_seconds=decode_seconds,
            model_load_seconds=model_load_seconds,
            warmup_seconds=warmup_seconds,
            inference_seconds=inference_seconds,
            output_write_seconds=output_seconds,
            total_wall_seconds=total_wall,
            inference_speed=inference_speed,
            end_to_end_speed=end_to_end_speed,
            estimated_hour_minutes_inference=est_inference,
            estimated_hour_minutes_end_to_end=est_e2e,
            target_met_end_to_end=end_to_end_speed >= TARGET_SPEED,
            language=detected_language,
            language_probability=language_probability,
            split_time_seconds=split_time_seconds,
            split_context_seconds=split_context_seconds,
            timeline_adjustments=timeline_adjustments,
            timeline_adjustment_seconds=timeline_adjustment_seconds,
            seam_anomaly_count=seam_anomaly_count,
            seam_anomaly_seconds=seam_anomaly_seconds,
            subtitle_cue_count=subtitle_cue_count,
            segment_count=len(records),
            word_count=word_count,
            txt_path=str(txt_path),
            srt_path=str(srt_path),
            vtt_path=str(vtt_path),
            report_json_path=str(report_json_path),
            summary_path=str(summary_path),
            profile=profile.as_dict(),
            error="",
        )

        report_payload = {
            "app_engine_version": request.get("app_engine_version"),
            "target_speed": TARGET_SPEED,
            "hardware": hardware,
            "software": software,
            "seam_raw_gap_seconds": raw_seam_gap,
            "seam_final_gap_seconds": seam_gap,
            "seam_tolerance_seconds": SEAM_TOLERANCE_SECONDS,
            **result.as_dict(),
        }
        atomic_write_text(report_json_path, json.dumps(report_payload, indent=2, ensure_ascii=False))
        verdict = "TARGET MET" if result.target_met_end_to_end else "target not met"
        summary_lines = [
            f"GhostWhisper Standalone v{request.get('app_engine_version', '?')} transcription report",
            "",
            f"Source: {media_path}",
            f"Media duration: {format_clock(media_duration)} ({media_duration / 60.0:.2f} min)",
            f"Detected language: {detected_language or 'unknown'}" + (f" ({language_probability * 100.0:.1f}%)" if language_probability else ""),
            f"Split point: {format_clock(split_time_seconds)}",
            "Seam context: none (no duplicated audio)",
            f"Boundary timestamp corrections: {timeline_adjustments} ({timeline_adjustment_seconds:.3f}s total)",
            f"Seam anomalies: {seam_anomaly_count} ({seam_anomaly_seconds:.3f}s total beyond {SEAM_TOLERANCE_SECONDS:.3f}s tolerance)",
            "",
            f"Audio decode: {decode_seconds:.2f}s",
            f"Model load: {model_load_seconds:.2f}s",
            f"Warmup: {warmup_seconds:.2f}s",
            f"Inference: {inference_seconds:.2f}s ({inference_speed:.2f}x real time)",
            f"Output writing: {output_seconds:.2f}s",
            f"End-to-end time: {total_wall:.2f}s ({end_to_end_speed:.2f}x real time)",
            f"Estimated 60-minute media time from end-to-end speed: {est_e2e:.2f} min",
            f"Target: {verdict} (goal >= {TARGET_SPEED:.1f}x real time)",
            "",
            f"Model segments: {len(records)}",
            f"Subtitle cues: {subtitle_cue_count}",
            f"Words: {word_count}",
            "",
            "Profile:",
            f"small / beam {profile.beam_size} / batch {profile.batch_size} / {profile.num_workers} workers / 2 chunks / {profile.cpu_threads} threads per worker / CPU int8",
            "",
            "Outputs:",
            str(txt_path),
            str(srt_path),
            str(vtt_path),
        ]
        atomic_write_text(summary_path, "\n".join(summary_lines) + "\n")
        atomic_write_text(result_path, json.dumps(result.as_dict(), indent=2, ensure_ascii=False))

        append_log(worker_log, f"Model segments: {len(records)}; subtitle cues: {subtitle_cue_count}")
        append_log(worker_log, f"Inference speed: {inference_speed:.2f}x")
        append_log(worker_log, f"End-to-end speed: {end_to_end_speed:.2f}x")
        append_log(worker_log, f"Result: {verdict}")
        emit("log", message=f"Inference speed: {inference_speed:.2f}x real time")
        emit("log", message=f"End-to-end speed: {end_to_end_speed:.2f}x real time")
        emit("progress", percent=100.0, message=f"Complete: {end_to_end_speed:.2f}x real time, {verdict}")
        return 0

    except Exception as exc:
        tb = traceback.format_exc()
        append_log(worker_log, tb)
        total_wall = max(0.001, time.perf_counter() - total_started)
        failure = TranscriptionResult(
            source_media=str(media_path),
            output_dir=str(output_dir),
            media_duration_seconds=media_duration,
            decode_seconds=decode_seconds,
            model_load_seconds=model_load_seconds,
            warmup_seconds=warmup_seconds,
            inference_seconds=inference_seconds,
            output_write_seconds=output_seconds,
            total_wall_seconds=total_wall,
            inference_speed=0.0,
            end_to_end_speed=0.0,
            estimated_hour_minutes_inference=math.inf,
            estimated_hour_minutes_end_to_end=math.inf,
            target_met_end_to_end=False,
            language="",
            language_probability=0.0,
            split_time_seconds=split_time_seconds,
            split_context_seconds=split_context_seconds,
            timeline_adjustments=timeline_adjustments,
            timeline_adjustment_seconds=timeline_adjustment_seconds,
            seam_anomaly_count=seam_anomaly_count,
            seam_anomaly_seconds=seam_anomaly_seconds,
            subtitle_cue_count=subtitle_cue_count,
            segment_count=0,
            word_count=0,
            txt_path="",
            srt_path="",
            vtt_path="",
            report_json_path="",
            summary_path="",
            profile=profile.as_dict(),
            error=f"{type(exc).__name__}: {exc}",
        )
        failure_payload = {
            "app_engine_version": request.get("app_engine_version"),
            "hardware": hardware,
            "software": software,
            "traceback": tb,
            **failure.as_dict(),
        }
        try:
            atomic_write_text(result_path, json.dumps(failure.as_dict(), indent=2, ensure_ascii=False, allow_nan=True))
            visible_failure = output_dir / f"{media_path.stem}_failure_report.json"
            atomic_write_text(visible_failure, json.dumps(failure_payload, indent=2, ensure_ascii=False, allow_nan=True))
        except Exception:
            pass
        emit("log", message=f"ERROR: {failure.error}")
        return 2
    finally:
        fault_handle.flush()
        fault_handle.close()


if __name__ == "__main__":
    raise SystemExit(main())
