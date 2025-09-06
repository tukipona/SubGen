from common.utils import check_file_exists
from common.asr_backend.audio_preprocess import (
    process_transcription,
    convert_input_to_audio,
    split_audio,
    save_results,
)
from common.input_finder import find_input_files
from common.utils.models import _RAW_AUDIO_FILE, _CLEANED_CHUNKS


@check_file_exists(_CLEANED_CHUNKS)
def transcribe():
    # 1. Get input file (video or audio) and convert to audio
    input_file = find_input_files()
    convert_input_to_audio(input_file)

    # 3. Extract audio
    segments = split_audio(_RAW_AUDIO_FILE)

    # 4. Transcribe audio by clips
    all_results = []
    from common.asr_backend.whisperX import transcribe_audio as ts

    for start, end in segments:
        result = ts(_RAW_AUDIO_FILE, start, end)
        all_results.append(result)

    # 5. Combine results
    combined_result = {"segments": []}
    for result in all_results:
        combined_result["segments"].extend(result["segments"])

    # 6. Process df
    df = process_transcription(combined_result)
    save_results(df)


if __name__ == "__main__":
    transcribe()
