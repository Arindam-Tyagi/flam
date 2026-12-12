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
