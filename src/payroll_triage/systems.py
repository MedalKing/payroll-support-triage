"""Label-free ticket boundary and offline systems."""

import re
from functools import cache

from pydantic import BaseModel, ConfigDict, Field

from payroll_triage.catalogue import load_catalogue
from payroll_triage.eval_data import load_eval_split
from payroll_triage.kb import load_runbooks
from payroll_triage.schemas import (
    Case,
    ChecklistStep,
    Language,
    NonEmptyStr,
    RankedCause,
    TriageResult,
)


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_max_length=12000)
    language: Language = "en"
    subject: NonEmptyStr
    body: NonEmptyStr
    error_messages: list[NonEmptyStr] = Field(default_factory=list, max_length=50)
    log_lines: list[NonEmptyStr] = Field(default_factory=list, max_length=100)

    @classmethod
    def from_case(cls, case: Case):
        return cls(**case.model_dump(include=set(cls.model_fields)))

    def text(self):
        return "\n".join([self.subject, self.body, *self.error_messages, *self.log_lines])


catalogue = cache(load_catalogue)
books = cache(load_runbooks)


def unknown(reason):
    return TriageResult(unknown=True, unknown_reason=reason)


def ranked(rows):
    causes = [
        RankedCause(cause_id=cid, confidence=float(score), evidence=[evidence])
        for cid, score, evidence in rows
    ]
    if not causes:
        return unknown("No matching catalogue code.")
    check = books()["RB-" + causes[0].cause_id].passages[1]
    return TriageResult(causes=causes, steps=[ChecklistStep(citation=check.id, text=check.text)])


def rules(ticket: Ticket) -> TriageResult:
    codes = re.findall(r"\bSV-[A-Z]{3}-[1-5]\d{3}\b", ticket.text().upper())
    matches = {}
    for code in codes:
        for cause in catalogue().causes.values():
            if code in cause.error_codes:
                matches.setdefault(cause.id, code)
    return ranked([(cid, 1 / len(matches), code) for cid, code in matches.items()][:3])


def train(exclude=frozenset()):
    """Only dev labels enter fitting, including vectorizer vocabulary and IDF."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    model = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
        LogisticRegression(alpha=1 / 12, max_iter=500, random_state=42),
    )
    examples = [
        (Ticket.from_case(x.case).text(), cid)
        for x in load_eval_split("dev")
        if x.case.id not in exclude
        for cid in (x.case.cause_ids or ["unknown"])
    ]
    texts, labels = zip(*examples, strict=True)
    model.fit(texts, labels)

    def predict(ticket):
        probs = model.predict_proba([ticket.text()])[0]
        if model.classes_[probs.argmax()] == "unknown":
            return unknown("Classifier favours out of scope.")
        features = model[0].get_feature_names_out()
        vector = model[0].transform([ticket.text()])
        rows = []
        for i in probs.argsort()[::-1]:
            if model.classes_[i] == "unknown":
                continue
            weights = vector.multiply(model[1].coef_[i]).tocsr()
            if not weights.nnz:
                return unknown("No known terms.")
            terms = features[weights.indices[weights.data.argsort()[::-1][:3]]]
            rows.append((str(model.classes_[i]), probs[i], ", ".join(terms)))
            if len(rows) == 3:
                break
        return ranked(rows)

    return predict
