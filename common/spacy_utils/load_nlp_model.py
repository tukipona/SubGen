import os
import spacy
import requests
import tempfile
from tqdm import tqdm
from ..utils import rprint, load_key, except_handler

SPACY_MODEL_MAP = load_key("spacy_model_map")
MODEL_DIR = load_key("model_dir")
SPLIT_BY_COMMA_FILE = "output/log/split_by_comma.txt"
SPLIT_BY_CONNECTOR_FILE = "output/log/split_by_connector.txt"
SPLIT_BY_MARK_FILE = "output/log/split_by_mark.txt"


def ask_user_confirmation(message):
    """Ask user for confirmation with y/n prompt."""
    while True:
        try:
            response = input(f"{message} (y/n): ").strip().lower()
            if response in ["y", "yes"]:
                return True
            elif response in ["n", "no"]:
                return False
            else:
                print("Please enter 'y' or 'n'")
        except (EOFError, KeyboardInterrupt):
            print("\nOperation cancelled by user.")
            return False


def get_latest_spacy_model_url(model_name):
    """Get the latest spaCy model download URL from compatibility API.

    Args:
        model_name: Name of the spaCy model (e.g., 'en_core_web_sm')

    Returns:
        tuple: (download_url, latest_version) or (None, None) if not found
    """
    try:
        compatibility_url = "https://raw.githubusercontent.com/explosion/spacy-models/master/compatibility.json"
        rprint(f"[cyan]🔍 Fetching latest version info for {model_name}...[/cyan]")

        response = requests.get(compatibility_url, timeout=10)
        response.raise_for_status()
        compatibility_data = response.json()

        # Find the latest model version across all spaCy versions
        latest_model_version = None
        latest_spacy_version = None

        # Sort spaCy versions in descending order to check latest first
        spacy_data = compatibility_data.get("spacy", {})
        spacy_versions = sorted(
            spacy_data.keys(),
            key=lambda v: v.replace("dev", "999")
            .replace("rc", "888")
            .replace("a", "777"),
            reverse=True,
        )

        for spacy_version in spacy_versions:
            # Skip development/alpha/rc versions for stability
            if any(x in spacy_version for x in ["dev", "a", "rc"]):
                continue

            models = spacy_data.get(spacy_version, {})
            if model_name in models:
                model_versions = models[model_name]
                if model_versions:
                    # Get the latest model version for this spaCy version
                    current_model_version = sorted(
                        model_versions,
                        key=lambda v: [int(x) for x in v.split(".")],
                        reverse=True,
                    )[0]

                    # Compare with previous best
                    if latest_model_version is None or [
                        int(x) for x in current_model_version.split(".")
                    ] > [int(x) for x in latest_model_version.split(".")]:
                        latest_model_version = current_model_version
                        latest_spacy_version = spacy_version

        if latest_model_version:
            # Construct download URL for tar.gz format
            download_url = f"https://github.com/explosion/spacy-models/releases/download/{model_name}-{latest_model_version}/{model_name}-{latest_model_version}.tar.gz"

            rprint(
                f"[green]✅ Found latest version: {latest_model_version} (compatible with spaCy {latest_spacy_version})[/green]"
            )
            return download_url, latest_model_version
        else:
            rprint(
                f"[red]❌ Model {model_name} not found in spaCy compatibility data[/red]"
            )
            return None, None

    except Exception as e:
        rprint(f"[red]❌ Failed to get model info: {e}[/red]")
        return None, None


def ensure_spacy_model(model_name, target_dir):
    """Ensure spaCy model is available, download if necessary."""
    model_path = os.path.join(target_dir, model_name)

    # 获取最新版本信息
    url_version = get_latest_spacy_model_url(model_name)

    if not url_version or not url_version[0]:
        rprint(f"[yellow]⚠️ Could not check for updates for model {model_name}[/yellow]")
        if os.path.exists(model_path):
            local_version = get_local_model_version(model_path)
            version_info = f" (version: {local_version})" if local_version else ""
            rprint(f"[green]✅ Using existing local model{version_info}[/green]")
            return True
        else:
            rprint(
                "[red]❌ No local model found and cannot download due to network issues[/red]"
            )
            return False

    url, latest_version = url_version

    # 检查是否需要更新
    needs_update, reason = check_model_needs_update(model_path, latest_version)

    if not needs_update:
        rprint(f"[green]✅ {reason}[/green]")
        return True

    # 需要更新时询问用户
    rprint(f"[cyan]📦 {reason}[/cyan]")

    # 如果是首次下载，自动进行
    if not os.path.exists(model_path):
        rprint(f"[cyan]📦 Downloading {model_name} from GitHub...[/cyan]")
    else:
        # 如果是更新，询问用户确认
        update_message = (
            f"[yellow]New version available for {model_name}: {reason}[/yellow]\n"
            f"Do you want to download the update? This may take a few minutes."
        )
        rprint(update_message)

        if not ask_user_confirmation("Proceed with update?"):
            local_version = get_local_model_version(model_path)
            version_info = f" (version: {local_version})" if local_version else ""
            rprint(
                f"[yellow]⏭️ Skipping update, using existing model{version_info}[/yellow]"
            )
            return True

        rprint(f"[cyan]📦 Downloading updated {model_name} from GitHub...[/cyan]")

    try:
        return download_and_extract_tarball(url, model_name, model_path, latest_version)
    except Exception as e:
        rprint(f"[red]❌ Failed to download model {model_name}: {e}[/red]")
        if os.path.exists(model_path):
            local_version = get_local_model_version(model_path)
            version_info = f" (version: {local_version})" if local_version else ""
            rprint(
                f"[yellow]⚠️ Download failed, using existing local model{version_info}[/yellow]"
            )
            return True
        return False


def download_and_extract_tarball(url, model_name, model_path, version):
    """Download and extract model tarball."""
    with tempfile.TemporaryDirectory() as temp_dir:
        tar_path = os.path.join(temp_dir, f"{model_name}.tar.gz")

        # Download with progress bar
        response = requests.get(url, stream=True)
        response.raise_for_status()

        total_size = int(response.headers.get("content-length", 0))

        with open(tar_path, "wb") as f:
            with tqdm(
                total=total_size, unit="B", unit_scale=True, desc="📥 Downloading"
            ) as pbar:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        pbar.update(len(chunk))

        rprint("[green]✅ Download completed![/green]")

        # Extract tarball
        import tarfile

        with tarfile.open(tar_path, "r:gz") as tar_ref:
            extract_path = os.path.join(temp_dir, "extracted")
            tar_ref.extractall(extract_path)

            return extract_model_from_package(
                extract_path, model_name, model_path, version
            )


def extract_model_from_package(extract_path, model_name, model_path, version):
    """Extract spaCy model from downloaded package."""
    rprint("[cyan]📁 Extracting model from package...[/cyan]")

    # spaCy packages always follow this structure: model_name-version/model_name/model_name-version/
    source_dir = os.path.join(
        extract_path,
        f"{model_name}-{version}",
        model_name,
        f"{model_name}-{version}",
    )

    # Verify it contains required model files
    if not (
        os.path.exists(source_dir)
        and os.path.exists(os.path.join(source_dir, "config.cfg"))
        and os.path.exists(os.path.join(source_dir, "meta.json"))
    ):
        rprint(
            f"[red]❌ Model directory not found at expected path: {os.path.relpath(source_dir, extract_path)}[/red]"
        )
        rprint(f"[yellow]Available items: {os.listdir(extract_path)}[/yellow]")
        return False

    rprint(
        f"[cyan]📁 Found model at: {os.path.relpath(source_dir, extract_path)}[/cyan]"
    )

    import shutil

    # Move model to final location
    if os.path.exists(model_path):
        rprint("[cyan]🔄 Replacing existing model...[/cyan]")
        shutil.rmtree(model_path)

    shutil.move(source_dir, model_path)
    rprint(f"[green]✅ Model {model_name} successfully extracted[/green]")
    return True


# ------------
# Model loading and initialization
# ------------


def get_spacy_model(language: str):
    """Get spaCy model name for given language."""
    model = SPACY_MODEL_MAP.get(language.lower(), "en_core_web_md")
    if language not in SPACY_MODEL_MAP:
        rprint(
            f"[yellow]Spacy model does not support '{language}', using en_core_web_md model as fallback...[/yellow]"
        )
    return model


@except_handler("Failed to load NLP Spacy model")
def init_nlp():
    """Initialize and load spaCy NLP model."""
    language = load_key("whisper.detected_language")
    model_name = get_spacy_model(language)

    spacy_model_dir = os.path.join(MODEL_DIR, "spacy_models")
    os.makedirs(spacy_model_dir, exist_ok=True)

    rprint(f"[blue]⏳ Loading NLP Spacy model: <{model_name}> ...[/blue]")

    local_model_path = os.path.join(spacy_model_dir, model_name)

    # 首先检查模型并处理更新
    if not ensure_spacy_model(model_name, spacy_model_dir):
        raise RuntimeError(
            f"Failed to ensure spaCy model '{model_name}'. Please check your network connection."
        )

    # 然后加载本地模型
    try:
        rprint(f"[green]📥 Loading local Spacy model:[/green] {local_model_path}")
        nlp = spacy.load(local_model_path)
    except Exception as e:
        raise RuntimeError(f"Failed to load spaCy model from {local_model_path}: {e}")

    rprint("[green]✅ NLP Spacy model loaded successfully![/green]")
    return nlp


def compare_versions(version1, version2):
    def version_to_tuple(v):
        try:
            return tuple(map(int, v.split(".")))
        except Exception:
            import re

            numbers = re.findall(r"\d+", v)
            return tuple(map(int, numbers)) if numbers else (0,)

    v1_tuple = version_to_tuple(version1)
    v2_tuple = version_to_tuple(version2)

    if v1_tuple < v2_tuple:
        return -1
    elif v1_tuple > v2_tuple:
        return 1
    else:
        return 0


def get_local_model_version(model_path):
    """Get version of locally installed model."""
    try:
        meta_file = os.path.join(model_path, "meta.json")
        if os.path.exists(meta_file):
            import json

            with open(meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)
                return meta.get("version")
        return None
    except Exception:
        return None


def check_model_needs_update(model_path, latest_version):
    """Check if model needs update."""
    if not os.path.exists(model_path):
        return True, "Model not found locally"

    local_version = get_local_model_version(model_path)
    if not local_version:
        return True, "Local version unknown"

    if not latest_version:
        return False, "Latest version unknown"

    comparison = compare_versions(latest_version, local_version)
    if comparison > 0:
        return True, f"Update available: {local_version} -> {latest_version}"
    elif comparison == 0:
        return False, f"Already latest version: {local_version}"
    else:
        return False, f"Local version newer: {local_version} > {latest_version}"
