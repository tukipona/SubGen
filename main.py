import argparse
import sys
from typing import List
from rich.console import Console
from rich.prompt import Prompt, Confirm
from rich.table import Table

# Import all pipeline steps
from step1_asr import transcribe
from step2_1_split_nlp import split_by_spacy
from step2_2_split_meaning import split_sentences_by_meaning
from step3_1_summarize import get_summary
from step3_2_translate import translate_all
from step4_split_sub import split_for_sub_main
from step5_gen_sub import align_timestamp_main
from step6_cleanup import cleanup

# Import utilities
from common.utils.config_utils import load_key, update_key
from common.input_finder import find_input_files

console = Console()


class SubGenPipeline:
    """Main pipeline orchestrator for subtitle generation"""

    def __init__(self, interactive: bool = True):
        self.interactive = interactive
        self.config_keys = {
            "language": "whisper.language",
            "translate": "translate",
            "target_language": "target_language",
            "pause_before_translate": "pause_before_translate",
            "clean_up": "clean_up",
        }

    def display_welcome(self) -> None:
        """Display welcome message and pipeline overview"""
        console.print(
            "\n[bold blue]SubGen - Automatic Subtitle Generation Pipeline[/bold blue]"
        )
        console.print(
            "[dim]This tool will process your video/audio file to generate subtitles[/dim]"
        )

    def display_current_config(self) -> None:
        """Display current configuration settings"""
        try:
            # Always show basic settings
            current_config = {
                "Source Language": load_key(self.config_keys["language"]),
                "Translation Enabled": load_key(self.config_keys["translate"]),
            }
            
            # Only show translation-related settings if translation is enabled
            translate_enabled = load_key(self.config_keys["translate"])
            if translate_enabled:
                current_config.update({
                    "Target Language": load_key(self.config_keys["target_language"]),
                    "Pause Before Translation": load_key(
                        self.config_keys["pause_before_translate"]
                    ),
                })

            table = Table(
                title="Current Configuration",
                show_header=True,
                header_style="bold magenta",
            )
            table.add_column("Setting", style="cyan", no_wrap=True)
            table.add_column("Value", style="green")

            for setting, value in current_config.items():
                table.add_row(setting, str(value))

            console.print(table)

        except Exception as e:
            console.print(f"[red]Error reading configuration: {e}[/red]")

    def get_supported_languages(self) -> List[str]:
        """Get list of supported languages from config"""
        try:
            alignment_models = load_key("alignment_model_map")
            return list(alignment_models.keys())
        except Exception:
            # Fallback to common languages
            return ["en", "zh", "es", "fr", "de", "it", "ru", "ja"]

    def configure_interactive(self) -> bool:
        """Interactive configuration setup"""
        console.print("\n[bold yellow]Configuration Setup[/bold yellow]")

        try:
            # Check if input file exists
            input_file = find_input_files()
            console.print(f"[green]✓ Input file found: {input_file}[/green]")
        except Exception as e:
            console.print(f"[red]✗ No input file found: {e}[/red]")
            console.print(
                "[yellow]Please place your video/audio file in the 'input' directory[/yellow]"
            )
            return False

        # Display current configuration
        self.display_current_config()

        # Ask if user wants to modify configuration
        if not Confirm.ask(
            "\nWould you like to modify the configuration?", default=False
        ):
            return True

        # Configure source language
        supported_langs = self.get_supported_languages()
        console.print(f"\nSupported languages: {', '.join(supported_langs)}")

        current_lang = load_key(self.config_keys["language"])
        new_lang = Prompt.ask(
            "Source language",
            choices=supported_langs,
            default=current_lang,
        )

        if new_lang != current_lang:
            update_key(self.config_keys["language"], new_lang)
            console.print(f"[green]✓ Updated source language to: {new_lang}[/green]")

        # Configure translation
        current_translate = load_key(self.config_keys["translate"])
        enable_translation = Confirm.ask(
            "Enable translation?",
            default=current_translate,
        )

        if enable_translation != current_translate:
            update_key(self.config_keys["translate"], enable_translation)
            console.print(
                f"[green]✓ Updated translation setting to: {enable_translation}[/green]"
            )

        # Configure target language if translation is enabled
        if enable_translation:
            current_target = load_key(self.config_keys["target_language"])
            target_language = Prompt.ask(
                "Target language for translation",
                default=current_target,
            )

            if target_language != current_target:
                update_key(self.config_keys["target_language"], target_language)
                console.print(
                    f"[green]✓ Updated target language to: {target_language}[/green]"
                )

            # Configure pause before translation
            current_pause = load_key(self.config_keys["pause_before_translate"])
            pause_before_translate = Confirm.ask(
                "Pause before translation for manual terminology review?",
                default=current_pause,
            )

            if pause_before_translate != current_pause:
                update_key(
                    self.config_keys["pause_before_translate"], pause_before_translate
                )
                console.print(
                    f"[green]✓ Updated pause setting to: {pause_before_translate}[/green]"
                )

        console.print("\n[green]✓ Configuration updated successfully![/green]")
        return True

    def run_step(self, step_name: str, step_function, step_description: str) -> bool:
        """Execute a single pipeline step with simplified output"""
        console.print(f"\n[bold cyan]{step_name}[/bold cyan]")

        try:
            step_function()
            return True

        except Exception as e:
            console.print(f"[red]Error in {step_name}: {str(e)}[/red]")
            return False

    def handle_translation_pause(self) -> bool:
        """Handle pause before translation for manual terminology review"""
        if not load_key("translate"):
            return True

        if load_key("pause_before_translate"):
            console.print("\n[bold yellow]Translation Pause Point[/bold yellow]")
            console.print(
                "[cyan]The system has extracted terminology and is ready for translation.\n"
                "You can now review and manually adjust the terminology in: output/log/terminology.json[/cyan]"
            )

            if self.interactive:
                console.print("\n[dim]Press Enter to continue...[/dim]")
                input()

        return True

    def run_pipeline(self) -> bool:
        """Execute the complete subtitle generation pipeline"""
        # Core steps that always run
        core_steps = [
            ("Audio Speech Recognition", transcribe),
            ("NLP Text Splitting", split_by_spacy),
            ("Semantic Text Splitting", split_sentences_by_meaning),
        ]

        # Execute core steps
        for step_name, step_func in core_steps:
            if not self.run_step(step_name, step_func, ""):
                return False

        # Check if translation is enabled
        translate_enabled = load_key("translate")
        
        if translate_enabled:
            # Translation workflow: 3.1 → 3.2 → pause → 4 → 5
            translation_steps = [
                ("Content Summarization", get_summary),
                ("Text Translation", translate_all),
            ]
            
            # Execute translation preparation steps
            for step_name, step_func in translation_steps:
                if not self.run_step(step_name, step_func, ""):
                    return False
            
            # Handle translation pause point
            if not self.handle_translation_pause():
                return False
            
            # Execute subtitle alignment and generation for translation
            final_steps = [
                ("Subtitle Alignment", split_for_sub_main),
                ("Subtitle Generation", align_timestamp_main),
            ]
        else:
            # Non-translation workflow: directly to subtitle generation (step 5)
            console.print("\n[yellow]Translation disabled - skipping summarization, translation, and subtitle alignment steps[/yellow]")
            final_steps = [
                ("Subtitle Generation", align_timestamp_main),
            ]

        # Execute final steps
        for step_name, step_func in final_steps:
            if not self.run_step(step_name, step_func, ""):
                return False

        return True

    def handle_cleanup_prompt(self) -> None:
        """Handle cleanup decision based on mode and configuration"""
        if self.interactive:
            # Interactive mode: ask user regardless of config
            console.print("\n[bold yellow]Cleanup Options[/bold yellow]")
            console.print(
                "[cyan]Output files are currently in the 'output' directory.\n"
                "Cleanup will organize files and move them to the 'archive' directory.[/cyan]"
            )

            if Confirm.ask(
                "Would you like to organize and move files to archive now?",
                default=False,
            ):
                self._perform_cleanup()
            else:
                console.print(
                    "[yellow]Files remain in 'output' directory. You can run step6_cleanup.py manually later if needed.[/yellow]"
                )
        else:
            # Non-interactive mode: use config setting
            if load_key(self.config_keys["clean_up"]):
                console.print(
                    "\n[cyan]Organizing files and moving to archive as configured...[/cyan]"
                )
                self._perform_cleanup()
            else:
                console.print(
                    "\n[yellow]Cleanup disabled in configuration. "
                    "Files remain in 'output' directory. Run step6_cleanup.py manually if needed.[/yellow]"
                )

    def _perform_cleanup(self) -> None:
        """Perform the actual cleanup operation"""
        try:
            cleanup()
            console.print(
                "[green]✓ Files organized and moved to archive directory successfully![/green]"
            )
        except Exception as e:
            console.print(f"[red]Error during cleanup: {e}[/red]")

    def display_completion_summary(self) -> None:
        """Display pipeline completion summary"""
        console.print("\n[bold green]✓ Pipeline completed successfully![/bold green]")
        console.print("[cyan]Check output files in the 'output' directory[/cyan]")


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="SubGen - Automatic Subtitle Generation Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python main.py                    # Run in interactive mode\n"
            "  python main.py --no-interactive   # Run with existing config.yaml settings"
        ),
    )

    parser.add_argument(
        "-n",
        "--no-interactive",
        action="store_true",
        help="Run in non-interactive mode using existing config.yaml settings",
    )

    return parser.parse_args()


def main():
    """Main entry point for the subtitle generation pipeline"""
    args = parse_arguments()
    interactive_mode = not args.no_interactive

    # Initialize pipeline
    pipeline = SubGenPipeline(interactive=interactive_mode)

    try:
        # Display welcome message
        if interactive_mode:
            pipeline.display_welcome()

        # Configure pipeline
        if interactive_mode:
            if not pipeline.configure_interactive():
                console.print("[red]Configuration failed. Exiting.[/red]")
                return 1
        else:
            console.print(
                "[cyan]Running in non-interactive mode with existing configuration[/cyan]"
            )
            pipeline.display_current_config()

            # Verify input file exists
            try:
                input_file = find_input_files()
                console.print(f"[green]✓ Input file found: {input_file}[/green]")
            except Exception as e:
                console.print(f"[red]✗ No input file found: {e}[/red]")
                return 1

        # Run the complete pipeline
        console.print("\n[bold blue]Starting Pipeline Execution[/bold blue]")
        success = pipeline.run_pipeline()

        if success:
            pipeline.display_completion_summary()
            pipeline.handle_cleanup_prompt()
            return 0
        else:
            console.print("\n[red]Pipeline execution failed or was interrupted[/red]")
            return 1

    except KeyboardInterrupt:
        console.print("\n[yellow]Pipeline execution interrupted by user[/yellow]")
        return 1
    except Exception as e:
        console.print(f"\n[red]Unexpected error: {str(e)}[/red]")
        return 1


if __name__ == "__main__":
    sys.exit(main())
