import os
import sys
import glob
from .utils import load_key


def find_input_files(save_path="input"):
    # Support both video and audio files
    allowed_formats = load_key("allowed_video_formats") + load_key(
        "allowed_audio_formats"
    )
    input_files = [
        file
        for file in glob.glob(save_path + "/*")
        if os.path.splitext(file)[1][1:].lower() in allowed_formats
    ]
    # change \\ to /, this happen on windows
    if sys.platform.startswith("win"):
        input_files = [file.replace("\\", "/") for file in input_files]
    input_files = [file for file in input_files if not file.startswith("input/input")]
    if len(input_files) != 1:
        raise ValueError(
            f"Number of input files found {len(input_files)} is not unique. Please check."
        )
    return input_files[0]
