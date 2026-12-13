"""All settings and thresholds. Every value here is copied into manifest.json."""

# ---------- reader
# field names that can hold the text / the id (case-insensitive, first match wins)
TEXT_FIELDS = ["text", "content", "sentence", "body", "document", "article", "raw_content", "passage"]
ID_FIELDS = ["id", "doc_id", "docid", "_id", "uid", "uuid"]
PARQUET_BATCH_SIZE = 1000
JSON_CHUNK_CHARS = 1 << 20
MAX_RECORD_CHARS = 10_000_000   # a JSON array element longer than this is treated as broken

# ---------- language id
DEVANAGARI_MIN_SHARE = 0.5       # share of letters that must be Devanagari
HI_MIN_HINDI_WORD_SHARE = 0.08   # share of common Hindi words (separates Marathi, Nepali, Sanskrit)
HI_WORD_CHECK_MIN_WORDS = 20     # shorter texts skip the word check
HINDI_WORDS = [
    "है", "हैं", "था", "थी", "थे", "हो", "होता", "होती", "होते", "गया", "गई", "किया",
    "के", "का", "की", "को", "में", "से", "ने", "पर", "तक", "लिए", "साथ",
    "और", "भी", "ही", "तो", "कि", "जो", "यह", "वह", "ये", "वे", "इस", "उस", "इसके", "उसके",
    "नहीं", "मैं", "हम", "आप", "तुम", "अपने", "एक", "कुछ", "बहुत", "क्या", "कर", "रहा", "रही",
]

LATIN_MIN_SHARE = 0.5            # share of letters that must be a-z
HI_LATN_MIN_HITS = 1
HI_LATN_MIN_WORD_SHARE = 0.10    # share of romanised Hindi words needed for hi-Latn
# words that are also English ("to", "me", "is", "main", "jab", "tab") are left out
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

KEEP_LANGS = ["hi", "hi-Latn"]

# ---------- quality filters (checked in this order, first failing rule is the reason)
MIN_WORDS = 3                   # too_short
MOJIBAKE_MIN_HITS = 2           # garbled_encoding: at least this many markers
MOJIBAKE_MIN_PER_WORD = 0.3     # and at least this many per word
MOJIBAKE_MARKERS = ["à¤", "à¥", "Ã", "Â", "â€", "\ufffd"]
MARKUP_MIN_HITS = 3             # markup: at least this many tags
MARKUP_MAX_PER_WORD = 0.05      # and more than this many per word
MAX_SYMBOL_SHARE = 0.4          # mostly_symbols
MIN_WORDS_PER_URL = 5           # url_heavy
REPEAT_MIN_LINES = 6            # repeated_lines: only for texts with this many lines
MAX_DUP_LINE_CHAR_SHARE = 0.5   # share of characters in repeated lines

# ---------- dedup
SHINGLE_WORDS = 5
NUM_PERM = 128
MINHASH_SEED = 1
NEAR_DUP_THRESHOLD = 0.8

# ---------- eval set and contamination
EVAL_SIZE = {"hi": 170, "hi-Latn": 30}
EVAL_MAX_SHARE = 0.1            # never hold out more than 10% of a language
CROSS_SCRIPT_SHINGLE_WORDS = 3
CROSS_SCRIPT_MIN_SHARED = 5     # 3 was too loose ("ek se ek hai" matched a car article)
CROSS_SCRIPT_MIN_CONTAINMENT = 0.5
BORDERLINE_MIN_SCORE = 0.3      # below the cut-off but above this: listed for review

# ---------- output
CLEAN_PART_MAX_DOCS = 100_000
