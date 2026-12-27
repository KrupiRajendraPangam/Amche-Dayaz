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


def realtime_language_code(language_code: str) -> str:
    """Realtime Saaras uses or-IN for Odia. The rest of the app stores od-IN."""
    return "or-IN" if language_code == "od-IN" else language_code


def dictate_language_code(language_code: str) -> str:
    """Dictate uses or-IN for Odia. The rest of the app stores od-IN."""
    return "or-IN" if language_code == "od-IN" else language_code
