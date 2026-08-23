"""Text preprocessing shared by the indexer, the query processor and Task 2.

The single most important property of this module: *documents and queries go
through exactly the same function*. If they diverge, a query term will never
match the indexed form of the same word and recall collapses.

Pipeline
--------
    raw text
      -> case folding
      -> unicode normalisation / de-accenting
      -> punctuation and digit-noise handling
      -> tokenisation
      -> stop-word removal
      -> POS-aware WordNet lemmatisation
      -> token list

NLTK resources are downloaded on first use. If NLTK or its corpora are
unavailable (offline machine, locked-down lab PC) the module falls back to a
regex tokeniser, a built-in stop-word list and a light suffix stripper so the
rest of the system keeps working.
"""
from __future__ import annotations

import re
import string
import unicodedata
from functools import lru_cache

# --------------------------------------------------------------------------- #
# NLTK bootstrap with graceful degradation
# --------------------------------------------------------------------------- #
_NLTK_OK = True
try:
    import nltk
    from nltk.corpus import stopwords, wordnet
    from nltk.stem import WordNetLemmatizer

    _REQUIRED = [
        ("corpora/stopwords", "stopwords"),
        ("corpora/wordnet", "wordnet"),
        ("tokenizers/punkt", "punkt"),
        ("tokenizers/punkt_tab", "punkt_tab"),
        ("taggers/averaged_perceptron_tagger", "averaged_perceptron_tagger"),
        ("taggers/averaged_perceptron_tagger_eng", "averaged_perceptron_tagger_eng"),
    ]
    for path, pkg in _REQUIRED:
        try:
            nltk.data.find(path)
        except LookupError:
            nltk.download(pkg, quiet=True)

    _LEMMATIZER = WordNetLemmatizer()
    _STOPWORDS = set(stopwords.words("english"))
except Exception:                                    # pragma: no cover
    _NLTK_OK = False
    _LEMMATIZER = None
    _STOPWORDS = set(
        """a about above after again against all am an and any are aren't as at be
        because been before being below between both but by can't cannot could
        couldn't did didn't do does doesn't doing don't down during each few for from
        further had hadn't has hasn't have haven't having he her here hers herself him
        himself his how i if in into is isn't it its itself let's me more most mustn't
        my myself no nor not of off on once only or other ought our ours ourselves out
        over own same shan't she should shouldn't so some such than that the their
        theirs them themselves then there these they this those through to too under
        until up very was wasn't we were weren't what when where which while who whom
        why with won't would wouldn't you your yours yourself yourselves""".split()
    )

# Domain stop words: words so common in this corpus they carry no discriminating
# power (every record is a Coventry publication, so "coventry" is near-useless).
DOMAIN_STOPWORDS = {"university", "coventry", "publication", "paper", "study"}

_PUNCT_TABLE = str.maketrans({c: " " for c in string.punctuation})
# Words, or bare 4-digit years (so "diabetes 2023" is a usable query).
_TOKEN_RE = re.compile(r"[a-z][a-z0-9\-']*|(?:19|20)\d{2}")


def strip_accents(text: str) -> str:
    """Fold accented characters to ASCII so 'Muñoz' matches 'Munoz'."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalise(text: str) -> str:
    """Case-fold, de-accent and strip punctuation. Returns a clean string."""
    if not text:
        return ""
    text = strip_accents(str(text)).lower()
    text = text.replace("'", "").replace("\u2019", "")
    text = text.translate(_PUNCT_TABLE)
    return re.sub(r"\s+", " ", text).strip()


def _wordnet_pos(tag: str):
    """Map a Penn Treebank POS tag to the WordNet constant the lemmatiser wants."""
    return {
        "J": wordnet.ADJ,
        "V": wordnet.VERB,
        "N": wordnet.NOUN,
        "R": wordnet.ADV,
    }.get(tag[0].upper(), wordnet.NOUN)


def _crude_lemma(token: str) -> str:
    """Fallback stemmer used only when WordNet is unavailable."""
    for suffix in ("ies", "sses", "ing", "ed", "es", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            base = token[: -len(suffix)]
            return base + "y" if suffix == "ies" else base
    return token


@lru_cache(maxsize=100_000)
def _lemmatise_cached(token: str, pos: str) -> str:
    return _LEMMATIZER.lemmatize(token, pos)


def tokenise(text: str, *, keep_stopwords: bool = False,
             min_length: int = 2) -> list[str]:
    """Full pipeline: raw text in, clean lemmatised tokens out."""
    cleaned = normalise(text)
    if not cleaned:
        return []

    if _NLTK_OK:
        raw_tokens = nltk.word_tokenize(cleaned)
    else:
        raw_tokens = _TOKEN_RE.findall(cleaned)

    tokens = [t for t in raw_tokens if _TOKEN_RE.fullmatch(t)]
    if not tokens:
        return []

    if _NLTK_OK:
        try:
            tagged = nltk.pos_tag(tokens)
            tokens = [
                _lemmatise_cached(tok, _wordnet_pos(tag)) for tok, tag in tagged
            ]
        except Exception:
            tokens = [_lemmatise_cached(tok, "n") for tok in tokens]
    else:
        tokens = [_crude_lemma(tok) for tok in tokens]

    stop = set() if keep_stopwords else _STOPWORDS | DOMAIN_STOPWORDS
    return [t for t in tokens if len(t) >= min_length and t not in stop]


def preprocess(text: str) -> str:
    """Same pipeline, returned as a space-joined string (for TF-IDF vectorisers)."""
    return " ".join(tokenise(text))


def extract_year(text: str) -> str | None:
    """Pull a 4-digit publication year out of a free-text date string."""
    match = re.search(r"(19|20)\d{2}", str(text or ""))
    return match.group(0) if match else None


if __name__ == "__main__":
    demo = "Co-producing Community Health Interventions for Older Adults' Wellbeing (2023)"
    print("raw       :", demo)
    print("normalised:", normalise(demo))
    print("tokens    :", tokenise(demo))
    print("nltk available:", _NLTK_OK)
