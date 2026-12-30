"""Languages the family book can record, ask, and translate."""

# Saaras speech-to-text accepts these 23 codes. Odia is od-IN on REST and batch.
APP_LANGUAGES = {
    "as-IN",
    "bn-IN",
    "brx-IN",
    "doi-IN",
    "en-IN",
    "gu-IN",
    "hi-IN",
    "kn-IN",
    "kok-IN",
    "ks-IN",
    "mai-IN",
    "ml-IN",
    "mni-IN",
    "mr-IN",
    "ne-IN",
    "od-IN",
    "pa-IN",
    "sa-IN",
    "sat-IN",
    "sd-IN",
    "ta-IN",
    "te-IN",
    "ur-IN",
}


LANGUAGE_NAMES = {
    "as-IN": "Assamese",
    "bn-IN": "Bengali",
    "brx-IN": "Bodo",
    "doi-IN": "Dogri",
    "en-IN": "English",
    "gu-IN": "Gujarati",
    "hi-IN": "Hindi",
    "kn-IN": "Kannada",
    "kok-IN": "Konkani",
    "ks-IN": "Kashmiri",
    "mai-IN": "Maithili",
    "ml-IN": "Malayalam",
    "mni-IN": "Manipuri",
    "mr-IN": "Marathi",
    "ne-IN": "Nepali",
    "od-IN": "Odia",
    "pa-IN": "Punjabi",
    "sa-IN": "Sanskrit",
    "sat-IN": "Santali",
    "sd-IN": "Sindhi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "ur-IN": "Urdu",
}


def realtime_language_code(language_code: str) -> str:
    """Realtime Saaras uses or-IN for Odia. The rest of the app stores od-IN."""
    return "or-IN" if language_code == "od-IN" else language_code


def dictate_language_code(language_code: str) -> str:
    """Dictate uses or-IN for Odia. The rest of the app stores od-IN."""
    return "or-IN" if language_code == "od-IN" else language_code


# Sarvam Instant Voice Cloning accepts only these 12 languages.
VOICE_CLONE_LANGUAGES = {
    "as-IN",
    "bn-IN",
    "en-IN",
    "gu-IN",
    "hi-IN",
    "kn-IN",
    "ml-IN",
    "mr-IN",
    "od-IN",
    "pa-IN",
    "ta-IN",
    "te-IN",
}

# Sarvam transliteration covers every voice language except Assamese.
TRANSLITERATE_LANGUAGES = VOICE_CLONE_LANGUAGES - {"as-IN"}

# Unicode blocks of the native scripts.
_VOICE_SCRIPTS = (
    (0x0900, 0x097F, ("hi-IN", "mr-IN")),
    (0x0980, 0x09FF, ("bn-IN", "as-IN")),
    (0x0A00, 0x0A7F, ("pa-IN",)),
    (0x0A80, 0x0AFF, ("gu-IN",)),
    (0x0B00, 0x0B7F, ("od-IN",)),
    (0x0B80, 0x0BFF, ("ta-IN",)),
    (0x0C00, 0x0C7F, ("te-IN",)),
    (0x0C80, 0x0CFF, ("kn-IN",)),
    (0x0D00, 0x0D7F, ("ml-IN",)),
)


def script_languages(text: str) -> tuple[str, ...]:
    """Return the voice languages written in the text's main Indian script, or () for Latin text."""
    counts: dict[tuple[str, ...], int] = {}
    latin_words = 0
    for word in text.split():
        script = None
        for char in word:
            code = ord(char)
            # The danda marks are shared by several scripts.
            if code in (0x0964, 0x0965):
                continue
            script = next((langs for low, high, langs in _VOICE_SCRIPTS if low <= code <= high), None)
            if script:
                break
        if script:
            counts[script] = counts.get(script, 0) + 1
        elif any("a" <= char.lower() <= "z" for char in word):
            latin_words += 1
    if not counts:
        return ()
    script = max(counts, key=counts.get)
    # Mixed sentences often carry several English words, so a quarter in an Indian script is enough.
    if counts[script] * 3 < latin_words:
        return ()
    return script


def in_voice_script(text: str, language_code: str) -> bool:
    """Whether the text is written in the script this voice language is spoken from."""
    script = script_languages(text)
    return not script if language_code == "en-IN" else language_code in script


# One short sentence spoken in the cloned voice before the family accepts it.
VOICE_PREVIEW_LINES = {
    "as-IN": "নমস্কাৰ, মই সাজু আছোঁ।",
    "bn-IN": "নমস্কার, আমি প্রস্তুত।",
    "en-IN": "Hello, I am ready.",
    "gu-IN": "નમસ્તે, હું તૈયાર છું.",
    "hi-IN": "नमस्कार, मैं तैयार हूँ।",
    "kn-IN": "ನಮಸ್ಕಾರ, ನಾನು ಸಿದ್ಧ.",
    "ml-IN": "നമസ്കാരം, ഞാൻ തയ്യാറാണ്.",
    "mr-IN": "नमस्कार, मी तयार आहे.",
    "od-IN": "ନମସ୍କାର, ମୁଁ ପ୍ରସ୍ତୁତ ଅଛି।",
    "pa-IN": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, ਮੈਂ ਤਿਆਰ ਹਾਂ।",
    "ta-IN": "வணக்கம், நான் தயார்.",
    "te-IN": "నమస్కారం, నేను సిద్ధంగా ఉన్నాను.",
}
