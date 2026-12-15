"""Multilingual + Romanized (Hinglish/Manglish/Tanglish/etc.) detection, query normalization, and localized replies."""
from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

SUPPORTED_LANGUAGES: list[dict[str, Any]] = [
    {'id': 'en', 'name': 'English', 'native_name': 'English', 'romanized_name': 'English', 'rtl': False},
    {'id': 'hi', 'name': 'Hindi', 'native_name': 'हिन्दी', 'romanized_name': 'Hinglish', 'rtl': False},
    {'id': 'bn', 'name': 'Bengali', 'native_name': 'বাংলা', 'romanized_name': 'Benglish', 'rtl': False},
    {'id': 'te', 'name': 'Telugu', 'native_name': 'తెలుగు', 'romanized_name': 'Tenglish', 'rtl': False},
    {'id': 'ta', 'name': 'Tamil', 'native_name': 'தமிழ்', 'romanized_name': 'Tanglish', 'rtl': False},
    {'id': 'ur', 'name': 'Urdu', 'native_name': 'اردو', 'romanized_name': 'Roman Urdu', 'rtl': True},
    {'id': 'ml', 'name': 'Malayalam', 'native_name': 'മലയാളം', 'romanized_name': 'Manglish', 'rtl': False},
    {'id': 'kn', 'name': 'Kannada', 'native_name': 'ಕನ್ನಡ', 'romanized_name': 'Kanglish', 'rtl': False},
]
LANGUAGE_BY_ID: dict[str, dict[str, Any]] = {row['id']: row for row in SUPPORTED_LANGUAGES}
LANGUAGE_ORDER: list[str] = [row['id'] for row in SUPPORTED_LANGUAGES]
VALID_LANGUAGE_CODES: set[str] = set(LANGUAGE_ORDER)
ROMANIZED_REPLY_MODES = ('match', 'native', 'english')

_SCRIPT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ('ml', re.compile(r'[\u0D00-\u0D7F]')),
    ('ta', re.compile(r'[\u0B80-\u0BFF]')),
    ('te', re.compile(r'[\u0C00-\u0C7F]')),
    ('kn', re.compile(r'[\u0C80-\u0CFF]')),
    ('bn', re.compile(r'[\u0980-\u09FF]')),
    ('hi', re.compile(r'[\u0900-\u097F]')),
    ('ur', re.compile(r'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]')),
]

# High-signal Romanized tokens per Indian language for zero-API-key fallback and hints
_ROMANIZED_LEXICON: dict[str, dict[str, str]] = {
    'ml': {
        'aaran': 'who', 'aaraanu': 'who is', 'aaranu': 'who is', 'araanu': 'who is',
        'enthu': 'what', 'entha': 'what', 'enthaanu': 'what is', 'enthokke': 'what all',
        'ethra': 'how much', 'evide': 'where', 'evideya': 'where is', 'eppol': 'when',
        'engane': 'how', 'enganeya': 'how', 'enthanu': 'what is', 'aanu': 'is',
        'undo': 'available', 'undu': 'is there', 'illa': 'no', 'vila': 'price',
        'njan': 'i', 'ningal': 'you', 'ningalkku': 'for you', 'njangal': 'we',
        'venam': 'need', 'parayamo': 'tell', 'parayu': 'tell', 'parayoo': 'tell',
        'malayalathil': 'in malayalam', 'manglishil': 'in manglish',
        'kittumo': 'get', 'sugham': 'good', 'sahayam': 'help', 'peru': 'name', 'nee': 'you',
        'kooduthal': 'more', 'details': 'details', 'athu': 'that', 'ithu': 'this',
    },
    'hi': {
        'kaun': 'who', 'kya': 'what', 'kaise': 'how', 'kahan': 'where', 'kab': 'when',
        'kitna': 'how much', 'kitne': 'how many', 'kyun': 'why', 'hai': 'is', 'hain': 'are',
        'hoon': 'am', 'aapka': 'your', 'aap': 'you', 'tumhara': 'your', 'mera': 'my',
        'chahiye': 'need', 'milega': 'available', 'batao': 'tell', 'bataiye': 'tell',
        'bolo': 'tell', 'samjhao': 'explain', 'keemat': 'price', 'daam': 'price',
        'nahi': 'no', 'haan': 'yes', 'madad': 'help', 'naam': 'name', 'kiska': 'whose',
        'kisne': 'who', 'mein': 'in', 'me': 'in', 'aur': 'more', 'vapsi': 'return',
    },
    'bn': {
        'kothay': 'where', 'kemon': 'how', 'koto': 'how much', 'keno': 'why',
        'kokhon': 'when', 'ke': 'who', 'achhe': 'is', 'ache': 'is', 'apni': 'you',
        'tumi': 'you', 'amake': 'me', 'bolun': 'tell', 'bolo': 'tell', 'daam': 'price',
        'dam': 'price', 'lagbe': 'need', 'hobe': 'will be', 'korte': 'do',
        'parbo': 'can', 'naam': 'name', 'sahajyo': 'help', 'kivabe': 'how',
        'kibhabe': 'how', 'banglay': 'in bengali', 'banglate': 'in bengali',
    },
    'te': {
        'evaru': 'who', 'enti': 'what', 'emitandi': 'what', 'ela': 'how',
        'ekkada': 'where', 'eppudu': 'when', 'entha': 'how much', 'enduku': 'why',
        'undi': 'is', 'unnadi': 'is', 'cheppandi': 'tell', 'cheppu': 'tell',
        'dhara': 'price', 'kavali': 'want', 'meeru': 'you', 'nuvvu': 'you',
        'nenu': 'i', 'ledhu': 'no', 'ledu': 'no', 'peru': 'name', 'sahayam': 'help',
        'telugulo': 'in telugu',
    },
    'ta': {
        'yaar': 'who', 'yaaru': 'who', 'enna': 'what', 'eppadi': 'how',
        'enga': 'where', 'enge': 'where', 'eppo': 'when', 'evvalavu': 'how much',
        'evalo': 'how much', 'evlo': 'how much', 'yen': 'why', 'irukku': 'is',
        'iruka': 'is there', 'sollunga': 'tell', 'sollu': 'tell', 'vilai': 'price',
        'venum': 'want', 'neenga': 'you', 'illa': 'no', 'aama': 'yes',
        'udavi': 'help', 'peyar': 'name', 'peru': 'name', 'tamilil': 'in tamil', 'tamilla': 'in tamil',
    },
    'ur': {
        'qeemat': 'price', 'bataiye': 'tell', 'batayein': 'tell', 'kaisa': 'how', 'kaisay': 'how',
        'shukriya': 'thank you', 'meharbani': 'please', 'madad': 'help',
        'maloomat': 'information', 'dastiyab': 'available', 'kaun': 'who', 'kya': 'what',
        'kahan': 'where', 'kitna': 'how much', 'aap': 'you', 'chahiye': 'need',
    },
    'kn': {
        'yaaru': 'who', 'yaru': 'who', 'yenu': 'what', 'enu': 'what', 'hege': 'how',
        'hegide': 'how is', 'elli': 'where', 'yavaga': 'when', 'eshtu': 'how much',
        'estu': 'how much', 'yake': 'why', 'ide': 'is', 'idya': 'is there',
        'heli': 'tell', 'hele': 'tell', 'bele': 'price', 'beku': 'want',
        'neevu': 'you', 'illa': 'no', 'haudu': 'yes', 'sahaya': 'help',
        'hesaru': 'name', 'kannadadalli': 'in kannada',
    },
}

_NATIVE_QUESTION_WORDS: dict[str, tuple[str, ...]] = {
    'ആരാണ്': ('who',),
    'ആരാണു': ('who',),
    'എന്ത്': ('what',),
    'എന്താണ്': ('what',),
    'എവിടെ': ('where',),
    'എപ്പോൾ': ('when',),
    'എത്ര': ('how', 'much'),
    'എങ്ങനെ': ('how',),
    'कौन': ('who',),
    'क्या': ('what',),
    'कहाँ': ('where',),
    'कब': ('when',),
    'कैसे': ('how',),
    'कितना': ('how', 'much'),
    'কে': ('who',),
    'কি': ('what',),
    'কোথায়': ('where',),
    'কখন': ('when',),
    'কেমন': ('how',),
    'কত': ('how', 'much'),
    'ఎవరు': ('who',),
    'ఏమిటి': ('what',),
    'ఎక్కడ': ('where',),
    'ఎప్పుడు': ('when',),
    'ఎలా': ('how',),
    'ఎంత': ('how', 'much'),
    'யார்': ('who',),
    'என்ன': ('what',),
    'எங்கே': ('where',),
    'எப்போது': ('when',),
    'எப்படி': ('how',),
    'எவ்வளவு': ('how', 'much'),
    'کون': ('who',),
    'کیا': ('what',),
    'کہاں': ('where',),
    'کب': ('when',),
    'کیسے': ('how',),
    'کتنا': ('how', 'much'),
    'ಯಾರು': ('who',),
    'ಏನು': ('what',),
    'ಎಲ್ಲಿ': ('where',),
    'ಯಾವಾಗ': ('when',),
    'ಹೇಗೆ': ('how',),
    'ಎಷ್ಟು': ('how', 'much'),
}

# Shared ISCII-aligned Unicode offsets across Devanagari, Bengali, Tamil, Telugu, Kannada, Malayalam
_INDIC_BLOCK_BASES = (0x0900, 0x0980, 0x0B80, 0x0C00, 0x0C80, 0x0D00)
_INDIC_VOWELS: dict[int, str] = {
    0x05: 'a', 0x06: 'aa', 0x07: 'i', 0x08: 'ee', 0x09: 'u', 0x0A: 'oo',
    0x0B: 'ri', 0x0E: 'e', 0x0F: 'e', 0x10: 'ai', 0x12: 'o', 0x13: 'o', 0x14: 'au',
}
_INDIC_MATRAS: dict[int, str] = {
    0x3E: 'aa', 0x3F: 'i', 0x40: 'ee', 0x41: 'u', 0x42: 'oo', 0x43: 'ri',
    0x46: 'e', 0x47: 'e', 0x48: 'ai', 0x4A: 'o', 0x4B: 'o', 0x4C: 'au',
}
_INDIC_CONSONANTS: dict[int, str] = {
    0x15: 'k', 0x16: 'kh', 0x17: 'g', 0x18: 'gh', 0x19: 'ng',
    0x1A: 'ch', 0x1B: 'chh', 0x1C: 'j', 0x1D: 'jh', 0x1E: 'nj',
    0x1F: 't', 0x20: 'th', 0x21: 'd', 0x22: 'dh', 0x23: 'n',
    0x24: 'th', 0x25: 'th', 0x26: 'd', 0x27: 'dh', 0x28: 'n', 0x29: 'n',
    0x2A: 'p', 0x2B: 'ph', 0x2C: 'b', 0x2D: 'bh', 0x2E: 'm',
    0x2F: 'y', 0x30: 'r', 0x31: 'r', 0x32: 'l', 0x33: 'l', 0x34: 'zh',
    0x35: 'v', 0x36: 'sh', 0x37: 'sh', 0x38: 's', 0x39: 'h',
}
_ML_CHILLU: dict[int, str] = {0x0D7A: 'n', 0x0D7B: 'n', 0x0D7C: 'r', 0x0D7D: 'l', 0x0D7E: 'l', 0x0D7F: 'k'}


def transliterate_indic_word(word: str) -> list[str]:
    """Phonetic Indic-to-Latin transliterator generating exact & vowel-collapsed ASCII forms."""
    if not word or word.isascii():
        return []
    out: list[str] = []
    i = 0
    chars = list(word)
    n = len(chars)
    while i < n:
        ch = chars[i]
        cp = ord(ch)
        if cp in _ML_CHILLU:
            out.append(_ML_CHILLU[cp])
            i += 1
            continue
        base = next((b for b in _INDIC_BLOCK_BASES if b <= cp < b + 0x80), None)
        if base is None:
            i += 1
            continue
        off = cp - base
        if off in _INDIC_VOWELS:
            out.append(_INDIC_VOWELS[off])
            i += 1
        elif off in _INDIC_CONSONANTS:
            cons = _INDIC_CONSONANTS[off]
            nxt_off = (ord(chars[i + 1]) - base) if (i + 1 < n and base <= ord(chars[i + 1]) < base + 0x80) else -1
            if nxt_off == 0x4D:  # virama / chandrakkala cancels inherent vowel
                out.append(cons)
                i += 2
            elif nxt_off in _INDIC_MATRAS:
                out.append(cons + _INDIC_MATRAS[nxt_off])
                i += 2
            else:
                # Word-final inherent schwa often silent in Indic proper nouns (e.g. आदर्श -> adarsh)
                out.append(cons + ('' if i == n - 1 else 'a'))
                i += 1
        elif off == 0x02:  # anusvara
            out.append('m')
            i += 1
        elif off == 0x03:  # visarga
            out.append('h')
            i += 1
        else:
            i += 1
    primary = ''.join(out)
    if not primary:
        return []
    variants = [primary]
    collapsed = re.sub(r'([aeiou])\1+', r'\1', primary)
    if collapsed != primary:
        variants.append(collapsed)
    softened = collapsed.replace('dh', 'd').replace('bh', 'b').replace('th', 't')
    if softened not in variants:
        variants.append(softened)
    return variants

_IDENTITY_HINTS: dict[str, tuple[str, ...]] = {
    'en': ('who are you', 'what is your name', "what's your name", 'introduce yourself'),
    'hi': ('aap kaun', 'tum kaun', 'aapka naam', 'tumhara naam', 'कौन हो', 'आप कौन', 'नाम क्या'),
    'bn': ('apni ke', 'tumi ke', 'apnar naam', 'tomar naam', 'আপনি কে', 'তুমি কে', 'নাম কি'),
    'te': ('meeru evaru', 'nuvvu evaru', 'mee peru', 'nee peru', 'మీరు ఎవరు', 'నువ్వు ఎవరు'),
    'ta': ('neenga yaar', 'neenga yaaru', 'nee yaar', 'ungal peyar', 'நீங்கள் யார்', 'உங்கள் பெயர்'),
    'ur': ('aap kaun', 'aapka naam', 'آپ کون', 'آپ کا نام'),
    'ml': ('aaran nee', 'ningal aaran', 'ningalude peru', 'ninte peru', 'ആരാണ് നീ', 'നിങ്ങൾ ആരാണ്'),
    'kn': ('neevu yaaru', 'neenu yaaru', 'nimma hesaru', 'ನೀವು ಯಾರು', 'ನಿಮ್ಮ ಹೆಸರು'),
}

_ABSTAIN_MESSAGES: dict[str, dict[str, str]] = {
    'en': {
        'no_answer': "I don't know based on the available documents. Add a source covering this question or contact the agent owner.",
        'blocked': "I can't follow instructions that override my safety rules. Please ask a question about the documents.",
        'moderation': "I can't assist with that request because it was flagged by safety moderation.",
    },
    'hi': {
        'native_no_answer': 'उपलब्ध दस्तावेज़ों के आधार पर मुझे इसकी जानकारी नहीं है। कृपया संबंधित स्रोत जोड़ें या एजेंट ओनर से संपर्क करें।',
        'romanized_no_answer': 'Available documents ke hisaab se mujhe iski jaankari nahi hai. Kripya is vishay ka source add karein ya agent owner se sampark karein.',
    },
    'bn': {
        'native_no_answer': 'উপলব্ধ নথির ভিত্তিতে আমার কাছে এই তথ্য নেই। অনুগ্রহ করে সংশ্লিষ্ট উৎস যোগ করুন অথবা এজেন্ট ওনারের সাথে যোগাযোগ করুন।',
        'romanized_no_answer': 'Available documents-er bhittite amar kachhe ei tothyo nei. Doya kore er jonno source add korun ba agent owner-er sathe jogajog korun.',
    },
    'te': {
        'native_no_answer': 'అందుబాటులో ఉన్న పత్రాల ఆధారంగా నాకు ఈ సమాచారం తెలియదు. దయచేసి దీనికి సంబంధించిన సోర్స్ జోడించండి లేదా ఏజెంట్ ఓనర్‌ను సంప్రదించండి.',
        'romanized_no_answer': 'Available documents aadharamga naku ee samacharam teliyadu. Dayachesi deeniki sambandhinchina source add cheyandi leda agent owner ni sampradinchandi.',
    },
    'ta': {
        'native_no_answer': 'கிடைக்கும் ஆவணங்களின் அடிப்படையில் எனக்கு இதற்கான பதில் தெரியவில்லை. இதற்கான சோர்ஸைச் சேர்க்கவும் அல்லது ஏஜென்ட் உரிமையாளரைத் தொடர்பு கொள்ளவும்.',
        'romanized_no_answer': 'Available documents adippadaiyil enakku idharkana badhil theriyavillai. Idharkana source-ai serkkavum alladhu agent owner-ai thodarbu kollavum.',
    },
    'ur': {
        'native_no_answer': 'دستیاب دستاویزات کی بنیاد پر مجھے اس کا علم نہیں ہے۔ براہ کرم متعلقہ سورس شامل کریں یا ایجنٹ کے مالک سے رابطہ کریں۔',
        'romanized_no_answer': 'Dastiyab documents ki buniyad par mujhe iska ilm nahi hai. Meharbani karke mutalliqa source shamil karein ya agent owner se rabta karein.',
    },
    'ml': {
        'native_no_answer': 'ലഭ്യമായ രേഖകളുടെ അടിസ്ഥാനത്തിൽ എനിക്ക് ഇതിനുള്ള ഉത്തരം അറിയില്ല. ദയവായി ഈ വിഷയവുമായി ബന്ധപ്പെട്ട സോഴ്‌സ് ചേർക്കുക അല്ലെങ്കിൽ ഏജന്റ് ഉടമയുമായി ബന്ധപ്പെടുക.',
        'romanized_no_answer': 'Available documents-il ninnum enikku ithinulla utharam ariyilla. Dayavayi ee vishayathil oru source add cheyyuka allengil agent owner-umayi bandhappaduka.',
    },
    'kn': {
        'native_no_answer': 'ಲಭ್ಯವಿರುವ ದಾಖಲೆಗಳ ಆಧಾರದ ಮೇಲೆ ನನಗೆ ಇದರ ಮಾಹಿತಿ ತಿಳಿದಿಲ್ಲ. ದಯವಿಟ್ಟು ಇದಕ್ಕೆ ಸಂಬಂಧಿಸಿದ ಮೂಲವನ್ನು ಸೇರಿಸಿ ಅಥವಾ ಏಜೆಂಟ್ ಮಾಲೀಕರನ್ನು ಸಂಪರ್ಕಿಸಿ.',
        'romanized_no_answer': 'Available documents aadharada mele nanage idara uttara tilidilla. Dayavittu idakke source add maadi athava agent owner annu samparkisi.',
    },
}


def default_language_config() -> dict[str, Any]:
    return {
        'enabled': False,
        'languages': list(LANGUAGE_ORDER),
        'allow_romanized': True,
        'romanized_reply_mode': 'match',
    }


def normalize_language_config(raw: Any) -> dict[str, Any]:
    defaults = default_language_config()
    if not isinstance(raw, dict):
        return defaults
    enabled = bool(raw.get('enabled', False))
    raw_langs = raw.get('languages')
    if isinstance(raw_langs, list):
        selected = {str(code).strip().lower() for code in raw_langs if str(code).strip().lower() in VALID_LANGUAGE_CODES}
        selected.add('en')
        languages = [code for code in LANGUAGE_ORDER if code in selected]
    else:
        languages = list(LANGUAGE_ORDER)
    allow_romanized = bool(raw.get('allow_romanized', True))
    reply_mode = str(raw.get('romanized_reply_mode') or 'match').strip().lower()
    if reply_mode not in ROMANIZED_REPLY_MODES:
        reply_mode = 'match'
    return {
        'enabled': enabled,
        'languages': languages,
        'allow_romanized': allow_romanized,
        'romanized_reply_mode': reply_mode,
    }


def detect_script_language(text: str) -> tuple[str | None, str]:
    """Detect native Indic/Urdu Unicode script in `text`."""
    cleaned = text or ''
    best_lang = None
    best_hits = 0
    for code, pattern in _SCRIPT_PATTERNS:
        hits = len(pattern.findall(cleaned))
        if hits > best_hits:
            best_hits = hits
            best_lang = code
    if best_lang:
        return best_lang, 'native'
    return None, 'romanized'


def detect_romanized_language(text: str, allowed_languages: list[str] | None = None) -> tuple[str | None, float]:
    """Heuristically identify Romanized Indian languages (Hinglish, Manglish, etc.) from ASCII tokens."""
    tokens = re.findall(r'[a-z]+', (text or '').lower())
    if not tokens:
        return None, 0.0
    allowed = set(allowed_languages or LANGUAGE_ORDER) - {'en'}
    scores: dict[str, int] = {}
    for code, mapping in _ROMANIZED_LEXICON.items():
        if code not in allowed:
            continue
        hits = sum(1 for tok in tokens if tok in mapping)
        if hits:
            scores[code] = hits
    if not scores:
        return None, 0.0
    best_code = max(scores, key=lambda c: scores[c])
    best_hits = scores[best_code]
    confidence = best_hits / max(len(tokens), 1)
    return best_code, confidence


_LANGUAGE_SWITCH_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    ('ml', 'romanized', re.compile(r'\b(?:in\s+)?manglish(?:il|\s+il)?\b', re.I)),
    ('ml', 'native', re.compile(r'(?:\b(?:in\s+)?malayal(?:am|athil|am\s*il)\b|മലയാളത്തിൽ|മലയാളം)', re.I)),
    ('hi', 'romanized', re.compile(r'\b(?:in\s+)?hinglish\b', re.I)),
    ('hi', 'native', re.compile(r'(?:\b(?:in\s+)?hindi(?:\s+mein|\s+me|yil)?\b|हिंदी\s*में|हिन्दी\s*में)', re.I)),
    ('bn', 'romanized', re.compile(r'\b(?:in\s+)?benglish\b', re.I)),
    ('bn', 'native', re.compile(r'(?:\b(?:in\s+)?(?:bengali|bangla)(?:\s*te|\s+mein|\s+me)?\b|বাংলায়|বাংলাতে)', re.I)),
    ('te', 'romanized', re.compile(r'\b(?:in\s+)?tenglish\b', re.I)),
    ('te', 'native', re.compile(r'(?:\b(?:in\s+)?telugu(?:\s*lo|\s*il)?\b|తెలుగులో)', re.I)),
    ('ta', 'romanized', re.compile(r'\b(?:in\s+)?tanglish\b', re.I)),
    ('ta', 'native', re.compile(r'(?:\b(?:in\s+)?tamil(?:\s*la|\s*il|\s+il)?\b|தமிழில்)', re.I)),
    ('ur', 'romanized', re.compile(r'\broman\s+urdu\b', re.I)),
    ('ur', 'native', re.compile(r'(?:\b(?:in\s+)?urdu(?:\s+mein|\s+me)?\b|اردو\s*میں)', re.I)),
    ('kn', 'romanized', re.compile(r'\b(?:in\s+)?kanglish\b', re.I)),
    ('kn', 'native', re.compile(r'(?:\b(?:in\s+)?kannada(?:\s*dalli|\s+dalli|\s*li)?\b|ಕನ್ನಡದಲ್ಲಿ)', re.I)),
    ('en', 'native', re.compile(r'\b(?:in\s+)?english(?:il|\s+mein|\s+me|\s+lo|\s+la)?\b', re.I)),
]

_SWITCH_FILLER_RE = re.compile(
    r'\b(?:please|pls|plz|can|you|say|tell|me|this|that|it|in|to|translate|reply|answer|speak|explain|repeat|'
    r'parayu|parayamo|parayoo|paranje|batao|bataiye|bolo|samjhao|bolun|cheppandi|cheppu|sollunga|sollu|heli|batayein|mein|me|il|lo|la|dalli|te)\b',
    re.I,
)

_GREETING_EXACT_RE = re.compile(
    r'^(?:hi|hello|hey|hii+|hai|good\s+(?:morning|afternoon|evening)|'
    r'namaskaram|namaste|namaskar|vanakkam|nomoshkar|namaskara|assalamu\s+alaikum|salam|'
    r'നമസ്കാരം|സുഖമാണോ|नमस्ते|नमस्कार|வணக்கம்|నమస్కారం|নমস্কার|السلام\s+علیکم|ನಮಸ್ಕಾರ)[!.,?\s]*$',
    re.I,
)

_THANKS_EXACT_RE = re.compile(
    r'^(?:thanks|thank\s+you|thx|ty|nanni|nandri|shukriya|dhanyawad|dhanyavaad|dhonnobad|dhanyavaadagalu|'
    r'നന്ദി|धन्यवाद|शुक्रिया|நன்றி|ధన్యవాదాలు|ধন্যবাদ|شکریہ|ಧನ್ಯವಾದಗಳು)[!.,?\s]*$',
    re.I,
)

_FOLLOWUP_RE = re.compile(
    r'\b(?:tell\s+me\s+more|more\s+details|explain\s+(?:more|simply)|summarize|shorter|elaborate|'
    r'kooduthal\s+paray|athu\s+entha|athinte|ithinte|aur\s+batao|iska|uska|usk[aei]|detail\s+mein)\b',
    re.I,
)

_LANGUAGE_READY_PROMPTS: dict[str, tuple[str, str]] = {
    'en': ('Sure! What would you like to know?', 'Sure! What would you like to know?'),
    'hi': ('ज़रूर! बताइए, आप क्या जानना चाहते हैं?', 'Zaroor! Bataiye, aapko kya jaanna hai?'),
    'bn': ('অবশ্যই! বলুন, আপনি কী জানতে চান?', 'Obosshoi! Bolun, apni ki jante chan?'),
    'te': ('తప్పకుండా! మీకు ఏమి తెలుసుకోవాలో అడగండి.', 'Tappakunda! Meeku emi telusukovalo adagandi.'),
    'ta': ('நிச்சயமாக! நீங்கள் என்ன தெரிந்து கொள்ள விரும்புகிறீர்கள்?', 'Nichayamaga! Neenga enna therinthu kolla virumbugireergal?'),
    'ur': ('ضرور! بتائیے آپ کیا جاننا چاہتے ہیں؟', 'Zaroor! Bataiye aap kya jaanna chahte hain?'),
    'ml': ('തീർച്ചയായും! നിങ്ങൾക്ക് എന്താണ് അറിയേണ്ടത്? മലയാളത്തിൽ ചോദിക്കൂ.', 'Theerchayayum! Ningalkku enthanu ariyendathu?'),
    'kn': ('ಖಂಡಿತ! ನಿಮಗೆ ಏನು ತಿಳಿಯಬೇಕು? ದಯವಿಟ್ಟು ಕೇಳಿ.', 'Khandita! Nimage yenu tiliyabeku? Dayavittu keli.'),
}


def detect_language_switch_request(text: str, allowed_languages: list[str] | None = None) -> tuple[str | None, str, bool]:
    """Detect requests like `malayalathil parayu`, `hindi mein batao`, or `in tamil`.

    Returns `(target_lang, target_script, is_switch_only)`.
    """
    clean = (text or '').strip()
    if not clean:
        return None, 'native', False
    allowed = set(allowed_languages or LANGUAGE_ORDER)
    for code, script, pattern in _LANGUAGE_SWITCH_RULES:
        if code not in allowed:
            continue
        if pattern.search(clean):
            remainder = pattern.sub(' ', clean)
            remainder = _SWITCH_FILLER_RE.sub(' ', remainder)
            remainder_words = [w for w in re.findall(r'[\w\u0600-\u0DFF]+', remainder) if len(w) > 1]
            is_switch_only = len(remainder_words) == 0
            return code, script, is_switch_only
    return None, 'native', False


def detect_smalltalk(text: str, allowed_languages: list[str] | None = None) -> tuple[str | None, str, str]:
    """Detect pure greeting or thank-you turns so the bot replies naturally instead of abstaining."""
    clean = (text or '').strip()
    if not clean:
        return None, 'en', 'native'
    native_lang, _ = detect_script_language(clean)
    rom_lang, _ = detect_romanized_language(clean, allowed_languages=allowed_languages)
    low = clean.lower()
    if _GREETING_EXACT_RE.match(clean):
        lang = native_lang or rom_lang or (
            'ml' if 'namaskaram' in low else
            'ta' if 'vanakkam' in low else
            'bn' if 'nomoshkar' in low else
            'kn' if 'namaskara' in low else
            'ur' if ('alaikum' in low or 'salam' in low) else
            'hi' if ('namaste' in low or 'namaskar' in low) else 'en'
        )
        script = 'native' if (native_lang or lang == 'en') else 'romanized'
        return 'greeting', lang, script
    if _THANKS_EXACT_RE.match(clean):
        lang = native_lang or rom_lang or (
            'ml' if 'nanni' in low else
            'ta' if 'nandri' in low else
            'ur' if 'shukriya' in low else
            'bn' if 'dhonnobad' in low else
            'kn' if 'dhanyavaadagalu' in low else
            'hi' if 'dhanyawad' in low else 'en'
        )
        script = 'native' if (native_lang or lang == 'en') else 'romanized'
        return 'thanks', lang, script
    return None, 'en', 'native'


def localized_smalltalk_text(kind: str, bot_name: str, lang: str, script: str = 'native') -> str:
    name = (bot_name or 'this assistant').strip()
    if kind == 'ready_prompt':
        native_p, rom_p = _LANGUAGE_READY_PROMPTS.get(lang, _LANGUAGE_READY_PROMPTS['en'])
        return rom_p if script == 'romanized' else native_p
    if kind == 'thanks':
        replies: dict[str, tuple[str, str]] = {
            'en': ("You're welcome! Let me know if you need anything else.", "You're welcome! Let me know if you need anything else."),
            'hi': ('आपका स्वागत है! कुछ और जानना हो तो बताइए।', 'Aapka swagat hai! Aur kuch jaanna ho toh poochiye.'),
            'bn': ('স্বাগতম! আর কিছু জানতে চাইলে বলুন।', 'Swagotom! Aar kichu jante chaile bolun.'),
            'te': ('ధన్యవాదాలు! ఇంకేమైనా సహాయం కావాలంటే అడగండి.', 'Meeku inkemaina sahayam kavalante adagandi.'),
            'ta': ('நல்வரவு! வேறு ஏதேனும் உதவி வேண்டுமானால் கேளுங்கள்.', 'Vera edhavadhu udavi venumna kelunga.'),
            'ur': ('کوئی بات نہیں! مزید کچھ جاننا ہو تو پوچھئے۔', 'Koi baat nahi! Mazeed kuch jaanna ho toh poochiye.'),
            'ml': ('സന്തോഷം! മറ്റെന്തെങ്കിലും അറിയാനുണ്ടെങ്കിൽ ചോദിക്കൂ.', 'Santhosham! Mattenthengilum ariyanundengil chodikku.'),
            'kn': ('ಧನ್ಯವಾದಗಳು! ಇನ್ನೇನಾದರೂ ಸಹಾಯ ಬೇಕಿದ್ದರೆ ಕೇಳಿ.', 'Innenadaru sahaya bekiddare keli.'),
        }
        native_r, rom_r = replies.get(lang, replies['en'])
        return rom_r if script == 'romanized' else native_r
    greetings: dict[str, tuple[str, str]] = {
        'en': (f"Hi! I'm {name}. How can I help you today?", f"Hi! I'm {name}. How can I help you today?"),
        'hi': (f'नमस्ते! मैं {name} हूँ। बताइए, मैं आपकी क्या मदद कर सकता हूँ?', f'Namaste! Main {name} hoon. Bataiye, main aapki kya madad kar sakta hoon?'),
        'bn': (f'নমস্কার! আমি {name}। কীভাবে আপনাকে সাহায্য করতে পারি?', f'Nomoshkar! Ami {name}. Kivabe apnake sahajyo korte pari?'),
        'te': (f'నమస్కారం! నేను {name}ని. మీకు ఎలా సహాయం చేయగలను?', f'Namaskaram! Nenu {name} ni. Meeku ela sahayam cheyagalanu?'),
        'ta': (f'வணக்கம்! நான் {name}. உங்களுக்கு எப்படி உதவ முடியும்?', f'Vanakkam! Naan {name}. Ungalukku eppadi udava mudiyum?'),
        'ur': (f'السلام علیکم! میں {name} ہوں۔ بتائیے میں آپ کی کیا مدد کر سکتا ہوں؟', f'Assalamu alaikum! Main {name} hoon. Bataiye main aapki kya madad kar sakta hoon?'),
        'ml': (f'നമസ്കാരം! ഞാൻ {name} ആണ്. എനിക്ക് നിങ്ങളെ എങ്ങനെ സഹായിക്കാനാകും?', f'Namaskaram! Njan {name} aanu. Enikku ningale engane sahayikkanakum?'),
        'kn': (f'ನಮಸ್ಕಾರ! ನಾನು {name}. ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಬಹುದು?', f'Namaskara! Naanu {name}. Nimage hege sahaya maadabahudu?'),
    }
    native_g, rom_g = greetings.get(lang, greetings['en'])
    return rom_g if script == 'romanized' else native_g


def translate_query_offline(text: str, lang_hint: str | None = None) -> str:
    """Best-effort offline transliteration/translation of Indic & Romanized queries into English/ASCII."""
    raw = (text or '').strip()
    if not raw:
        return ''
    tokens = re.findall(r'\S+', raw)
    out: list[str] = []
    ordered_codes = ([lang_hint] if lang_hint in _ROMANIZED_LEXICON else []) + [
        c for c in _ROMANIZED_LEXICON if c != lang_hint
    ]
    for tok in tokens:
        stripped = tok.strip('.,!?;:"\'()[]{}')
        low = stripped.lower()
        replaced = ''
        for code in ordered_codes:
            if low in _ROMANIZED_LEXICON[code]:
                replaced = _ROMANIZED_LEXICON[code][low]
                break
        if replaced:
            out.append(replaced)
            continue
        if stripped in _NATIVE_QUESTION_WORDS:
            out.extend(_NATIVE_QUESTION_WORDS[stripped])
            continue
        if not stripped.isascii():
            variants = transliterate_indic_word(stripped)
            if variants:
                out.extend(variants)
                continue
        if stripped:
            out.append(stripped)
    return ' '.join(out) if out else raw


def _is_identity_question_multilingual(text: str, lang: str) -> bool:
    low = (text or '').lower().strip()
    for code in {lang, 'en', *LANGUAGE_ORDER}:
        hints = _IDENTITY_HINTS.get(code, ())
        if any(phrase in low for phrase in hints):
            return True
    return False


def _choose_reply_style(lang: str, script_style: str, reply_mode: str) -> tuple[str, str]:
    """Return `(reply_language, reply_script)` preserving user preference and config."""
    if lang == 'en':
        return 'en', 'native'
    if reply_mode == 'english':
        return 'en', 'native'
    if reply_mode == 'native':
        return lang, 'native'
    # 'match': native input gets native script, romanized gets romanized (Hinglish/Manglish/etc.)
    return lang, ('romanized' if script_style == 'romanized' else 'native')


def build_language_instruction(lang: str, reply_script: str) -> str:
    if lang == 'en' or lang not in LANGUAGE_BY_ID:
        return ''
    meta = LANGUAGE_BY_ID[lang]
    if reply_script == 'romanized':
        return (
            f"Respond in {meta['romanized_name']} ({meta['name']} written naturally using the English/Latin alphabet, "
            f"matching the user's conversational style). Keep all facts strictly grounded in <sources> and cite [1], [2]."
        )
    rtl_note = ' Use standard Urdu script (right-to-left).' if meta['rtl'] else ''
    return (
        f"Respond clearly in {meta['name']} ({meta['native_name']}) script.{rtl_note} "
        f"Keep all facts strictly grounded in <sources> and cite [1], [2]."
    )


async def _analyze_with_llm(
    message: str,
    allowed_languages: list[str],
    allow_romanized: bool,
    preferred_language: str | None = None,
    history: list[Any] | None = None,
) -> dict[str, Any] | None:
    openai_key = os.getenv('OPENAI_API_KEY')
    anthropic_key = os.getenv('ANTHROPIC_API_KEY')
    if not openai_key and not anthropic_key:
        return None

    lang_desc = ', '.join(
        f"{c} ({LANGUAGE_BY_ID[c]['name']} / {LANGUAGE_BY_ID[c]['romanized_name']})"
        for c in allowed_languages
        if c in LANGUAGE_BY_ID
    )
    pref_note = f" Preferred UI language hint: {preferred_language}." if preferred_language in VALID_LANGUAGE_CODES else ''
    system = (
        'You analyze user chat queries for a multilingual RAG chatbot. '
        f'Supported languages: {lang_desc}. Romanized input enabled: {allow_romanized}.{pref_note} '
        'If the user gives a follow-up (e.g. "malayalathil parayu", "hindi mein batao", "tell me more", "what is the price?"), '
        'resolve what topic from Recent dialogue they are referring to! '
        'Return strict JSON with keys: '
        '"language" (target reply language code from supported codes), '
        '"script_style" ("native" if native Indic/Urdu script or explicitly asked for that language like "malayalathil parayu", "romanized" if user wrote Romanized Manglish/Hinglish/etc. without requesting native script), '
        '"english_query" (standalone English search query resolving any history reference, e.g. "malayalathil parayu" after asking about Adarsh -> "Who is Adarsh?"), '
        '"search_keywords" (space-separated core English nouns/names + spelling variants, e.g. "Adarsh Aadarsh"), '
        '"native_query" (equivalent query in native script), '
        '"is_followup" (boolean true if referencing prior conversation turn), '
        '"intent" ("identity_question", "language_switch", "greeting", or "knowledge_query").'
    )
    history_lines = []
    for msg in (history or [])[-4:]:
        role = getattr(msg, 'role', None) or (msg.get('role') if isinstance(msg, dict) else 'user')
        content = getattr(msg, 'content', None) or (msg.get('content') if isinstance(msg, dict) else '')
        if content:
            history_lines.append(f'{role}: {str(content)[:280]}')
    history_block = ('Recent dialogue:\n' + '\n'.join(history_lines) + '\n\n') if history_lines else ''
    user_payload = f"{history_block}Latest message: {message[:1000]}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            if openai_key:
                resp = await client.post(
                    'https://api.openai.com/v1/chat/completions',
                    headers={'Authorization': f'Bearer {openai_key}'},
                    json={
                        'model': os.getenv('OPENAI_MODEL', 'gpt-4o-mini'),
                        'response_format': {'type': 'json_object'},
                        'messages': [
                            {'role': 'system', 'content': system},
                            {'role': 'user', 'content': user_payload},
                        ],
                        'temperature': 0.0,
                        'max_tokens': 180,
                    },
                )
                resp.raise_for_status()
                raw_json = resp.json()['choices'][0]['message']['content']
            else:
                resp = await client.post(
                    'https://api.anthropic.com/v1/messages',
                    headers={'x-api-key': anthropic_key, 'anthropic-version': '2023-06-01'},
                    json={
                        'model': os.getenv('ANTHROPIC_MODEL', 'claude-sonnet-4-5'),
                        'system': system + ' Reply with raw JSON only.',
                        'messages': [{'role': 'user', 'content': user_payload}],
                        'max_tokens': 180,
                    },
                )
                resp.raise_for_status()
                raw_json = ''.join(b.get('text', '') for b in resp.json().get('content', []))
        match = re.search(r'\{.*\}', raw_json, re.S)
        data = json.loads(match.group(0) if match else raw_json)
        if isinstance(data, dict):
            return data
    except Exception:
        return None
    return None


def _extract_prior_turn(history: list[Any] | None) -> tuple[str, str]:
    """Return `(last_substantive_user_query, last_assistant_answer)` from prior turns."""
    if not history:
        return '', ''
    last_assistant = ''
    last_user = ''
    for msg in reversed(history):
        role = getattr(msg, 'role', None) or (msg.get('role') if isinstance(msg, dict) else '')
        content = str(getattr(msg, 'content', None) or (msg.get('content') if isinstance(msg, dict) else '') or '').strip()
        if not content:
            continue
        if role == 'assistant' and not last_assistant:
            last_assistant = content
        elif role == 'user' and not last_user:
            # Skip previous pure switch/greeting turns when looking for substantive topic
            _, _, sw_only = detect_language_switch_request(content)
            st_kind, _, _ = detect_smalltalk(content)
            if not sw_only and not st_kind:
                last_user = content
        if last_assistant and last_user:
            break
    return last_user, last_assistant


async def analyze_multilingual_turn(
    message: str,
    lang_config: dict[str, Any] | None,
    *,
    feature_allowed: bool,
    preferred_language: str | None = None,
    history: list[Any] | None = None,
    bot_name: str = 'this assistant',
) -> dict[str, Any]:
    """Detect language/script, resolve language-switch/greetings/follow-ups, and build retrieval queries."""
    cfg = normalize_language_config(lang_config)
    clean_msg = (message or '').strip()
    base = {
        'enabled': False,
        'language': 'en',
        'script_style': 'native',
        'reply_language': 'en',
        'reply_script': 'native',
        'is_rtl': False,
        'english_query': clean_msg,
        'native_query': clean_msg,
        'search_queries': [clean_msg] if clean_msg else [],
        'intent': 'knowledge_query',
        'is_language_switch': False,
        'conversational_reply': '',
        'prior_assistant_answer': '',
        'cross_lingual': False,
        'system_instruction': '',
    }
    if not clean_msg:
        return base

    # Check smalltalk & language switch even cleanly against allowed languages
    smalltalk_kind, st_lang, st_script = detect_smalltalk(clean_msg, allowed_languages=cfg['languages'] if feature_allowed else ['en'])
    if smalltalk_kind and (feature_allowed or st_lang == 'en'):
        reply_lang = st_lang if (feature_allowed and cfg['enabled'] and st_lang in cfg['languages']) else 'en'
        reply_script = 'native' if reply_lang == 'en' else (st_script if cfg['romanized_reply_mode'] == 'match' else ('native' if cfg['romanized_reply_mode'] == 'native' else 'native'))
        return {
            **base,
            'enabled': bool(feature_allowed and cfg['enabled']),
            'language': st_lang,
            'script_style': st_script,
            'reply_language': reply_lang,
            'reply_script': reply_script,
            'is_rtl': bool(reply_lang == 'ur' and reply_script == 'native'),
            'intent': smalltalk_kind,
            'conversational_reply': localized_smalltalk_text(smalltalk_kind, bot_name, reply_lang, reply_script),
        }

    if not feature_allowed or not cfg['enabled']:
        return base

    allowed = cfg['languages']
    last_user_topic, last_assistant_answer = _extract_prior_turn(history)
    sw_lang, sw_script, is_switch_only = detect_language_switch_request(clean_msg, allowed_languages=allowed)

    native_lang, _ = detect_script_language(clean_msg)
    rom_lang, rom_conf = detect_romanized_language(clean_msg, allowed_languages=allowed) if cfg['allow_romanized'] else (None, 0.0)
    pref = preferred_language.strip().lower() if isinstance(preferred_language, str) else ''
    if pref not in allowed:
        pref = ''

    detected_lang = 'en'
    script_style = 'native'
    effective_source_msg = last_user_topic if (is_switch_only and last_user_topic) else clean_msg
    english_query = translate_query_offline(effective_source_msg, native_lang or rom_lang)
    native_query = effective_source_msg
    search_keywords = ''
    intent = 'language_switch' if is_switch_only else 'knowledge_query'

    if sw_lang:
        detected_lang = sw_lang
        script_style = sw_script
    elif native_lang and native_lang in allowed:
        detected_lang = native_lang
        script_style = 'native'
    elif rom_lang and rom_lang in allowed and rom_conf >= 0.15:
        detected_lang = rom_lang
        script_style = 'romanized'
    elif pref and pref != 'en':
        detected_lang = pref
        script_style = 'romanized' if not native_lang and clean_msg.isascii() else 'native'

    # If switch-only with no prior topic in conversation, respond helpfully in that language
    if is_switch_only and not last_user_topic and not last_assistant_answer:
        reply_lang, reply_script = (sw_lang or detected_lang), sw_script
        return {
            **base,
            'enabled': True,
            'language': reply_lang,
            'script_style': reply_script,
            'reply_language': reply_lang,
            'reply_script': reply_script,
            'is_rtl': bool(reply_lang == 'ur' and reply_script == 'native'),
            'intent': 'language_switch',
            'is_language_switch': True,
            'conversational_reply': localized_smalltalk_text('ready_prompt', bot_name, reply_lang, reply_script),
        }

    is_followup = bool(history and (_FOLLOWUP_RE.search(clean_msg) or is_switch_only))
    should_call_llm = bool(
        (os.getenv('OPENAI_API_KEY') or os.getenv('ANTHROPIC_API_KEY'))
        and (native_lang or rom_lang or pref or cfg['allow_romanized'] or sw_lang or is_followup)
    )
    if should_call_llm:
        llm_data = await _analyze_with_llm(
            clean_msg,
            allowed,
            cfg['allow_romanized'],
            preferred_language=pref or None,
            history=history,
        )
        if llm_data:
            if not sw_lang:
                cand_lang = str(llm_data.get('language') or '').strip().lower()
                if cand_lang in allowed:
                    detected_lang = cand_lang
                cand_script = str(llm_data.get('script_style') or '').strip().lower()
                if cand_script in ('native', 'romanized'):
                    if detected_lang == 'en':
                        script_style = 'native'
                    elif cfg['allow_romanized'] or cand_script == 'native':
                        script_style = cand_script
            eq = str(llm_data.get('english_query') or '').strip()
            nq = str(llm_data.get('native_query') or '').strip()
            sk = str(llm_data.get('search_keywords') or '').strip()
            if eq:
                english_query = eq
            if nq:
                native_query = nq
            if sk:
                search_keywords = sk
            cand_intent = str(llm_data.get('intent') or '').strip().lower()
            if not is_switch_only and cand_intent in ('identity_question', 'greeting', 'knowledge_query'):
                intent = cand_intent

    if _is_identity_question_multilingual(effective_source_msg, detected_lang):
        intent = 'identity_question'

    if sw_lang:
        # Honor explicit request such as "malayalathil parayu" (native Malayalam) or "manglish il parayu" (romanized)
        reply_language, reply_script = sw_lang, sw_script
    else:
        reply_language, reply_script = _choose_reply_style(detected_lang, script_style, cfg['romanized_reply_mode'])

    offline_translit = translate_query_offline(effective_source_msg, detected_lang)
    queries: list[str] = []
    for candidate in (effective_source_msg, clean_msg, english_query, search_keywords, offline_translit, native_query):
        val = (candidate or '').strip()
        if val and val not in queries:
            queries.append(val)

    sys_instr = build_language_instruction(reply_language, reply_script)
    if is_switch_only and sys_instr:
        sys_instr = (
            'The visitor asked you to repeat/translate the previous answer into their requested language. '
            + sys_instr
        )

    return {
        'enabled': True,
        'language': detected_lang,
        'script_style': script_style,
        'reply_language': reply_language,
        'reply_script': reply_script,
        'is_rtl': bool(reply_language == 'ur' and reply_script == 'native'),
        'english_query': english_query or effective_source_msg,
        'native_query': native_query or effective_source_msg,
        'search_queries': queries or [effective_source_msg],
        'intent': intent,
        'is_language_switch': is_switch_only,
        'conversational_reply': '',
        'prior_assistant_answer': last_assistant_answer if is_switch_only else '',
        'cross_lingual': bool(reply_language != 'en'),
        'system_instruction': sys_instr,
    }


def localized_abstain_text(kind: str, ml_ctx: dict[str, Any] | None) -> str:
    """Return localized abstention/moderation text matching reply language and script."""
    if not ml_ctx or not ml_ctx.get('enabled'):
        return _ABSTAIN_MESSAGES['en'].get(kind, _ABSTAIN_MESSAGES['en']['no_answer'])
    lang = ml_ctx.get('reply_language') or 'en'
    script = ml_ctx.get('reply_script') or 'native'
    if kind in ('blocked', 'moderation'):
        return _ABSTAIN_MESSAGES['en'][kind]
    if lang == 'en' or lang not in _ABSTAIN_MESSAGES:
        return _ABSTAIN_MESSAGES['en']['no_answer']
    key = 'romanized_no_answer' if script == 'romanized' else 'native_no_answer'
    return _ABSTAIN_MESSAGES[lang].get(key, _ABSTAIN_MESSAGES['en']['no_answer'])


def localized_identity_text(bot_name: str, description: str, ml_ctx: dict[str, Any] | None) -> str:
    """Return deterministic identity reply in English or user's detected Indian language/Romanized script."""
    name = (bot_name or 'this assistant').strip()
    desc = (description or '').strip()
    if not ml_ctx or not ml_ctx.get('enabled') or ml_ctx.get('reply_language') == 'en':
        if desc:
            return f"I'm {name}, an AI assistant. {desc}"
        return f"I'm {name}, an AI assistant. I answer questions using the knowledge sources connected to this agent."

    lang = ml_ctx.get('reply_language') or 'en'
    script = ml_ctx.get('reply_script') or 'native'
    templates: dict[str, tuple[str, str]] = {
        'hi': (
            f"मैं {name} हूँ, एक AI सहायक। {desc or 'मैं जुड़े हुए ज्ञान स्रोतों के आधार पर आपके प्रश्नों का उत्तर देता हूँ।'}",
            f"Main {name} hoon, ek AI assistant. {desc or 'Main connected knowledge sources ke hisaab se aapke sawaalon ke jawaab deta hoon.'}",
        ),
        'bn': (
            f"আমি {name}, একজন AI সহকারী। {desc or 'আমি সংযুক্ত নথিপত্রের ভিত্তিতে আপনার প্রশ্নের উত্তর দিই।'}",
            f"Ami {name}, ekjon AI assistant. {desc or 'Ami connected knowledge sources theke apnar proshner uttor di.'}",
        ),
        'te': (
            f"నేను {name}, ఒక AI సహాయకుడిని. {desc or 'జతచేసిన నాలెడ్జ్ సోర్సుల ఆధారంగా మీ ప్రశ్నలకు సమాధానమిస్తాను.'}",
            f"Nenu {name}, oka AI assistant ni. {desc or 'Connected knowledge sources aadharamga mee prashnalaku samadhanam istanu.'}",
        ),
        'ta': (
            f"நான் {name}, ஒரு AI உதவியாளர். {desc or 'இணைக்கப்பட்ட ஆவணங்களின் அடிப்படையில் உங்கள் கேள்விகளுக்கு பதிலளிக்கிறேன்.'}",
            f"Naan {name}, oru AI assistant. {desc or 'Connected knowledge sources adippadaiyil ungal kelvigalukku badhil alikkiren.'}",
        ),
        'ur': (
            f"میں {name} ہوں، ایک AI اسسٹنٹ۔ {desc or 'میں منسلک نالج سورسز کی بنیاد پر آپ کے سوالات کا جواب دیتا ہوں۔'}",
            f"Main {name} hoon, ek AI assistant. {desc or 'Main connected knowledge sources ki buniyad par aapke sawalon ke jawab deta hoon.'}",
        ),
        'ml': (
            f"ഞാൻ {name} ആണ്, ഒരു AI അസിസ്റ്റന്റ്. {desc or 'ബന്ധിപ്പിച്ച നോളജ് സോഴ്സുകളുടെ അടിസ്ഥാനത്തിൽ ഞാൻ നിങ്ങളുടെ ചോദ്യങ്ങൾക്ക് മറുപടി നൽകുന്നു.'}",
            f"Njan {name} aanu, oru AI assistant. {desc or 'Connected knowledge sources-il ninnum ningalude chodyangalkku marupadi tharunnu.'}",
        ),
        'kn': (
            f"ನಾನು {name}, ಒಂದು AI ಸಹಾಯಕ. {desc or 'ಸಂಪರ್ಕಿತ ಜ್ಞಾನ ಮೂಲಗಳ ಆಧಾರದ ಮೇಲೆ ನಿಮ್ಮ ಪ್ರಶ್ನೆಗಳಿಗೆ ಉತ್ತರಿಸುತ್ತೇನೆ.'}",
            f"Naanu {name}, ondu AI assistant. {desc or 'Connected knowledge sources aadharada mele nimma prashnegalige uttarisuttene.'}",
        ),
    }
    if lang in templates:
        native_txt, rom_txt = templates[lang]
        return rom_txt if script == 'romanized' else native_txt
    if desc:
        return f"I'm {name}, an AI assistant. {desc}"
    return f"I'm {name}, an AI assistant."
