from pipeline.langid import detect_language


def test_hindi_with_english_words_is_hi():
    assert detect_language("मैंने कल नया laptop खरीदा और वह बहुत fast है।") == "hi"


def test_short_proverb_is_hi():
    assert detect_language("अधजल गगरी छलकत जाय") == "hi"


def test_hinglish_is_hi_latn():
    assert detect_language("yaar aaj office nahi jaana hai, bahut thak gaya hoon") == "hi-Latn"
    assert detect_language("@friend bhai so ja") == "hi-Latn"


def test_english_is_en():
    assert detect_language("The meeting has been moved to Monday at the main office.") == "en"


def test_marathi_paragraph_is_other():
    marathi = ("महाराष्ट्र हे भारतातील एक राज्य आहे. मुंबई ही महाराष्ट्राची राजधानी आहे आणि ते देशातील "
               "सर्वात मोठे शहर आहे. राज्यात अनेक ऐतिहासिक किल्ले आहेत आणि येथील लोक मराठी भाषा बोलतात. "
               "पुणे हे शिक्षणाचे माहेरघर म्हणून ओळखले जाते.")
    assert detect_language(marathi) == "other"


def test_no_letters_or_other_script_is_other():
    assert detect_language("2001 2011 2021 ... 45.6%") == "other"
    assert detect_language("یہ ایک اردو جملہ ہے") == "other"


def test_vowel_signs_count_so_mixed_text_is_judged_fairly():
    # More Devanagari than Latin when vowel signs (matras) are counted; without them,
    # the Latin part would win because every Latin vowel is a letter.
    text = ("जो सुबह देखता हूँ शाम को लिखता हूँ रात में इत्मीनान करता हूँ "
            "maaf kijiyega aage se dhyan dunga")
    assert detect_language(text) == "hi"
