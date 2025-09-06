import os
import subprocess
import pandas as pd
from typing import Dict, List, Tuple
from ..utils import update_key
from ..utils.models import _AUDIO_DIR, _RAW_AUDIO_FILE, _CLEANED_CHUNKS
from pydub import AudioSegment
from pydub.silence import detect_silence
from pydub.utils import mediainfo
from rich import print as rprint


def normalize_audio_volume(audio_path, output_path, target_db=-20.0, format="wav"):
    audio = AudioSegment.from_file(audio_path)
    change_in_dBFS = target_db - audio.dBFS
    normalized_audio = audio.apply_gain(change_in_dBFS)
    normalized_audio.export(output_path, format=format)
    rprint(
        f"[green]✅ Audio normalized from {audio.dBFS:.1f}dB to {target_db:.1f}dB[/green]"
    )
    return output_path


def convert_input_to_audio(input_file: str):
    os.makedirs(_AUDIO_DIR, exist_ok=True)
    if not os.path.exists(_RAW_AUDIO_FILE):
        # Use FFmpeg to convert both video and audio files to standardized WAV format
        rprint("[blue]🎬 Converting input to high quality WAV audio with FFmpeg...[/blue]")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                input_file,
                "-vn",  # No video (for video files, this strips video; for audio files, this is ignored)
                "-c:a",
                "pcm_s16le",  # PCM 16-bit little-endian (lossless)
                "-ar",
                "16000",  # 16kHz sampling rate
                "-ac",
                "1",  # Mono (single channel)
                "-metadata",
                "encoding=UTF-8",
                _RAW_AUDIO_FILE,
            ],
            check=True,
            stderr=subprocess.PIPE,
        )
        rprint(
            f"[green]✅ Converted <{input_file}> to <{_RAW_AUDIO_FILE}> (WAV, 16kHz, mono, PCM 16-bit)\n[/green]"
        )


def get_audio_duration(audio_file: str) -> float:
    """Get the duration of an audio file using ffmpeg."""
    cmd = ["ffmpeg", "-i", audio_file]
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    _, stderr = process.communicate()
    output = stderr.decode("utf-8", errors="ignore")

    try:
        duration_str = [line for line in output.split("\n") if "Duration" in line][0]
        duration_parts = duration_str.split("Duration: ")[1].split(",")[0].split(":")
        duration = (
            float(duration_parts[0]) * 3600
            + float(duration_parts[1]) * 60
            + float(duration_parts[2])
        )
    except Exception as e:
        print(f"[red]❌ Error: Failed to get audio duration: {e}[/red]")
        duration = 0
    return duration


def split_audio(
    audio_file: str, target_len: float = 30 * 60, win: float = 60
) -> List[Tuple[float, float]]:
    ## 在 [target_len-win, target_len+win] 区间内用 pydub 检测静默，切分音频
    rprint(
        f"[blue]🎙️ Starting audio segmentation {audio_file} {target_len} {win}[/blue]"
    )
    audio = AudioSegment.from_file(audio_file)
    duration = float(mediainfo(audio_file)["duration"])
    if duration <= target_len + win:
        return [(0, duration)]
    segments, pos = [], 0.0
    safe_margin = 0.5  # 静默点前后安全边界，单位秒

    while pos < duration:
        if duration - pos <= target_len:
            segments.append((pos, duration))
            break

        threshold = pos + target_len
        ws, we = int((threshold - win) * 1000), int((threshold + win) * 1000)

        # 获取完整的静默区域
        silence_regions = detect_silence(
            audio[ws:we], min_silence_len=int(safe_margin * 1000), silence_thresh=-30
        )
        silence_regions = [
            (s / 1000 + (threshold - win), e / 1000 + (threshold - win))
            for s, e in silence_regions
        ]
        # 筛选长度足够（至少1秒）且位置适合的静默区域
        valid_regions = [
            (start, end)
            for start, end in silence_regions
            if (end - start) >= (safe_margin * 2)
            and threshold <= start + safe_margin <= threshold + win
        ]

        if valid_regions:
            start, end = valid_regions[0]
            split_at = start + safe_margin  # 在静默区域起始点后0.5秒处切分
        else:
            rprint(
                f"[yellow]⚠️ No valid silence regions found for {audio_file} at {threshold}s, using threshold[/yellow]"
            )
            split_at = threshold

        segments.append((pos, split_at))
        pos = split_at

    rprint(f"[green]🎙️ Audio split completed {len(segments)} segments[/green]")
    return segments


def process_transcription(result: Dict) -> pd.DataFrame:
    all_words = []
    for segment in result["segments"]:
        # Get speaker_id, if not exists, set to None
        speaker_id = segment.get("speaker_id", None)

        for word in segment["words"]:
            # Check word length
            if len(word["word"]) > 30:
                rprint(
                    f"[yellow]⚠️ Warning: Detected word longer than 30 characters, skipping: {word['word']}[/yellow]"
                )
                continue

            # ! For French, we need to convert guillemets to empty strings
            word["word"] = word["word"].replace("»", "").replace("«", "")

            if "start" not in word and "end" not in word:
                if all_words:
                    # Assign the end time of the previous word as the start and end time of the current word
                    word_dict = {
                        "text": word["word"],
                        "start": all_words[-1]["end"],
                        "end": all_words[-1]["end"],
                        "speaker_id": speaker_id,
                    }
                    all_words.append(word_dict)
                else:
                    # If it's the first word, look next for a timestamp then assign it to the current word
                    next_word = next(
                        (w for w in segment["words"] if "start" in w and "end" in w),
                        None,
                    )
                    if next_word:
                        word_dict = {
                            "text": word["word"],
                            "start": next_word["start"],
                            "end": next_word["end"],
                            "speaker_id": speaker_id,
                        }
                        all_words.append(word_dict)
                    else:
                        raise Exception(
                            f"No next word with timestamp found for the current word : {word}"
                        )
            else:
                # Normal case, with start and end times
                word_dict = {
                    "text": f"{word['word']}",
                    "start": word.get(
                        "start", all_words[-1]["end"] if all_words else 0
                    ),
                    "end": word["end"],
                    "speaker_id": speaker_id,
                }

                all_words.append(word_dict)

    return pd.DataFrame(all_words)


def save_results(df: pd.DataFrame):
    os.makedirs("output/log", exist_ok=True)

    # Remove rows where 'text' is empty
    initial_rows = len(df)
    df = df[df["text"].str.len() > 0]
    removed_rows = initial_rows - len(df)
    if removed_rows > 0:
        rprint(f"[blue]ℹ️ Removed {removed_rows} row(s) with empty text.[/blue]")

    # Check for and remove words longer than 20 characters
    long_words = df[df["text"].str.len() > 30]
    if not long_words.empty:
        rprint(
            f"[yellow]⚠️ Warning: Detected {len(long_words)} word(s) longer than 30 characters. These will be removed.[/yellow]"
        )
        df = df[df["text"].str.len() <= 30]

    df["text"] = df["text"].apply(lambda x: f'"{x}"')
    df.to_excel(_CLEANED_CHUNKS, index=False)
    rprint(f"[green]📊 Excel file saved to {_CLEANED_CHUNKS}[/green]")


def save_language(language: str):
    update_key("whisper.detected_language", language)
