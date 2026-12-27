import subprocess, re
from pathlib import Path

MODEL_PATH = Path.home() / ".whispercpp" / "ggml-base-q8_0.bin"

ANSI = re.compile(r"\x1b\[[0-9;]*m")          # colour codes
TIME = re.compile(r"^\[\d{2}:\d{2}:\d{2}\.\d{3} --> .*?\]\s*")

def transcribe(file_path: str, lang: str = "auto") -> str:
    """Transcribe an audio file with whisper-cli.

    Args:
        file_path: Audio file in a format that whisper-cli can read.
        lang: Language code, or "auto" to detect it.

    Returns:
        The spoken text on one line, without timestamps or color codes.
    """
    cmd = [
        "whisper-cli",
        "-m", str(MODEL_PATH),
        "--language", lang,
        "--no-timestamps",          # suppress bracket block (but keep it just in case)
        "--print-colors", "false",  # request no colours (not reliable…)
        "--print-progress", "false",
        file_path,
    ]
    raw = subprocess.check_output(cmd, text=True)

    # 1. kill ANSI
    no_ansi = ANSI.sub("", raw)

    # 2. per-line: drop leading timestamp if still present
    clean_lines = []
    for line in no_ansi.splitlines():
        line = TIME.sub("", line).strip()
        if line:
            clean_lines.append(line)

    # 3. join everything into one sentence
    return " ".join(clean_lines).strip()
