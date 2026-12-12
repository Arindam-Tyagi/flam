"""All pipeline settings and thresholds live here, so they are easy to change.

Every value in this file is copied into manifest.json on each run.
"""

# ---------------------------------------------------------------- reader
# Field names that may hold the document text, in priority order.
# Matching is case-insensitive, so "Sentence" (PHINC's CSV column) matches "sentence".
TEXT_FIELDS = ["text", "content", "sentence", "body", "document", "article", "raw_content", "passage"]

# Field names that may hold the source's own document id, in priority order.
ID_FIELDS = ["id", "doc_id", "docid", "_id", "uid", "uuid"]

# How a .txt file is split into documents:
#   "line"      -> every non-blank line is one document
#   "paragraph" -> documents are separated by blank lines (keeps poems together)
TXT_DOC_MODE = "line"

# Parquet files are read this many rows at a time (memory stays small).
PARQUET_BATCH_SIZE = 1000

# Bytes read at a time when streaming a JSON array file.
JSON_CHUNK_CHARS = 1 << 20

# A single record longer than this (in characters) is given up on as broken.
# Protects memory when a JSON array has an unclosed element, or a txt
# paragraph never ends.
MAX_RECORD_CHARS = 10_000_000

# ---------------------------------------------------------------- language id
# Only letters are counted (digits, punctuation, emoji are ignored).
# If at least this share of letters is Devanagari, the text is Devanagari-script.
DEVANAGARI_MIN_SHARE = 0.5
# Marathi, Nepali and Sanskrit are also written in Devanagari. A Devanagari text is
# labelled "hi" only if at least this share of its words are common Hindi words.
# On our data, real Hindi (old Braj/Awadhi verse, list-like articles) starts around 0.05;
# a Marathi paragraph scores about 0.06. Below 0.05 it is mostly records, Gujarati-ish verse, Nepali.
HI_MIN_HINDI_WORD_SHARE = 0.08
# Texts shorter than this many words skip the word check (a 4-word proverb like
# "अधजल गगरी छलकत जाय" has no function words but is Hindi).
HI_WORD_CHECK_MIN_WORDS = 20
HINDI_WORDS = [
    "है", "हैं", "था", "थी", "थे", "हो", "होता", "होती", "होते", "गया", "गई", "किया",
    "के", "का", "की", "को", "में", "से", "ने", "पर", "तक", "लिए", "साथ",
    "और", "भी", "ही", "तो", "कि", "जो", "यह", "वह", "ये", "वे", "इस", "उस", "इसके", "उसके",
    "नहीं", "मैं", "हम", "आप", "तुम", "अपने", "एक", "कुछ", "बहुत", "क्या", "कर", "रहा", "रही",
]

# If at least this share of letters is Latin (a-z), the text is Latin-script:
# "hi-Latn" if enough words are common romanised Hindi words, otherwise "en".
LATIN_MIN_SHARE = 0.5
HI_LATN_MIN_HITS = 1
HI_LATN_MIN_WORD_SHARE = 0.10
# English look-alikes ("to", "me", "is", "us", "main", "the", "tab", "jab") are left out on purpose.
ROMAN_HINDI_WORDS = [
    "hai", "hain", "h", "nahi", "nahin", "nhi", "kya", "kyu", "kyun", "kyon", "mein", "mai", "aur",
    "ka", "ki", "ke", "ko", "se", "pe", "ho", "tha", "thi", "bhi", "yeh", "ye", "woh", "wo",
    "kaise", "kaisa", "kuch", "sab", "bahut", "bahot", "bohot", "acha", "accha", "achha",
    "haan", "ji", "kar", "karo", "karna", "karte", "raha", "rahe", "rahi", "gaya", "gayi",
    "hum", "tum", "aap", "apna", "apne", "mera", "meri", "mere", "tera", "teri", "tere",
    "koi", "kab", "kahan", "kaha", "agar", "lekin", "sirf", "abhi", "phir", "fir",
    "bhai", "yaar", "matlab", "wala", "wali", "wale", "hota", "hoti", "hote", "diya", "liya",
    "kiya", "toh", "hoga", "hogi", "saath", "sath", "pata", "kaun", "kitna", "zyada", "jo", "ab",
    "par", "na", "ja", "jaa", "jaiye", "baat", "kaafi", "zaroor", "lag", "lagta", "lagti", "kitne",
    "kitni", "yahi", "wahi", "kyunki", "chahiye", "dekho", "dekh", "bolo", "bol", "chalo", "hua", "hui",
    "unka", "unki", "uska", "uski", "iska", "iski", "inko", "unko", "mujhe", "tujhe", "tumhe",
    "hamara", "hamari", "tumhara", "aaj", "kal", "sahi", "galat", "bas", "dil", "pyaar", "nai",
]

# Languages kept for training. Everything else is dropped at the language stage.
KEEP_LANGS = ["hi", "hi-Latn"]

# ---------------------------------------------------------------- quality filters
# Each rule has its own reason code in the ledger. Checked in this order; first hit wins.
MIN_WORDS = 3                 # too_short: fewer words than this (a 4-word proverb survives)
MOJIBAKE_MIN_HITS = 2         # garbled_encoding: at least this many mojibake markers ...
MOJIBAKE_MIN_PER_WORD = 0.3   # ... and at least this many per word (a tweet with one garbled
                              #     emoji or a "Â â€¦" tail is kept; fully garbled text is not)
MOJIBAKE_MARKERS = ["à¤", "à¥", "Ã", "Â", "â€", "\ufffd"]   # UTF-8 read as Latin-1, replacement char
MARKUP_MIN_HITS = 3           # markup: at least this many HTML/wiki markup pieces ...
MARKUP_MAX_PER_WORD = 0.05    # ... and more than this many per word
MAX_SYMBOL_SHARE = 0.4        # mostly_symbols: share of non-space chars that are not letters/digits
                              #     (runs like "........" count as one character)
MIN_WORDS_PER_URL = 5         # url_heavy: fewer real words than this per link (a tweet quoting
                              #     one link is kept; "cheap loan <url> <url>" is not)
REPEAT_MIN_LINES = 6          # repeated_lines: only checked for texts with this many lines ...
MAX_DUP_LINE_CHAR_SHARE = 0.5 # ... dropped if more than this share of characters is in lines that
                              #     repeat an earlier line (repeated short table cells like "0" barely count)

# ---------------------------------------------------------------- deduplication
# Exact: sha1 of the comparison key. Near: MinHash + LSH on word 5-gram shingles.
SHINGLE_WORDS = 5
NUM_PERM = 128                # number of MinHash permutations (fixed)
MINHASH_SEED = 1              # fixed seed, so the same text always gets the same MinHash
NEAR_DUP_THRESHOLD = 0.8      # estimated Jaccard similarity at or above this = near-duplicate

# ---------------------------------------------------------------- eval set + contamination
# Held-out eval items per language: the kept docs with the lowest sha1(doc id).
EVAL_SIZE = {"hi": 170, "hi-Latn": 30}
# ... but never more than this share of a language's docs (so a tiny input keeps training data).
EVAL_MAX_SHARE = 0.1
# Cross-script check: a Devanagari eval item is transliterated to Latin and reduced to a
# "consonant skeleton" (no vowels, no nasal marks, repeated letters collapsed), then compared
# with hi-Latn training docs on word 3-grams of that skeleton.
CROSS_SCRIPT_SHINGLE_WORDS = 3
CROSS_SCRIPT_MIN_SHARED = 5        # at least this many shared 3-grams (3 let "ek se ek hai iss desh
                                   # mein!" match a car-news article on "k s k h": too loose) ...
CROSS_SCRIPT_MIN_CONTAINMENT = 0.5 # ... covering at least this share of the training doc's 3-grams
# Candidates scoring at least this (but below the cut-off) are listed for manual review.
BORDERLINE_MIN_SCORE = 0.3

# ---------------------------------------------------------------- outputs
CLEAN_PART_MAX_DOCS = 100_000      # clean/part-00000.jsonl.gz, part-00001, ...
