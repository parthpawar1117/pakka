"""Rewrite known Devanagari words in Roman Hinglish, so one set of rules serves both.

Prisma may return "चोट नहीं लगी" or "chot nahi lagi" for the same speech. Only
listed words are rewritten. Letter names ("एम", "के") are left alone because
``pakka.spoken`` reads them as plate letters, and unknown words (place names)
stay as the caller's script. The Marathi words are few and not yet checked by
a native speaker.
"""
from __future__ import annotations

import re
import unicodedata

_WORDS = """
nahi नहीं नही नाही मत | haan हाँ हां हा होय | sahi सही | galat गलत | theek ठीक | bilkul बिल्कुल बिलकुल
koi कोई | kisi किसी कोणालाही कुणालाही | ko को | bhi भी | kuch कुछ | sab सब सभी | safe सेफ सुरक्षित
hai है आहे | hain हैं आहेत | tha था | thi थी | hua हुआ हुई झाली झाला झाले | ho हो | gaya गया | gayi गई गयी
ne ने | se से | ka का | ki की | mein में | wale वाले | doosri दूसरी | khud खुद | gir गिर | akela अकेला
pata पता | yaad याद | jagah जगह
chot चोट चोटें दुखापत | lagi लगी लागली | ghayal घायल जखमी | zakhmi जख्मी | khoon खून रक्त | behosh बेहोश बिहोश बिहूश
haddi हड्डी | dard दर्द | ambulance एंबुलेंस एम्बुलेंस | hosh होश | saans सांस सास | uth उठ | hil हिल
pair पैर पाय | haath हाथ हात | sar सर सिर | gardan गर्दन | kamar कमर | ungli उंगली | tang टांग
toot टूट टूटा टूटी | phat फट | kat कट
aage आगे | badho बढ़ो बढ़िए बढ़ो | call कॉल | phone फोन | kar कर | kiya किया | diya दिया | liya लिया
baat बात | continue कंटिन्यू कंटीन्यू कन्टिन्यू कंटिन्यु कन्टिनिउ कण्टिन्यू कंटीनिऊ कन्टीनिउ | ruk रुक
kal कल काल | parso परसों | aaj आज | abhi अभी | raat रात रात्री | shaam शाम संध्याकाळी | dopahar दोपहर दुपारी | baje बजे वाजता
sadhe साढ़े साडे | sava सवा | paune पौने
zero जीरो शून्य | par पर | lekin लेकिन | magar मगर | ek एक | do दो | teen तीन | char चार | paanch पांच | chhe छह छः छे | saat सात | aath आठ | nau नौ | das दस
gyarah ग्यारह | barah बारह | pandrah पंद्रह पन्द्रह | bees बीस | tees तीस | chalis चालीस | paintalis पैंतालीस | pachas पचास
double डबल | triple ट्रिपल | jaise जैसे
policy पॉलिसी पालिसी | number नंबर नम्बर | gaadi गाड़ी गाडी
car कार | truck ट्रक | bus बस | auto ऑटो | bike बाइक | scooter स्कूटर | scooty स्कूटी | tempo टेंपो टेम्पो | taxi टैक्सी | van वैन | tractor ट्रैक्टर
mudguard मडगार्ड | bumper बंपर बम्पर | headlight हेडलाइट | taillight टेललाइट | mirror मिरर शीशा | side साइड | bonnet बोनट
dikki डिक्की | door दरवाजा | windshield विंडशील्ड | indicator इंडिकेटर | tyre टायर | wheel पहिया | handle हैंडल | seat सीट | silencer साइलेंसर
signal सिग्नल | chowk चौक | circle सर्कल | road रोड | highway हाईवे | flyover फ्लाईओवर | junction जंक्शन | toll टोल | market मार्केट | bridge ब्रिज
"""


def _fold(word: str) -> str:
    """One spelling for nukta, chandrabindu, vowel length and a final virama."""
    return unicodedata.normalize("NFD", word).translate(_SAME).rstrip("\u094d")


_SAME = str.maketrans({"\u093c": None, "\u0901": "\u0902", "\u093f": "\u0940", "\u0941": "\u0942",
                       "\u0946": "\u0947", "\u094a": "\u094b", "\u090e": "\u090f", "\u0912": "\u0913"})
# Bengali, Gurmukhi, Gujarati, Odia, Telugu, Kannada, Malayalam.
_SHIFTED = {0x0980, 0x0A00, 0x0A80, 0x0B00, 0x0C00, 0x0C80, 0x0D00}


def to_devanagari(text: str) -> str:
    """Letters of the other Indian scripts as their Devanagari counterparts.

    Unicode lays these blocks out in the same order, so a shift is enough and
    one word list can read the same spoken letter in any of them. Tamil is
    left alone: it writes B and P, or D and T, with one letter, which is not
    safe for a plate.
    """
    text = (text or "").replace("\u0a70", "\u0a02").replace("\u0a71", "")   # Punjabi tippi and addak
    return "".join(chr(0x0900 + (ord(c) & 0x7F)) if ord(c) & ~0x7F in _SHIFTED else c for c in text or "")


_MAP: dict[str, str] = {}
for _group in _WORDS.replace("\n", "|").split("|"):
    if _group.split():
        _roman, *_spelt = _group.split()
        for _w in _spelt:
            _MAP.setdefault(_fold(_w), _roman)

# Words the rules need, in the other scripts. Not yet checked by native speakers.
_OTHER = {w: roman for roman, words in {
    "haan": "ಹೌದು ஆமா ஆமாம் ஆம் అవును হ্যাঁ হ্যা হাঁ হা હા અതെ അതെ ਹਾਂ",
    "nahi": "ಇಲ್ಲ ಅಲ್ಲ இல்லை இல்ல லేదు లేదు కాదు না নয় ના નહીં નથી ഇല്ല അല്ല ਨਹੀਂ ਨਾ",
    "sahi": "ಸರಿ சரி సరే సరి ঠিক બરાબર ശരി ਠੀਕ ਸਹੀ",
    "kal": "ನಿನ್ನೆ நேற்று నిన్న গতকাল ગઈકાલે ഇന്നലെ ਕੱਲ੍ਹ",
    "aaj": "ಇಂದು ಇವತ್ತು இன்று இன்னைக்கு ఈరోజు ఇవాళ আজ আজকে આજે ഇന്ന് ਅੱਜ",
    "raat": "ರಾತ್ರಿ இரவு ராத்திரி రాత్రి রাত রাতে રાત્રે രാത്രി ਰਾਤ",
    "shaam": "ಸಂಜೆ மாலை సాయంత్రం সন্ধ্যা સાંજે വൈകുന്നേരം ਸ਼ਾਮ",
    "baje": "ಗಂಟೆ ಗಂಟೆಗೆ மணி மணிக்கு గంటలకు గంటల টা টায় টার વાગ્યે વાગે മണി മണിക്ക് ਵਜੇ",
    "continue": "கண்டினியூ கன்டினியூ കണ്ടിന്യൂ കണ്ടിന്യു",
    "car": "கார்", "truck": "டிரக் லாரி ട്രക്ക്", "bike": "பைக்", "bus": "பஸ்", "auto": "ஆட்டோ",
    "bumper": "பம்பர்", "mudguard": "மட்கார்டு", "headlight": "ஹெட்லைட்",
}.items() for w in unicodedata.normalize("NFD", words).split()}
_OTHER_SCRIPTS = re.compile(r"[\u0980-\u0dff]+")


def _other(m: re.Match) -> str:
    word = m[0]
    return _OTHER.get(unicodedata.normalize("NFD", word)) or _MAP.get(_fold(to_devanagari(word)), word)


_DEVANAGARI = re.compile(r"[ऀ-ॣ॰-ॿ]+")      # without danda and digits


def to_roman(text: str) -> str:
    text = re.sub("[।॥]", ".", text or "")             # danda is a full stop
    text = "".join(str(unicodedata.digit(c)) if c.isdecimal() and not c.isascii() else c for c in text)
    text = re.sub(r"^\s*हो(?=\s*[,.!?]|\s*$)", "haan", text)       # Marathi "yes", not Hindi "हो गया"
    text = _OTHER_SCRIPTS.sub(_other, text)
    return _DEVANAGARI.sub(lambda m: _MAP.get(_fold(m[0]), m[0]), text)
