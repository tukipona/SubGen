import os
import warnings
import time
import subprocess
import torch
import whisperx
import librosa
from rich import print as rprint
from ..utils import load_key, update_key, except_handler

warnings.filterwarnings("ignore")
MODEL_DIR = load_key("model_dir")
ALIGNMENT_MODEL_MAP = load_key("alignment_model_map")


@except_handler("failed to check hf mirror", default_return=None)
def check_hf_mirror():
    mirrors = {"Official": "huggingface.co", "Mirror": "hf-mirror.com"}
    fastest_url = f"https://{mirrors['Official']}"
    best_time = float("inf")
    rprint("[cyan]🔍 Checking HuggingFace mirrors...[/cyan]")
    for name, domain in mirrors.items():
        if os.name == "nt":
            cmd = ["ping", "-n", "1", "-w", "3000", domain]
        else:
            cmd = ["ping", "-c", "1", "-W", "3", domain]
        start = time.time()
        result = subprocess.run(cmd, capture_output=True, text=True)
        response_time = time.time() - start
        if result.returncode == 0:
            if response_time < best_time:
                best_time = response_time
                fastest_url = f"https://{domain}"
            rprint(f"[green]✓ {name}:[/green] {response_time:.2f}s")
    if best_time == float("inf"):
        rprint("[yellow]⚠️ All mirrors failed, using default[/yellow]")
    rprint(f"[cyan]🚀 Selected mirror:[/cyan] {fastest_url} ({best_time:.2f}s)")
    return fastest_url


@except_handler("WhisperX processing error:")
def transcribe_audio(audio_file, start, end):
    os.environ["HF_ENDPOINT"] = check_hf_mirror()
    WHISPER_LANGUAGE = load_key("whisper.language")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    rprint(f"🚀 Starting WhisperX using device: {device} ...")

    if device == "cuda":
        gpu_mem = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        batch_size = 16 if gpu_mem > 8 else 2
        compute_type = "float16" if torch.cuda.is_bf16_supported() else "int8"
        rprint(
            f"[cyan]🎮 GPU memory:[/cyan] {gpu_mem:.2f} GB, [cyan]📦 Batch size:[/cyan] {batch_size}, [cyan]⚙️ Compute type:[/cyan] {compute_type}"
        )
    else:
        batch_size = 1
        compute_type = "int8"
        rprint(
            f"[cyan]📦 Batch size:[/cyan] {batch_size}, [cyan]⚙️ Compute type:[/cyan] {compute_type}"
        )
    rprint(
        f"[green]▶️ Starting WhisperX for segment {start:.2f}s to {end:.2f}s...[/green]"
    )

    # Create whisper-specific model directory
    whisper_model_dir = os.path.join(MODEL_DIR, "whisper_models")
    os.makedirs(whisper_model_dir, exist_ok=True)

    if WHISPER_LANGUAGE == "zh":
        model_name = "Huan69/Belle-whisper-large-v3-zh-punct-fasterwhisper"
    else:
        model_name = load_key("whisper.model")
    
    rprint(f"[green]📥 Loading WHISPER model:[/green] {model_name} (will use local cache if available) ...")

    vad_options = {"vad_onset": 0.500, "vad_offset": 0.363}
    asr_options = {
        "temperatures": [0],
        "initial_prompt": "",
    }
    whisper_language = None if "auto" in WHISPER_LANGUAGE else WHISPER_LANGUAGE
    rprint(
        "[bold yellow] You can ignore warning of `Model was trained with torch ...`[/bold yellow]"
    )
    model = whisperx.load_model(
        model_name,
        device,
        compute_type=compute_type,
        language=whisper_language,
        vad_options=vad_options,
        asr_options=asr_options,
        download_root=whisper_model_dir,
    )

    def load_audio_segment(audio_file, start, end):
        audio, _ = librosa.load(
            audio_file, sr=None, offset=start, duration=end - start, mono=False
        )
        return audio

    audio_segment = load_audio_segment(audio_file, start, end)

    # -------------------------
    # 1. transcribe raw audio
    # -------------------------
    transcribe_start_time = time.time()
    rprint(
        "[bold green]Note: You will see Progress if working correctly ↓[/bold green]"
    )
    result = model.transcribe(
        audio_segment, batch_size=batch_size, print_progress=True
    )
    transcribe_time = time.time() - transcribe_start_time
    rprint(f"[cyan]⏱️ time transcribe:[/cyan] {transcribe_time:.2f}s")

    # Free GPU resources
    del model
    torch.cuda.empty_cache()

    # Save language
    update_key("whisper.detected_language", result["language"])
    if result["language"] == "zh" and WHISPER_LANGUAGE != "zh":
        raise ValueError(
            "Please specify the transcription language as zh and try again!"
        )

    # -------------------------
    # 2. align by vocal audio
    # -------------------------
    align_start_time = time.time()
    # Align timestamps using vocal audio
    # Create alignment-specific model directory
    alignment_model_dir = os.path.join(MODEL_DIR, "alignment_models")
    os.makedirs(alignment_model_dir, exist_ok=True)
    
    # Get alignment model from config or use default
    try:
        # Try to get language-specific model from config
        align_model_name = ALIGNMENT_MODEL_MAP.get(result['language'])
    except (KeyError, TypeError):
        # Fallback to default if language not found in config
        align_model_name = None
    
    model_a, metadata = whisperx.load_align_model(
        language_code=result["language"], 
        device=device,
        model_name=align_model_name,
        model_dir=alignment_model_dir
    )
    result = whisperx.align(
        result["segments"],
        model_a,
        metadata,
        audio_segment,
        device,
        return_char_alignments=False,
    )
    align_time = time.time() - align_start_time
    rprint(f"[cyan]⏱️ time align:[/cyan] {align_time:.2f}s")

    # Free GPU resources again
    torch.cuda.empty_cache()
    del model_a

    # Adjust timestamps
    for segment in result["segments"]:
        segment["start"] += start
        segment["end"] += start
        for word in segment["words"]:
            if "start" in word:
                word["start"] += start
            if "end" in word:
                word["end"] += start
    return result
