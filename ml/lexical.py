"""Keyword matching between a question and POI texts.

The two-tower model learns the general fit (kind of place, hours, budget, weather, company) but not
specific wishes such as a dish or a type of show. This index supplies that signal. It is built from
the current POIs, so places added by the admin are searchable immediately.
"""

from __future__ import annotations

import unicodedata
from typing import Any, Dict, List

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from ml.features import strip_accents

# Words that appear in most questions, whatever is being asked for
_VI_STOP_WORDS = set(
    """ai anh bạn bao biết buổi bọn các cái cần chỗ cho chị chơi có còn của cùng cũng đang đâu đây đến đêm đi địa để
    điểm được em gần gì giờ giúp hà hay hãy hỏi hôm khoảng không khu khung là lúc mà mấy mình mở một muốn muộn nào này
    nay nên ngày nghìn người nhất nhé nhỉ như những nội nơi ở ơi quán quận quanh ra rồi sau sáng tầm thể thì thích tìm tôi
    tối trong trời trưa từ tụi và vào vậy về với vực xin đồng nghiệp ngon ngồi ngắm nhóm bán ăn uống chiều khuya""".split()
)
_EN_STOP_WORDS = set(ENGLISH_STOP_WORDS) | set(
    """hanoi vietnam night evening tonight today tomorrow place places near nearby open late want like looking best good
    great nice pm am dinner please grab try local city""".split()
)


def _clean(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower()


def _document(poi: Dict[str, Any]) -> str:
    """Names and tags count more than the description, which is boilerplate for many places."""
    title = " . ".join([poi.get("name") or "", poi.get("name_en") or "", *poi.get("tags", [])]).replace("_", " ")
    description = f"{poi.get('description_vi') or ''} . {poi.get('description_en') or ''}"
    return _clean(f"{title} . {title} . {title} . {description}")


class LexicalIndex:
    def __init__(self, pois: List[Dict[str, Any]]):
        documents = [_document(p) for p in pois]
        self._ids = [p["id"] for p in pois]
        # Accents distinguish words ("phở" / "phố"), so they are only ignored when the question has none
        self._accented = self._fit(documents, _VI_STOP_WORDS | _EN_STOP_WORDS)
        folded_stop_words = {strip_accents(w) for w in _VI_STOP_WORDS} | _EN_STOP_WORDS
        self._folded = self._fit([strip_accents(d) for d in documents], folded_stop_words)

    @staticmethod
    def _fit(documents: List[str], stop_words: set[str]):
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2), sublinear_tf=True, stop_words=sorted(stop_words), token_pattern=r"(?u)\b[^\W\d_]{2,}\b"
        )
        return vectorizer, vectorizer.fit_transform(documents)

    def scores(self, question: str) -> Dict[str, float]:
        """Cosine similarity in [0, 1] for each POI id; 0 when no meaningful word is shared."""
        text = _clean(question)
        vectorizer, matrix = self._folded if strip_accents(text) == text else self._accented
        values = np.asarray((matrix @ vectorizer.transform([text]).T).todense()).ravel()
        return dict(zip(self._ids, values.tolist()))

    def knows(self, question: str) -> bool:
        """False when the question has specific words and none of them appears in any place."""
        text = _clean(question)
        vectorizer, _ = self._folded if strip_accents(text) == text else self._accented
        words = vectorizer.build_analyzer()(text)
        return not words or any(w in vectorizer.vocabulary_ for w in words)
