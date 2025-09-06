import os
import re

import autocorrect_py as autocorrect
import pandas as pd
from rich.console import Console
from rich.panel import Panel
from common.utils.models import (
    _CLEANED_CHUNKS,
    _SPLIT_SUB,
    _OUTPUT_DIR,
    _SPLIT_BY_MEANING,
)

console = Console()

SUBTITLE_OUTPUT_CONFIGS = [
    ("src.srt", ["Source"]),
    ("trans.srt", ["Translation"]),
    ("src_trans.srt", ["Source", "Translation"]),
    ("trans_src.srt", ["Translation", "Source"]),
]


def convert_to_srt_format(start_time, end_time):
    """Convert time (in seconds) to the format: hours:minutes:seconds,milliseconds"""

    def seconds_to_hmsm(seconds):
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds = seconds % 60
        milliseconds = int(seconds * 1000) % 1000
        return f"{hours:02d}:{minutes:02d}:{int(seconds):02d},{milliseconds:03d}"

    start_srt = seconds_to_hmsm(start_time)
    end_srt = seconds_to_hmsm(end_time)
    return f"{start_srt} --> {end_srt}"


def remove_punctuation(text):
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^\w\s]", "", text)
    return text.strip()


def show_difference(str1, str2):
    """Show the difference positions between two strings"""
    min_len = min(len(str1), len(str2))
    diff_positions = []

    for i in range(min_len):
        if str1[i] != str2[i]:
            diff_positions.append(i)

    if len(str1) != len(str2):
        diff_positions.extend(range(min_len, max(len(str1), len(str2))))

    print("Difference positions:")
    print(f"Expected sentence: {str1}")
    print(f"Actual match: {str2}")
    print(
        "Position markers: "
        + "".join(
            "^" if i in diff_positions else " "
            for i in range(max(len(str1), len(str2)))
        )
    )
    print(f"Difference indices: {diff_positions}")


def get_sentence_timestamps(df_words, df_sentences):
    time_stamp_list = []

    # Build complete string and position mapping
    full_words_str = ""
    position_to_word_idx = {}

    for idx, word in enumerate(df_words["text"]):
        clean_word = remove_punctuation(word.lower())
        start_pos = len(full_words_str)
        full_words_str += clean_word
        for pos in range(start_pos, len(full_words_str)):
            position_to_word_idx[pos] = idx

    current_pos = 0
    for idx, sentence in df_sentences["Source"].items():
        clean_sentence = remove_punctuation(sentence.lower()).replace(" ", "")
        sentence_len = len(clean_sentence)

        match_found = False
        while current_pos <= len(full_words_str) - sentence_len:
            if (
                full_words_str[current_pos : current_pos + sentence_len]
                == clean_sentence
            ):
                start_word_idx = position_to_word_idx[current_pos]
                end_word_idx = position_to_word_idx[current_pos + sentence_len - 1]

                time_stamp_list.append(
                    (
                        float(df_words["start"][start_word_idx]),
                        float(df_words["end"][end_word_idx]),
                    )
                )

                current_pos += sentence_len
                match_found = True
                break
            current_pos += 1

        if not match_found:
            print(f"\n⚠️ Warning: No exact match found for sentence: {sentence}")
            show_difference(
                clean_sentence,
                full_words_str[current_pos : current_pos + len(clean_sentence)],
            )
            print("\nOriginal sentence:", df_sentences["Source"][idx])
            raise ValueError("❎ No match found for sentence.")

    return time_stamp_list


def align_timestamp(
    df_text,
    df_translate,
    subtitle_output_configs: list,
    output_dir: str,
    for_display: bool = True,
):
    """Align timestamps and add a new timestamp column to df_translate"""
    df_trans_time = df_translate.copy()

    # Assign an ID to each word in df_text['text'] and create a new DataFrame
    words = (
        df_text["text"]
        .str.split(expand=True)
        .stack()
        .reset_index(level=1, drop=True)
        .reset_index()
    )
    words.columns = ["id", "word"]
    words["id"] = words["id"].astype(int)

    # Process timestamps ⏰
    time_stamp_list = get_sentence_timestamps(df_text, df_translate)
    df_trans_time["timestamp"] = time_stamp_list
    df_trans_time["duration"] = df_trans_time["timestamp"].apply(lambda x: x[1] - x[0])

    # Remove gaps 🕳️
    for i in range(len(df_trans_time) - 1):
        delta_time = (
            df_trans_time.loc[i + 1, "timestamp"][0]
            - df_trans_time.loc[i, "timestamp"][1]
        )
        if 0 < delta_time < 1:
            df_trans_time.at[i, "timestamp"] = (
                df_trans_time.loc[i, "timestamp"][0],
                df_trans_time.loc[i + 1, "timestamp"][0],
            )

    # Convert start and end timestamps to SRT format
    df_trans_time["timestamp"] = df_trans_time["timestamp"].apply(
        lambda x: convert_to_srt_format(x[0], x[1])
    )

    # Polish subtitles: replace punctuation in Translation if for_display
    if for_display and "Translation" in df_trans_time.columns:
        df_trans_time["Translation"] = df_trans_time["Translation"].apply(
            lambda x: re.sub(r"[，。]", " ", x).strip()
        )

    # Output subtitles 📜
    def generate_subtitle_string(df, columns):
        return "".join(
            [
                f"{i + 1}\n{row['timestamp']}\n{row[columns[0]].strip()}\n{row[columns[1]].strip() if len(columns) > 1 else ''}\n\n"
                for i, row in df.iterrows()
            ]
        ).strip()

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        for filename, columns in subtitle_output_configs:
            subtitle_str = generate_subtitle_string(df_trans_time, columns)
            with open(os.path.join(output_dir, filename), "w", encoding="utf-8") as f:
                f.write(subtitle_str)

    return df_trans_time


# ✨ Beautify the translation
def clean_translation(x):
    if pd.isna(x):
        return ""
    cleaned = str(x).strip("。").strip("，")
    return autocorrect.format(cleaned)


def generate_src_only_subtitles():
    """Generate source-only subtitles when translation results are not available"""
    console.print("[yellow]⚠️ Generating source-only subtitles...[/yellow]")

    # Read source sentences from split_by_meaning file
    try:
        with open(_SPLIT_BY_MEANING, "r", encoding="utf-8") as file:
            sentences = [line.strip() for line in file.readlines() if line.strip()]

        # Create DataFrame with only Source column
        df_src_only = pd.DataFrame({"Source": sentences})

        # Read cleaned chunks for timestamp alignment
        df_text = pd.read_excel(_CLEANED_CHUNKS)
        df_text["text"] = df_text["text"].str.strip('"').str.strip()

        # Only generate src.srt
        src_only_configs = [("src.srt", ["Source"])]

        align_timestamp(df_text, df_src_only, src_only_configs, _OUTPUT_DIR)

        console.print(
            Panel(
                "[bold green]🎉📝 Untranslated subtitles generation completed! Please check in the `output` folder 👀[/bold green]"
            )
        )

        return True

    except FileNotFoundError as e:
        console.print(f"[red]❌ Error: Required file not found - {e}[/red]")
        console.print(
            "[yellow]Please make sure you have run step2 (split by meaning) first.[/yellow]"
        )
        return False
    except Exception as e:
        console.print(f"[red]❌ Error generating source-only subtitles: {e}[/red]")
        return False


def align_timestamp_main():
    # Check if translation files exist
    if not os.path.exists(_SPLIT_SUB):
        console.print(f"[yellow]⚠️ Translation file not found: {_SPLIT_SUB}[/yellow]")
        return generate_src_only_subtitles()

    try:
        df_text = pd.read_excel(_CLEANED_CHUNKS)
        df_text["text"] = df_text["text"].str.strip('"').str.strip()
        df_translate = pd.read_excel(_SPLIT_SUB)
        df_translate["Translation"] = df_translate["Translation"].apply(
            clean_translation
        )

        align_timestamp(df_text, df_translate, SUBTITLE_OUTPUT_CONFIGS, _OUTPUT_DIR)
        console.print(
            Panel(
                "[bold green]🎉📝 Subtitles generation completed! Please check in the `output` folder 👀[/bold green]"
            )
        )

    except Exception as e:
        console.print(f"[red]❌ Error processing translation files: {e}[/red]")
        console.print(
            "[yellow]Falling back to source-only subtitle generation...[/yellow]"
        )
        return generate_src_only_subtitles()


if __name__ == "__main__":
    align_timestamp_main()
