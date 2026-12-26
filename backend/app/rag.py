import difflib
import os
import re

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BACKEND_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOWLEDGE_FOLDER = os.path.join(BACKEND_FOLDER, "knowledge")


def split_into_chunks(text, max_chars=500):
    if max_chars <= 0:
        raise ValueError("max_chars must be greater than 0")

    # Paragraphs are separated by a blank line
    paragraphs = []
    for part in text.split("\n\n"):
        if part.strip() != "":
            paragraphs.append(part.strip())

    chunks = []
    current = ""

    for paragraph in paragraphs:
        if current == "":
            current = paragraph
        elif len(current) + len(paragraph) + 2 <= max_chars:
            current = current + "\n\n" + paragraph
        else:
            chunks.append(current)
            current = paragraph

    if current != "":
        chunks.append(current)

    return chunks


def load_chunks(folder=KNOWLEDGE_FOLDER, max_chars=500):
    chunks = []

    for filename in sorted(os.listdir(folder)):
        if not filename.endswith(".md"):
            continue

        with open(os.path.join(folder, filename), encoding="utf-8") as file:
            text = file.read()

        pieces = split_into_chunks(text, max_chars)
        for number, piece in enumerate(pieces):
            chunks.append({
                "id": filename + "#" + str(number),
                "source": filename,
                "text": piece,
            })

    return chunks


# ---------- Searching ----------
# Hybrid search: word matching (with simple stemming and a few synonyms) plus
# character matching, which still works when a word is misspelled.

# Extra words added to a question when it contains the pattern. They connect everyday
# wording to the words the notes use.
EXPANSIONS = [
    (r"rainy day|sudden expense|unexpected expense", "emergency fund"),
    (r"repay|instal?lment", "emi loan"),
    (r"salary|paycheck|wages?", "income"),
    (r"overspend|spend(ing)? too much", "budget limit expenses"),
    (r"borrow", "loan debt"),
]

WORD_WEIGHT = 1.0
CHAR_WEIGHT = 0.5
SUBLINEAR = True


def stem(word):
    """Very small stemmer: loans -> loan, saving -> sav, saves -> sav."""
    for _ in range(2):
        if len(word) <= 3:
            break
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
            continue
        for suffix in ("ing", "ed", "es", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[: -len(suffix)]
                break
        else:
            break
    if word.endswith("e") and len(word) > 4:
        word = word[:-1]
    return word


def analyze(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [stem(w) for w in words if w not in ENGLISH_STOP_WORDS and len(w) > 1]


def expand_question(question):
    lowered = question.lower()
    extra = [words for pattern, words in EXPANSIONS if re.search(pattern, lowered)]
    return question + " " + " ".join(extra) if extra else question


class SearchIndex:
    """Built once for a list of chunks, then reused for every question."""

    def __init__(self, chunks):
        self.chunks = chunks
        texts = [chunk["text"] for chunk in chunks]
        self.words = TfidfVectorizer(analyzer=analyze, sublinear_tf=SUBLINEAR)
        self.word_matrix = self.words.fit_transform(texts)
        self.chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self.char_matrix = self.chars.fit_transform(texts)
        self.chunk_words = [set(analyze(text)) for text in texts]

    def scores(self, question):
        expanded = expand_question(question)
        word_scores = cosine_similarity(self.words.transform([expanded]), self.word_matrix)[0]
        char_scores = cosine_similarity(self.chars.transform([question.lower()]), self.char_matrix)[0]
        return WORD_WEIGHT * word_scores + CHAR_WEIGHT * char_scores

    def coverage(self, question, index):
        """Share of the question's words found in the chunk (original or expanded wording).

        A word also counts when it is almost the same as a word in the chunk, so a typo
        such as "intrest" still matches "interest".
        """
        chunk_words = self.chunk_words[index]
        best = 0.0
        for text in (question, expand_question(question)):
            words = set(analyze(text))
            if not words:
                continue
            found = 0
            for word in words:
                if word in chunk_words or difflib.get_close_matches(word, chunk_words, n=1, cutoff=0.8):
                    found += 1
            best = max(best, found / len(words))
        return best


_indexes = {}


def get_index(chunks):
    key = tuple((chunk["id"], chunk["text"]) for chunk in chunks)
    if key not in _indexes:
        if len(_indexes) >= 8:
            _indexes.clear()
        _indexes[key] = SearchIndex(chunks)
    return _indexes[key]


def search_chunks(question, chunks, top_k=3, min_score=0.1, min_coverage=0.0):
    if question.strip() == "" or len(chunks) == 0:
        return []

    index = get_index(chunks)
    scores = index.scores(question)
    ranked = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)

    results = []
    for i in ranked[:top_k]:
        coverage = index.coverage(question, i)
        if scores[i] >= min_score and coverage >= min_coverage:
            results.append({
                "id": chunks[i]["id"],
                "source": chunks[i]["source"],
                "text": chunks[i]["text"],
                "score": round(float(scores[i]), 3),
                "coverage": round(coverage, 2),
            })
    return results