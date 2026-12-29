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
