"""Rank distinct runbooks, then return each one's best matching passage."""

import re

from rank_bm25 import BM25Okapi

from payroll_triage.privacy import redact
from payroll_triage.systems import books, catalogue


def tokens(text):
    return re.findall(r"sv-[a-z]{3}-\d{4}|\w+", redact(text).lower())


class Index:
    def __init__(self, client=None):
        self.client = client
        self.passages = []
        docs = []
        for book in books().values():
            codes = " ".join(c + " " + catalogue().error_codes[c].message for c in book.error_codes)
            for p in book.passages:
                self.passages.append(p)
                docs.append(f"{book.title} {codes} {p.heading} {p.text}")
        self.bm25 = BM25Okapi([tokens(doc) for doc in docs])
        if client:
            self.vectors = client.embed(["search_document: " + d for d in docs]).vectors

    def search(self, query, k=5):
        scores = self.bm25.get_scores(tokens(query))
        if self.client:
            from sklearn.metrics.pairwise import cosine_similarity

            q = self.client.embed(["search_query: " + redact(query)]).vectors
            dense = cosine_similarity(q, self.vectors)[0]
            scores = sum(1 / (10 + (-s).argsort().argsort()) for s in (scores, dense))
        hits = {}
        for i in (-scores).argsort(kind="stable"):
            p = self.passages[i]
            hits.setdefault(p.id.split("#")[0], p)
            if len(hits) == k:
                break
        return list(hits.values())
