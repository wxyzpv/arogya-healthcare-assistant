"""The shared retriever: one Chroma index used by both designs."""

import hashlib
import json
import re

import chromadb
from chromadb.config import Settings

from .config import RUNTIME

TOP_K = 5


LATEST = re.compile(r"\b(latest|most recent|newest|current|currently|now|this week|today)\b", re.I)
YEAR = re.compile(r"\b20\d\d\b")


def years_for(question, report_years):
    """Return the years to search, from dates the question states. None means all years."""
    named = {int(year) for year in YEAR.findall(question)}
    if named:
        # "Since 2024" and "from 2024 to 2026" cover the years in between and after.
        if re.search(r"\bsince\b", question, re.I):
            named |= {year for year in report_years if year >= min(named)}
        elif len(named) > 1:
            named |= set(range(min(named), max(named) + 1))
    elif LATEST.search(question):
        named = {max(report_years)}
    return sorted(named & set(report_years)) or None


class Retriever:
    def __init__(self, library, llm, path=RUNTIME / "chroma"):
        self.library, self.llm = library, llm
        settings = Settings(anonymized_telemetry=False)
        client = chromadb.PersistentClient(str(path), settings=settings) if path else chromadb.EphemeralClient(settings)
        passages = list(library.passages.values())
        # A change to any passage or the embedding model builds a new index.
        content = json.dumps([llm.embedding_model, [(item.id, item.text) for item in passages]])
        name = "arogya-" + hashlib.sha256(content.encode()).hexdigest()[:16]
        self.collection = client.get_or_create_collection(
            name, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )
        if self.collection.count() != len(passages):
            vectors, _ = llm.embed([item.text for item in passages])
            self.collection.upsert(
                ids=[item.id for item in passages], embeddings=vectors, documents=[item.text for item in passages],
                metadatas=[{"category": item.category, "date": str(item.date), "year": item.date.year} for item in passages],
            )

    def search(self, question, categories=None, k=TOP_K):
        """Return the top passages and the embedding cost, using date and category filters."""
        vectors, cost = self.llm.embed([question])
        years = years_for(question, {date.year for date in self.library.report_dates})
        filters = []
        if categories:
            filters.append({"category": {"$in": list(categories)}})
        if years:
            filters.append({"year": {"$in": years}})
        where = {"$and": filters} if len(filters) > 1 else filters[0] if filters else None
        found = self.collection.query(query_embeddings=vectors, n_results=k, where=where)
        return [self.library.passages[id] for id in found["ids"][0]], cost
