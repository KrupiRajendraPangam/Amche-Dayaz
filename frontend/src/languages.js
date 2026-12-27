/**
 * The 23 languages Saaras can hear: 22 Indian languages and English.
 * Native names are shown on the landing cards.
 */
export const LANGUAGES = [
  { code: 'kok-IN', id: 'kok', native: 'कोंकणी', english: 'Konkani' },
  { code: 'mr-IN', id: 'mr', native: 'मराठी', english: 'Marathi' },
  { code: 'hi-IN', id: 'hi', native: 'हिन्दी', english: 'Hindi' },
  { code: 'en-IN', id: 'en', native: 'English', english: 'English' },
  { code: 'bn-IN', id: 'bn', native: 'বাংলা', english: 'Bengali' },
  { code: 'ta-IN', id: 'ta', native: 'தமிழ்', english: 'Tamil' },
  { code: 'te-IN', id: 'te', native: 'తెలుగు', english: 'Telugu' },
  { code: 'kn-IN', id: 'kn', native: 'ಕನ್ನಡ', english: 'Kannada' },
  { code: 'ml-IN', id: 'ml', native: 'മലയാളം', english: 'Malayalam' },
  { code: 'gu-IN', id: 'gu', native: 'ગુજરાતી', english: 'Gujarati' },
  { code: 'pa-IN', id: 'pa', native: 'ਪੰਜਾਬੀ', english: 'Punjabi' },
  { code: 'od-IN', id: 'od', native: 'ଓଡ଼ିଆ', english: 'Odia' },
  { code: 'as-IN', id: 'as', native: 'অসমীয়া', english: 'Assamese' },
  { code: 'ur-IN', id: 'ur', native: 'اردو', english: 'Urdu' },
  { code: 'ne-IN', id: 'ne', native: 'नेपाली', english: 'Nepali' },
  { code: 'ks-IN', id: 'ks', native: 'کٲشُر', english: 'Kashmiri' },
  { code: 'sd-IN', id: 'sd', native: 'سنڌي', english: 'Sindhi' },
  { code: 'sa-IN', id: 'sa', native: 'संस्कृतम्', english: 'Sanskrit' },
  { code: 'sat-IN', id: 'sat', native: 'ᱥᱟᱱᱛᱟᱲᱤ', english: 'Santali' },
  { code: 'mni-IN', id: 'mni', native: 'ꯃꯤꯇꯩꯂꯣꯟ', english: 'Manipuri' },
  { code: 'brx-IN', id: 'brx', native: 'बड़ो', english: 'Bodo' },
  { code: 'mai-IN', id: 'mai', native: 'मैथिली', english: 'Maithili' },
  { code: 'doi-IN', id: 'doi', native: 'डोगरी', english: 'Dogri' },
]

export const LANGUAGE_STORE = 'aamche-dayaz-language'

export function languageByCode(code) {
  return LANGUAGES.find((language) => language.code === code) || LANGUAGES[0]
}

export function readSavedLanguage() {
  try {
    const saved = window.localStorage?.getItem(LANGUAGE_STORE)
    return LANGUAGES.some((language) => language.code === saved) ? saved : ''
  } catch {
    return ''
  }
}

export function saveLanguage(code) {
  try {
    window.localStorage?.setItem(LANGUAGE_STORE, code)
  } catch {
    // The choice still works for this visit if the browser cannot store it.
  }
}
