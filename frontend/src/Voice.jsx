/**
 * Standalone voice conversations. This screen does not use the family book or Ask.
 */
import { useEffect, useRef, useState } from 'react'
import Recorder from './Recorder.jsx'
import NoticeDialog from './NoticeDialog.jsx'
import { apiFetch } from './family.js'
import { IconUpload } from './icons.jsx'

const VOICE_LANGUAGES = [
  { code: 'en-IN', label: 'English' },
  { code: 'hi-IN', label: 'Hindi' },
  { code: 'mr-IN', label: 'Marathi' },
  { code: 'bn-IN', label: 'Bengali' },
  { code: 'ta-IN', label: 'Tamil' },
  { code: 'te-IN', label: 'Telugu' },
  { code: 'kn-IN', label: 'Kannada' },
  { code: 'ml-IN', label: 'Malayalam' },
  { code: 'gu-IN', label: 'Gujarati' },
  { code: 'pa-IN', label: 'Punjabi' },
  { code: 'od-IN', label: 'Odia' },
  { code: 'as-IN', label: 'Assamese' },
]

const READ_ALOUD = {
  'as-IN':
    'নমস্কাৰ। মই আপোনাৰ সৈতে কথা পাতিবলৈ সাজু আছোঁ। অনুগ্ৰহ কৰি শুনক, মই নিজৰ মাতত এইখিনি পঢ়ি আছোঁ। মই স্পষ্টকৈ ক’ম আৰু খৰখেদা নকৰোঁ। মই ঘৰৰ কথা, মৰমৰ মানুহৰ কথা, আৰু এটা সাধাৰণ দিনৰ কথা ক’ম। ৰাতিপুৱা মই লাহে লাহে চাহ খাওঁ আৰু বাহিৰলৈ চাওঁ। তাৰ পাছত মই ৰান্ধোঁ, পৰিয়ালৰ কাৰোবাক ফোন কৰোঁ, আৰু সৰু থাকোঁতে ঘটা এটা কথা মনত পেলাওঁ। কিছুমান দিন ব্যস্ত, কিছুমান দিন শান্ত। মই হাঁহোঁ, প্ৰশ্ন কৰোঁ, আৰু নিজৰ ধৰণে উত্তৰ দিওঁ। যদি মই ৰৈ যাওঁ, সেয়া কেৱল মই ভাবি থকাৰ বাবে। শেষ হ’লে আপুনি শুনিব পাৰিব মোৰ মাত কেনেকুৱা।',
  'bn-IN':
    'নমস্কার। আমি আপনার সঙ্গে কথা বলতে প্রস্তুত। দয়া করে শুনুন, আমি নিজের গলায় এই কথাগুলো পড়ছি। আমি স্পষ্ট করে বলব এবং তাড়াহুড়ো করব না। আমি বাড়ির কথা, প্রিয় মানুষদের কথা, আর একটি সাধারণ দিনের কথা বলব। সকালে আমি ধীরে চা খাই এবং বাইরের দিকে তাকাই। তারপর রান্না করি, পরিবারের কাউকে ফোন করি, আর ছোটবেলার একটি গল্প মনে করি। কোনো দিন ব্যস্ত, কোনো দিন শান্ত। আমি হাসি, প্রশ্ন করি, আর নিজের মতো উত্তর দিই। যদি আমি থামি, সেটা শুধু ভাবছি বলে। শেষ হলে আপনি শুনতে পাবেন আমার গলা কেমন।',
  'en-IN':
    'Hello. I am ready to talk with you. Please listen while I read these lines in my own voice. I will speak clearly, and I will not hurry. I want you to hear how I sound when I talk about home, about the people I love, and about an ordinary day. In the morning I like a quiet start. I drink my tea slowly and I look out at the street. Later I cook, I call someone in the family, and I remember a story from when the children were small. Some days are busy, and some days are calm. I laugh, I ask questions, and I answer in my own way. If I pause, that is only because I am thinking. When I finish, you can hear how I sound.',
  'gu-IN':
    'નમસ્તે. હું તમારી સાથે વાત કરવા તૈયાર છું. કૃપા કરીને સાંભળો, હું મારા અવાજમાં આ વાત વાંચું છું. હું સ્પષ્ટ બોલીશ અને ઉતાવળ નહીં કરું. હું ઘરની વાત, વહાલા લોકોની વાત, અને એક સામાન્ય દિવસની વાત કરીશ. સવારે હું ધીમે ચા પીઉં છું અને બહાર જોઉં છું. પછી હું રસોઈ કરું છું, પરિવારમાં કોઈને ફોન કરું છું, અને બાળકો નાના હતા ત્યારની એક વાત યાદ કરું છું. કોઈ દિવસ વ્યસ્ત હોય છે, કોઈ દિવસ શાંત. હું હસું છું, સવાલ પૂછું છું, અને મારી રીતે જવાબ આપું છું. જો હું અટકું, તો એટલું જ કે હું વિચારું છું. પૂરું થાય ત્યારે તમે સાંભળી શકશો કે મારો અવાજ કેવો છે.',
  'hi-IN':
    'नमस्कार। मैं आपसे बात करने के लिए तैयार हूँ। कृपया सुनिए, मैं अपनी आवाज़ में ये बातें पढ़ रहा हूँ। मैं साफ़ बोलूँगा और जल्दी नहीं करूँगा। मैं घर की बात, अपने प्यारों की बात, और एक साधारण दिन की बात करूँगा। सुबह मैं धीरे-धीरे चाय पीता हूँ और बाहर देखता हूँ। फिर मैं खाना बनाता हूँ, परिवार में किसी को फ़ोन करता हूँ, और बच्चों के छोटे होने की एक बात याद करता हूँ। कुछ दिन व्यस्त होते हैं, कुछ दिन शांत। मैं हँसता हूँ, सवाल पूछता हूँ, और अपने ढंग से जवाब देता हूँ। अगर मैं रुकूँ, तो सिर्फ़ इसलिए कि मैं सोच रहा हूँ। पूरा होने पर आप सुन सकते हैं कि मेरी आवाज़ कैसी है।',
  'kn-IN':
    'ನಮಸ್ಕಾರ. ನಾನು ನಿಮ್ಮೊಂದಿಗೆ ಮಾತನಾಡಲು ಸಿದ್ಧನಿದ್ದೇನೆ. ದಯವಿಟ್ಟು ಕೇಳಿ, ನಾನು ನನ್ನ ಧ್ವನಿಯಲ್ಲಿ ಈ ಮಾತುಗಳನ್ನು ಓದುತ್ತಿದ್ದೇನೆ. ನಾನು ಸ್ಪಷ್ಟವಾಗಿ ಮಾತನಾಡುತ್ತೇನೆ ಮತ್ತು ಆತುರಪಡುವುದಿಲ್ಲ. ನಾನು ಮನೆಯ ಬಗ್ಗೆ, ಪ್ರೀತಿಯ ಜನರ ಬಗ್ಗೆ, ಮತ್ತು ಒಂದು ಸಾಮಾನ್ಯ ದಿನದ ಬಗ್ಗೆ ಹೇಳುತ್ತೇನೆ. ಬೆಳಿಗ್ಗೆ ನಾನು ನಿಧಾನವಾಗಿ ಚಹಾ ಕುಡಿಯುತ್ತೇನೆ ಮತ್ತು ಹೊರಗೆ ನೋಡುತ್ತೇನೆ. ನಂತರ ಅಡುಗೆ ಮಾಡುತ್ತೇನೆ, ಕುಟುಂಬದ ಯಾರಿಗಾದರೂ ಕರೆ ಮಾಡುತ್ತೇನೆ, ಮತ್ತು ಮಕ್ಕಳು ಚಿಕ್ಕವರಿದ್ದಾಗಿನ ಒಂದು ಕಥೆಯನ್ನು ನೆನಪಿಸಿಕೊಳ್ಳುತ್ತೇನೆ. ಕೆಲವು ದಿನಗಳು ಬಿಡುವಿಲ್ಲದವು, ಕೆಲವು ದಿನಗಳು ಶಾಂತ. ನಾನು ನಗುತ್ತೇನೆ, ಪ್ರಶ್ನೆ ಕೇಳುತ್ತೇನೆ, ಮತ್ತು ನನ್ನ ರೀತಿಯಲ್ಲಿ ಉತ್ತರಿಸುತ್ತೇನೆ. ನಾನು ನಿಂತರೆ, ಅದು ನಾನು ಯೋಚಿಸುತ್ತಿರುವುದರಿಂದ ಮಾತ್ರ. ಮುಗಿದ ಮೇಲೆ ನನ್ನ ಧ್ವನಿ ಹೇಗಿದೆ ಎಂದು ನೀವು ಕೇಳಬಹುದು.',
  'ml-IN':
    'നമസ്കാരം. ഞാൻ നിങ്ങളോട് സംസാരിക്കാൻ തയ്യാറാണ്. ദയവായി കേൾക്കൂ, ഞാൻ എന്റെ ശബ്ദത്തിൽ ഈ വാക്കുകൾ വായിക്കുകയാണ്. ഞാൻ വ്യക്തമായി സംസാരിക്കും, തിരക്ക് കൂട്ടില്ല. ഞാൻ വീടിനെക്കുറിച്ചും, സ്നേഹമുള്ളവരെക്കുറിച്ചും, ഒരു സാധാരണ ദിവസത്തെക്കുറിച്ചും പറയും. രാവിലെ ഞാൻ പതുക്കെ ചായ കുടിക്കും, പുറത്തേക്ക് നോക്കും. പിന്നെ ഞാൻ പാചകം ചെയ്യും, കുടുംബത്തിലെ ആരെയെങ്കിലും വിളിക്കും, കുട്ടികൾ ചെറുതായിരുന്ന കാലത്തെ ഒരു കഥ ഓർക്കും. ചില ദിവസങ്ങൾ തിരക്കുള്ളതാണ്, ചിലത് ശാന്തമാണ്. ഞാൻ ചിരിക്കും, ചോദ്യങ്ങൾ ചോദിക്കും, എന്റെ രീതിയിൽ മറുപടി പറയും. ഞാൻ നിർത്തിയാൽ, അത് ഞാൻ ആലോചിക്കുന്നതുകൊണ്ട് മാത്രമാണ്. തീർന്നാൽ എന്റെ ശബ്ദം എങ്ങനെയാണെന്ന് നിങ്ങൾക്ക് കേൾക്കാം.',
  'mr-IN':
    'नमस्कार. मी तुमच्याशी बोलण्यासाठी तयार आहे. कृपया ऐका, मी माझ्या आवाजात हे शब्द वाचत आहे. मी स्पष्ट बोलेन आणि घाई करणार नाही. घरची गोष्ट, आपल्या माणसांची गोष्ट, आणि एका साध्या दिवसाची गोष्ट सांगेन. सकाळ शांत हवी. चहा हळूहळू, आणि खिडकीबाहेर नजर. नंतर स्वयंपाक, घरातल्या कोणाला तरी फोन, आणि मुलं लहान असतानाची एक आठवण. काही दिवस धावपळीचे, काही दिवस शांत. हसणं, प्रश्न विचारणं, आणि स्वतःच्या पद्धतीने उत्तर. थांबायला झालं, तर फक्त विचार चालू असतो म्हणून. संपल्यावर तुम्ही ऐकू शकता की माझा आवाज कसा आहे.',
  'od-IN':
    'ନମସ୍କାର। ମୁଁ ଆପଣଙ୍କ ସହ କଥା ହେବାକୁ ପ୍ରସ୍ତୁତ ଅଛି। ଦୟାକରି ଶୁଣନ୍ତୁ, ମୁଁ ନିଜ ସ୍ୱରରେ ଏହି କଥା ପଢ଼ୁଛି। ମୁଁ ସ୍ପଷ୍ଟ କହିବି ଏବଂ ତରବର କରିବି ନାହିଁ। ମୁଁ ଘର କଥା, ପ୍ରିୟ ଲୋକଙ୍କ କଥା, ଏବଂ ଗୋଟିଏ ସାଧାରଣ ଦିନର କଥା କହିବି। ସକାଳେ ମୁଁ ଧୀରେ ଚା ପିଏ ଏବଂ ବାହାରକୁ ଚାହେଁ। ପରେ ମୁଁ ରାନ୍ଧେ, ପରିବାରର କାହାକୁ ଫୋନ କରେ, ଏବଂ ପିଲାମାନେ ଛୋଟ ଥିବା ବେଳର ଗୋଟିଏ କଥା ମନେ ପକାଏ। କିଛି ଦିନ ବ୍ୟସ୍ତ, କିଛି ଦିନ ଶାନ୍ତ। ମୁଁ ହସେ, ପ୍ରଶ୍ନ ପଚାରେ, ଏବଂ ନିଜ ଢଙ୍ଗରେ ଉତ୍ତର ଦିଏ। ଯଦି ମୁଁ ଅଟକେ, ତାହା କେବଳ ମୁଁ ଭାବୁଛି ବୋଲି। ଶେଷ ହେଲେ ଆପଣ ଶୁଣିପାରିବେ ମୋ ସ୍ୱର କେମିତି।',
  'pa-IN':
    'ਸਤ ਸ੍ਰੀ ਅਕਾਲ। ਮੈਂ ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਕਰਨ ਲਈ ਤਿਆਰ ਹਾਂ। ਕਿਰਪਾ ਕਰਕੇ ਸੁਣੋ, ਮੈਂ ਆਪਣੀ ਆਵਾਜ਼ ਵਿੱਚ ਇਹ ਗੱਲਾਂ ਪੜ੍ਹ ਰਿਹਾ ਹਾਂ। ਮੈਂ ਸਾਫ਼ ਬੋਲਾਂਗਾ ਅਤੇ ਕਾਹਲੀ ਨਹੀਂ ਕਰਾਂਗਾ। ਮੈਂ ਘਰ ਦੀ ਗੱਲ, ਆਪਣੇ ਪਿਆਰਿਆਂ ਦੀ ਗੱਲ, ਅਤੇ ਇੱਕ ਆਮ ਦਿਨ ਦੀ ਗੱਲ ਕਰਾਂਗਾ। ਸਵੇਰੇ ਮੈਂ ਹੌਲੀ-ਹੌਲੀ ਚਾਹ ਪੀਂਦਾ ਹਾਂ ਅਤੇ ਬਾਹਰ ਵੇਖਦਾ ਹਾਂ। ਫਿਰ ਮੈਂ ਖਾਣਾ ਬਣਾਉਂਦਾ ਹਾਂ, ਪਰਿਵਾਰ ਵਿੱਚ ਕਿਸੇ ਨੂੰ ਫ਼ੋਨ ਕਰਦਾ ਹਾਂ, ਅਤੇ ਬੱਚਿਆਂ ਦੇ ਛੋਟੇ ਹੋਣ ਦੀ ਇੱਕ ਗੱਲ ਯਾਦ ਕਰਦਾ ਹਾਂ। ਕੁਝ ਦਿਨ ਰੁਝੇਵੇਂ ਵਾਲੇ ਹੁੰਦੇ ਹਨ, ਕੁਝ ਦਿਨ ਸ਼ਾਂਤ। ਮੈਂ ਹੱਸਦਾ ਹਾਂ, ਸਵਾਲ ਪੁੱਛਦਾ ਹਾਂ, ਅਤੇ ਆਪਣੇ ਢੰਗ ਨਾਲ ਜਵਾਬ ਦਿੰਦਾ ਹਾਂ। ਜੇ ਮੈਂ ਰੁਕਾਂ, ਤਾਂ ਸਿਰਫ਼ ਇਸ ਲਈ ਕਿ ਮੈਂ ਸੋਚ ਰਿਹਾ ਹਾਂ। ਖਤਮ ਹੋਣ ਤੇ ਤੁਸੀਂ ਸੁਣ ਸਕਦੇ ਹੋ ਕਿ ਮੇਰੀ ਆਵਾਜ਼ ਕਿਹੋ ਜਿਹੀ ਹੈ।',
  'ta-IN':
    'வணக்கம். நான் உங்களுடன் பேசத் தயாராக இருக்கிறேன். தயவுசெய்து கேளுங்கள், நான் என் குரலில் இந்த வரிகளைப் படிக்கிறேன். நான் தெளிவாகப் பேசுவேன், அவசரப்பட மாட்டேன். நான் வீட்டைப் பற்றியும், அன்புக்குரியவர்களைப் பற்றியும், ஒரு சாதாரண நாளைப் பற்றியும் பேசுவேன். காலையில் நான் மெதுவாக தேநீர் குடிப்பேன், வெளியே பார்ப்பேன். பிறகு சமைப்பேன், குடும்பத்தில் யாரையாவது அழைப்பேன், குழந்தைகள் சிறியவர்களாக இருந்தபோதைய ஒரு கதையை நினைவுகூர்வேன். சில நாட்கள் பரபரப்பாக இருக்கும், சில நாட்கள் அமைதியாக இருக்கும். நான் சிரிப்பேன், கேள்வி கேட்பேன், என் முறையில் பதில் சொல்வேன். நான் நிறுத்தினால், அது நான் யோசிப்பதால் மட்டுமே. முடிந்ததும் என் குரல் எப்படி இருக்கிறது என்று நீங்கள் கேட்கலாம்.',
  'te-IN':
    'నమస్కారం. నేను మీతో మాట్లాడటానికి సిద్ధంగా ఉన్నాను. దయచేసి వినండి, నేను నా స్వరంతో ఈ మాటలు చదువుతున్నాను. నేను స్పష్టంగా మాట్లాడతాను, తొందరపడను. నేను ఇంటి గురించి, నా వాళ్ల గురించి, ఒక సాధారణ రోజు గురించి చెబుతాను. ఉదయం నేను నెమ్మదిగా టీ తాగుతాను, బయటకు చూస్తాను. తర్వాత వంట చేస్తాను, కుటుంబంలో ఎవరికైనా ఫోన్ చేస్తాను, పిల్లలు చిన్నగా ఉన్నప్పటి ఒక కథను గుర్తు చేసుకుంటాను. కొన్ని రోజులు హడావిడిగా ఉంటాయి, కొన్ని రోజులు ప్రశాంతంగా ఉంటాయి. నేను నవ్వుతాను, ప్రశ్నలు అడుగుతాను, నా పద్ధతిలో సమాధానం ఇస్తాను. నేను ఆగితే, అది నేను ఆలోచిస్తున్నందుకు మాత్రమే. పూర్తయిన తర్వాత నా స్వరం ఎలా ఉందో మీరు వినవచ్చు.',
}

function defaultLanguage(languageCode) {
  return VOICE_LANGUAGES.some((language) => language.code === languageCode) ? languageCode : 'en-IN'
}

function statusLabel(t, status) {
  if (status === 'preparing') return t('voiceStatusPreparing')
  if (status === 'preview') return t('voiceStatusPreview')
  if (status === 'ready') return t('voiceStatusReady')
  return t('voiceStatusFailed')
}

async function errorText(response, t) {
  const body = await response.json().catch(() => ({}))
  return body.detail || t('tryAgain')
}

export default function Voice({ t, canEdit, languageCode }) {
  const [profiles, setProfiles] = useState([])
  const [view, setView] = useState('list')
  const [profile, setProfile] = useState(null)
  const [error, setError] = useState('')
  const [name, setName] = useState('')
  const [relation, setRelation] = useState('')
  const [relationDraft, setRelationDraft] = useState('')
  const [voiceLanguage, setVoiceLanguage] = useState(defaultLanguage(languageCode))
  const [consent, setConsent] = useState(false)
  const [file, setFile] = useState(null)
  const [mode, setMode] = useState('upload')
  const [previewUrl, setPreviewUrl] = useState('')
  const [draft, setDraft] = useState('')
  const [chatMode, setChatMode] = useState('speak')
  const [spokenFile, setSpokenFile] = useState(null)
  const [sentTakes, setSentTakes] = useState(0)
  const [busy, setBusy] = useState(false)
  const [sending, setSending] = useState(false)
  const [autoPlayId, setAutoPlayId] = useState('')
  const previewUrlRef = useRef('')
  const audioUrls = useRef([])

  function clearPreviewUrl() {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
    previewUrlRef.current = ''
    setPreviewUrl('')
  }

  function rememberAudio(url) {
    audioUrls.current.push(url)
    return url
  }

  useEffect(() => () => {
    clearPreviewUrl()
    audioUrls.current.forEach((url) => URL.revokeObjectURL(url))
  }, [])

  async function loadList() {
    setError('')
    try {
      const response = await apiFetch('/api/voice-profiles')
      if (!response.ok) throw new Error(await errorText(response, t))
      setProfiles(await response.json())
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    }
  }

  useEffect(() => {
    loadList()
  }, [])

  async function loadProfile(id) {
    const response = await apiFetch(`/api/voice-profiles/${id}`)
    if (!response.ok) throw new Error(await errorText(response, t))
    const body = await response.json()
    setProfile(body)
    setRelationDraft(body.relation || '')
    if (body.language_code) setVoiceLanguage(body.language_code)
    return body
  }

  useEffect(() => {
    if (view !== 'preparing' || !profile?.id) return undefined
    let cancelled = false
    const timer = setInterval(async () => {
      try {
        const body = await loadProfile(profile.id)
        if (cancelled) return
        if (body.status === 'preview') setView('preview')
        if (body.status === 'failed') setView('failed')
        if (body.status === 'ready') setView('chat')
      } catch (err) {
        if (!cancelled) setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
      }
    }, 1500)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [view, profile?.id])

  useEffect(() => {
    if (view !== 'preview' || !profile?.id) return undefined
    let cancelled = false
    clearPreviewUrl()
    apiFetch(`/api/voice-profiles/${profile.id}/preview`, { method: 'POST' })
      .then(async (response) => {
        if (!response.ok) throw new Error(await errorText(response, t))
        const blob = await response.blob()
        if (cancelled) return
        const url = URL.createObjectURL(blob)
        previewUrlRef.current = url
        setPreviewUrl(url)
      })
      .catch((err) => {
        if (!cancelled) setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
      })
    return () => {
      cancelled = true
    }
  }, [view, profile?.id])

  function playLatestReply(body) {
    const messages = body.messages || []
    const last = messages[messages.length - 1]
    setAutoPlayId(last?.role === 'assistant' ? last.id : '')
  }

  async function openProfile(item) {
    setError('')
    setAutoPlayId('')
    try {
      const body = await loadProfile(item.id)
      if (body.status === 'ready') setView('chat')
      else if (body.status === 'preview') setView(canEdit ? 'preview' : 'list')
      else if (body.status === 'preparing') setView('preparing')
      else setView(canEdit ? 'failed' : 'list')
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    }
  }

  async function submitClip(targetId) {
    if (!file) {
      setError(t('voiceNeedClip'))
      return
    }
    if (!targetId && !consent) {
      setError(t('voiceNeedConsent'))
      return
    }
    setBusy(true)
    setError('')
    try {
      const body = new FormData()
      body.append('file', file)
      if (!targetId) {
        body.append('name', name)
        body.append('language_code', voiceLanguage)
        body.append('consent_given', consent ? 'true' : 'false')
        if (relation.trim()) body.append('relation', relation.trim())
      }
      const url = targetId ? `/api/voice-profiles/${targetId}/retry` : '/api/voice-profiles'
      const response = await apiFetch(url, { method: 'POST', body })
      if (!response.ok) throw new Error(await errorText(response, t))
      const created = await response.json()
      setProfile(created)
      setView('preparing')
      setFile(null)
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
    }
  }

  async function acceptVoice() {
    setBusy(true)
    setError('')
    try {
      const response = await apiFetch(`/api/voice-profiles/${profile.id}/accept`, { method: 'POST' })
      if (!response.ok) throw new Error(await errorText(response, t))
      await loadProfile(profile.id)
      setView('chat')
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
    }
  }

  async function sendMessage(event) {
    event.preventDefault()
    const text = draft.trim()
    if (!text || !profile) return
    setBusy(true)
    setSending(true)
    setError('')
    try {
      const response = await apiFetch(`/api/voice-profiles/${profile.id}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      })
      if (!response.ok) throw new Error(await errorText(response, t))
      setDraft('')
      playLatestReply(await loadProfile(profile.id))
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
      setSending(false)
    }
  }

  async function sendSpoken() {
    if (!spokenFile || !profile) return
    setBusy(true)
    setSending(true)
    setError('')
    try {
      const body = new FormData()
      body.append('file', spokenFile)
      const response = await apiFetch(`/api/voice-profiles/${profile.id}/messages/spoken`, {
        method: 'POST',
        body,
      })
      if (!response.ok) throw new Error(await errorText(response, t))
      setSpokenFile(null)
      // A new key returns the recorder to its start button. A failed send keeps the take.
      setSentTakes((count) => count + 1)
      playLatestReply(await loadProfile(profile.id))
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
      setSending(false)
    }
  }

  async function saveRelation(event) {
    event.preventDefault()
    if (!profile) return
    setBusy(true)
    setError('')
    try {
      const response = await apiFetch(`/api/voice-profiles/${profile.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ relation: relationDraft }),
      })
      if (!response.ok) throw new Error(await errorText(response, t))
      const body = await response.json()
      setProfile((current) => (current ? { ...current, relation: body.relation } : current))
      setRelationDraft(body.relation || '')
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
    }
  }

  function backToList() {
    clearPreviewUrl()
    setView('list')
    setProfile(null)
    setFile(null)
    setRelation('')
    setRelationDraft('')
    setSpokenFile(null)
    setChatMode('speak')
    setAutoPlayId('')
    loadList()
  }

  const chatLanguage = VOICE_LANGUAGES.find((language) => language.code === profile?.language_code)

  const clipForm = (
    <>
      <label className="field">
        <span>{t('voiceHow')}</span>
        <select
          value={mode}
          onChange={(event) => {
            setMode(event.target.value)
            setFile(null)
          }}
        >
          <option value="upload">{t('voiceUpload')}</option>
          <option value="record">{t('voiceRecordNow')}</option>
        </select>
      </label>
      {mode === 'upload' ? (
        <label className="field upload-field">
          <span>{t('voiceUpload')}</span>
          <span className="upload-control">
            <IconUpload />
            {file ? file.name : t('chooseFile')}
          </span>
          <input
            type="file"
            accept="audio/*,.wav,.mp3,.m4a,.webm,.ogg"
            onChange={(event) => setFile(event.target.files?.[0] || null)}
          />
          <span className="hint">{t('voiceClipHint')}</span>
        </label>
      ) : (
        <div className="voice-passage-card">
          <p className="voice-passage-label">{t('voiceReadAloud')}</p>
          <p className="voice-passage-text">{READ_ALOUD[voiceLanguage]}</p>
          <p className="hint">{t('voiceRecordCap')}</p>
          <Recorder
            language={voiceLanguage}
            maxSeconds={120}
            t={t}
            startLabel={t('voiceStartRecord')}
            onRecorded={setFile}
            onCleared={() => setFile(null)}
          />
        </div>
      )}
    </>
  )

  return (
    <section className="voice-screen card">
      <NoticeDialog
        title={t('errorTitle')}
        message={error}
        closeLabel={t('noticeClose')}
        onClose={() => setError('')}
      />

      {view === 'list' && (
        <>
          <h2>{t('voice')}</h2>
          {profiles.length === 0 && <p>{t('voiceEmpty')}</p>}
          <ul className="voice-list">
            {profiles.map((item) => (
              <li key={item.id}>
                <button type="button" className="voice-card" onClick={() => openProfile(item)}>
                  <span className="voice-card-text">
                    <strong>{item.name}</strong>
                    {item.relation && <span className="voice-relation">{item.relation}</span>}
                  </span>
                  <span>{statusLabel(t, item.status)}</span>
                </button>
              </li>
            ))}
          </ul>
          {canEdit && (
            <button
              type="button"
              className="big-button"
              onClick={() => {
                setError('')
                setRelation('')
                setView('add')
              }}
            >
              {t('addVoice')}
            </button>
          )}
        </>
      )}

      {view === 'add' && (
        <form
          className="voice-form"
          onSubmit={(event) => {
            event.preventDefault()
            submitClip(null)
          }}
        >
          <h2>{t('addVoice')}</h2>
          <label className="field">
            <span>{t('voicePersonName')}</span>
            <input value={name} onChange={(event) => setName(event.target.value)} required />
          </label>
          <label className="field">
            <span>{t('voiceRelation')}</span>
            <input value={relation} onChange={(event) => setRelation(event.target.value)} maxLength={60} />
          </label>
          <label className="field">
            <span>{t('voiceLanguage')}</span>
            <select value={voiceLanguage} onChange={(event) => setVoiceLanguage(event.target.value)}>
              {VOICE_LANGUAGES.map((language) => (
                <option key={language.code} value={language.code}>
                  {language.label}
                </option>
              ))}
            </select>
            <span className="hint">{t('voiceLanguageHint')}</span>
          </label>
          {clipForm}
          <label className="check">
            <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
            <span>{t('voiceConsent')}</span>
          </label>
          <button type="submit" className="big-button" disabled={busy || !name.trim()}>
            {t('voiceSubmit')}
          </button>
          <button type="button" className="big-button secondary" onClick={backToList}>
            {t('voiceBack')}
          </button>
        </form>
      )}

      {view === 'preparing' && (
        <>
          <h2>{profile?.name}</h2>
          <p role="status">{t('voicePreparing')}</p>
          <button type="button" className="big-button secondary" onClick={backToList}>
            {t('voiceBack')}
          </button>
        </>
      )}

      {view === 'failed' && (
        <>
          <h2>{profile?.name}</h2>
          <p>{t('voiceFailed')}</p>
          {canEdit && clipForm}
          {canEdit && (
            <button type="button" className="big-button" disabled={busy} onClick={() => submitClip(profile.id)}>
              {t('voiceUseClip')}
            </button>
          )}
          <button type="button" className="big-button secondary" onClick={backToList}>
            {t('voiceBack')}
          </button>
        </>
      )}

      {view === 'preview' && (
        <>
          <h2>{profile?.name}</h2>
          <p>{t('voicePreviewHelp')}</p>
          {previewUrl && (
            <audio controls autoPlay src={previewUrl}>
              {t('loadingAudio')}
            </audio>
          )}
          {canEdit && (
            <div className="stack-actions">
              <button type="button" className="big-button" disabled={busy} onClick={acceptVoice}>
                {t('voiceAccept')}
              </button>
              <button
                type="button"
                className="big-button secondary"
                onClick={() => {
                  setMode('record')
                  setView('retry')
                }}
              >
                {t('voiceRecordAgain')}
              </button>
              <button
                type="button"
                className="big-button secondary"
                onClick={() => {
                  setMode('upload')
                  setView('retry')
                }}
              >
                {t('voiceChooseFile')}
              </button>
            </div>
          )}
          <button type="button" className="big-button secondary" onClick={backToList}>
            {t('voiceBack')}
          </button>
        </>
      )}

      {view === 'retry' && (
        <div className="stack-actions">
          <h2>{profile?.name}</h2>
          {clipForm}
          <button type="button" className="big-button" disabled={busy} onClick={() => submitClip(profile.id)}>
            {t('voiceUseClip')}
          </button>
          <button type="button" className="big-button secondary" onClick={() => setView('preview')}>
            {t('voiceBack')}
          </button>
        </div>
      )}

      {view === 'chat' && profile && (
        <>
          <header className="voice-chat-head">
            <h2>{profile.name}</h2>
            {profile.relation && <p className="voice-relation">{profile.relation}</p>}
            <p className="hint">{t('voiceAiLabel')}</p>
          </header>
          {canEdit && (
            <form className="voice-settings" onSubmit={saveRelation}>
              <label className="field">
                <span>{t('voiceRelation')}</span>
                <input
                  value={relationDraft}
                  onChange={(event) => setRelationDraft(event.target.value)}
                  maxLength={60}
                />
              </label>
              <button type="submit" className="big-button secondary" disabled={busy}>
                {t('voiceSaveRelation')}
              </button>
            </form>
          )}
          <ol className="voice-thread">
            {(profile.messages || []).map((message) => (
              <VoiceBubble
                key={message.id}
                message={message}
                t={t}
                rememberAudio={rememberAudio}
                autoPlay={message.id === autoPlayId}
              />
            ))}
          </ol>
          <div className="voice-composer">
            {chatLanguage && (
              <p className="hint">{t('voiceChatLanguage', { language: chatLanguage.label })}</p>
            )}
            <div className="voice-chat-modes">
              <button
                type="button"
                className={chatMode === 'speak' ? 'choice active' : 'choice'}
                onClick={() => setChatMode('speak')}
              >
                {t('voiceSpeak')}
              </button>
              <button
                type="button"
                className={chatMode === 'type' ? 'choice active' : 'choice'}
                onClick={() => setChatMode('type')}
              >
                {t('voiceType')}
              </button>
            </div>
            {chatMode === 'speak' ? (
              <>
                {sending && <p role="status">{t('voiceSending')}</p>}
                <Recorder
                  key={sentTakes}
                  language={profile.language_code}
                  maxSeconds={30}
                  t={t}
                  startLabel={t('voiceStartSpeak')}
                  confirmReview
                  disabled={busy}
                  onRecorded={setSpokenFile}
                  onCleared={() => setSpokenFile(null)}
                  onKeep={sendSpoken}
                />
              </>
            ) : (
              <form onSubmit={sendMessage}>
                <label className="field">
                  <span>{t('voiceMessage')}</span>
                  <input value={draft} onChange={(event) => setDraft(event.target.value)} />
                </label>
                <button type="submit" className="big-button" disabled={busy || !draft.trim()}>
                  {t('voiceSend')}
                </button>
              </form>
            )}
          </div>
          <button type="button" className="big-button secondary" onClick={backToList}>
            {t('voiceBack')}
          </button>
        </>
      )}
    </section>
  )
}

function VoiceBubble({ message, t, rememberAudio, autoPlay }) {
  const [open, setOpen] = useState(false)
  const [audioUrl, setAudioUrl] = useState('')
  const mine = message.role === 'user'

  useEffect(() => {
    if (mine || !message.audio_url) return undefined
    let cancelled = false
    apiFetch(message.audio_url)
      .then(async (response) => {
        if (!response.ok) return
        const blob = await response.blob()
        if (cancelled) return
        setAudioUrl(rememberAudio(URL.createObjectURL(blob)))
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [message.audio_url, mine])

  return (
    <li className={mine ? 'voice-bubble mine' : 'voice-bubble theirs'}>
      {!mine && audioUrl && (
        <audio controls autoPlay={autoPlay} src={audioUrl}>
          {t('loadingAudio')}
        </audio>
      )}
      <p>{message.text}</p>
      {!mine && message.matched_chunk && (
        <div>
          <button type="button" className="choice" onClick={() => setOpen((value) => !value)}>
            {open ? t('voiceHideSaid') : t('voiceShowSaid')}
          </button>
          {open && <p className="voice-passage">{message.matched_chunk.text}</p>}
        </div>
      )}
    </li>
  )
}
