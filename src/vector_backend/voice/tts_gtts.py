from gtts import gTTS
from io import BytesIO
import re

def detect_language(text: str) -> str:
    """
    Simple language detection for English and Greek.
    Returns 'el' for Greek, 'en' for English.
    """
    # Count Greek characters (including accented ones)
    greek_chars = len(re.findall(r'[α-ωΑ-Ωάέήίόύώΐΰ]', text))
    # Count Latin characters
    latin_chars = len(re.findall(r'[a-zA-Z]', text))

    # If more Greek characters than Latin, assume Greek
    if greek_chars > latin_chars:
        return 'el'
    else:
        return 'en'

def synthesize(text: str, lang: str = None) -> bytes:
    """
    Return MP3 bytes for the given text.

    Args:
        text: The text to synthesize
        lang: Language code ('en' for English, 'el' for Greek).
              If None, will auto-detect based on text content.

    Returns:
        bytes: MP3 audio data
    """
    if not text.strip():
        raise ValueError("Empty text")

    # Auto-detect language if not specified
    if lang is None:
        lang = detect_language(text)

    # Validate language code
    if lang not in ['en', 'el']:
        raise ValueError(f"Unsupported language: {lang}. Use 'en' or 'el'")

    mp3_fp = BytesIO()
    tts = gTTS(text=text, lang=lang)
    tts.write_to_fp(mp3_fp)
    return mp3_fp.getvalue()