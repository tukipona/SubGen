# ------------------------------------------
# 定义中间产出文件
# ------------------------------------------

_CLEANED_CHUNKS = "output/log/cleaned_chunks.xlsx"
_SPLIT_BY_NLP = "output/log/split_by_nlp.txt"
_SPLIT_BY_MEANING = "output/log/split_by_meaning.txt"
_TERMINOLOGY = "output/log/terminology.json"
_TRANSLATION = "output/log/translation_results.xlsx"
_SPLIT_SUB = "output/log/translation_results_for_subtitles.xlsx"


# ------------------------------------------
# 定义音频文件
# ------------------------------------------
_OUTPUT_DIR = "output"
_AUDIO_DIR = "output/audio"
_RAW_AUDIO_FILE = "output/audio/raw.wav"

# ------------------------------------------
# 导出
# ------------------------------------------

__all__ = [
    "_CLEANED_CHUNKS",
    "_SPLIT_BY_NLP",
    "_SPLIT_BY_MEANING",
    "_TERMINOLOGY",
    "_TRANSLATION",
    "_SPLIT_SUB",
    "_OUTPUT_DIR",
    "_AUDIO_DIR",
    "_RAW_AUDIO_FILE"
]
