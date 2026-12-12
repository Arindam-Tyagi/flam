"""Filters must drop junk but keep legitimate-but-unusual text."""

from pipeline.filters import check_quality

# ----- must survive

def test_short_proverb_survives():
    assert check_quality("अधजल गगरी छलकत जाय") is None


def test_doha_survives():
    doha = "बुरा जो देखन मैं चला, बुरा न मिलिया कोय।\nजो दिल खोजा आपना, मुझसा बुरा न कोय॥"
    assert check_quality(doha) is None


def test_poem_with_refrain_survives():
    poem = "\n".join([
        "चलो चलें उस पार", "जहाँ खिले हैं फूल",
        "चलो चलें उस पार", "जहाँ बहे है नदी",
        "चलो चलें उस पार", "जहाँ न हो कोई भूल",
        "चलो चलें उस पार",
    ])
    assert check_quality(poem) is None


def test_table_of_numbers_survives():
    table = "\n".join([
        "वर्ष | जनसंख्या | साक्षरता",
        "1991 | 8,46,421 | 52.2%",
        "2001 | 10,28,737 | 64.8%",
        "2011 | 12,10,854 | 74.0%",
    ])
    assert check_quality(table) is None


def test_short_hinglish_tweet_survives():
    assert check_quality("@friend bhai so ja") is None

# ----- must be dropped

def test_single_word_is_too_short():
    assert check_quality("नमस्ते") == "too_short"


def test_mojibake_is_dropped():
    assert check_quality("à¤\u00adà¤¾à¤°à¤¤ à¤à¤• à¤¦à¥‡à¤¶ à¤¹à¥ˆ") == "garbled_encoding"


def test_html_markup_is_dropped():
    html = "<div class='x'><p>भारत</p><br/><span>एक देश</span></div>"
    assert check_quality(html) == "markup"


def test_symbol_junk_is_dropped():
    assert check_quality("*** ### ===>>> ||| ~~~ !!! @@@ भारत") == "mostly_symbols"


def test_url_spam_is_dropped():
    assert check_quality("sasta loan yahan https://spam.example.com/a?b=c https://spam.example.com/d") == "url_heavy"


def test_boilerplate_repeated_lines_are_dropped():
    page = "\n".join(["यहाँ क्लिक करें और सब्सक्राइब करें"] * 8 + ["समाचार"])
    assert check_quality(page) == "repeated_lines"


# ----- cases found with tools/inspect_drops.py on the real data

def test_tweet_with_long_ellipsis_survives():
    assert check_quality("4 pm toh ho gaya abhi taak...........! :(") is None


def test_tweet_quoting_one_link_survives():
    tweet = "Yaar, koi ye bata do ke yeh ladki hai kaun? https://twitter.com/someone/status/733178336147562496"
    assert check_quality(tweet) is None


def test_tweet_with_one_garbled_emoji_survives():
    assert check_quality("Fazool batein kr rahi hai yaar \u00c3\u00b0\u00c5\u00b8\u00cb\u0153\u00c2\u00a1") is None


def test_wiki_table_with_repeated_cells_survives():
    rows = ["भारत ने इन खेलों में कुल 64 पदक जीते और पदक तालिका में पाँचवें स्थान पर रहा।"]
    for sport in ["कुश्ती", "निशानेबाज़ी", "मुक्केबाज़ी", "भारोत्तोलन", "बैडमिंटन"]:
        rows += [sport, "1", "0", "0", "1"]
    assert check_quality("\n".join(rows)) is None
