import os
import glob
from common.input_finder import find_input_files
import shutil


def cleanup(archive_dir="archive"):
    # Get input file name (video or audio)
    input_file = find_input_files()
    input_name = input_file.split("/")[1]
    input_name = os.path.splitext(input_name)[0]
    input_name = sanitize_filename(input_name)

    # Create required folders
    os.makedirs(archive_dir, exist_ok=True)
    input_archive_dir = os.path.join(archive_dir, input_name)
    log_dir = os.path.join(input_archive_dir, "log")
    gpt_log_dir = os.path.join(input_archive_dir, "gpt_log")
    os.makedirs(log_dir, exist_ok=True)
    os.makedirs(gpt_log_dir, exist_ok=True)

    # Move input file to archive
    for file in glob.glob("input/*"):
        move_file(file, input_archive_dir)

    # Move non-log files from output
    for file in glob.glob("output/*"):
        if not file.endswith(("log", "gpt_log")):
            move_file(file, input_archive_dir)

    # Move log files
    for file in glob.glob("output/log/*"):
        move_file(file, log_dir)

    # Move gpt_log files
    for file in glob.glob("output/gpt_log/*"):
        move_file(file, gpt_log_dir)

    # Delete empty output directories
    try:
        os.rmdir("output/log")
        os.rmdir("output/gpt_log")
    except OSError:
        pass  # Ignore errors when deleting directories


def move_file(src, dst):
    try:
        # Get the source file name
        src_filename = os.path.basename(src)
        # Use os.path.join to ensure correct path and include file name
        dst = os.path.join(dst, sanitize_filename(src_filename))

        if os.path.exists(dst):
            if os.path.isdir(dst):
                # If destination is a folder, try to delete its contents
                shutil.rmtree(dst, ignore_errors=True)
            else:
                # If destination is a file, try to delete it
                os.remove(dst)

        shutil.move(src, dst, copy_function=shutil.copy2)
        print(f"✅ Moved: {src} -> {dst}")
    except PermissionError:
        print(f"⚠️ Permission error: Cannot delete {dst}, attempting to overwrite")
        try:
            shutil.copy2(src, dst)
            os.remove(src)
            print(f"✅ Copied and deleted source file: {src} -> {dst}")
        except Exception as e:
            print(f"❌ Move failed: {src} -> {dst}")
            print(f"Error message: {str(e)}")
    except Exception as e:
        print(f"❌ Move failed: {src} -> {dst}")
        print(f"Error message: {str(e)}")


def sanitize_filename(filename):
    # Remove or replace disallowed characters
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, "_")
    return filename


if __name__ == "__main__":
    cleanup()
