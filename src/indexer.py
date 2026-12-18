"""
Indexes frames into ChromaDB so we can search them later. Each description 
gets turned into a vector using a small local model, then stored with metadata. 
Lets us do natural language queries like "show truck events" without needing 
keywords — it just works.
"""

import os
from pathlib import Path
from typing import Dict, Any, List, Optional

import chromadb



EMBEDDING_MODEL = "all-MiniLM-L6-v2"   # 80 MB, downloads once, then cached
COLLECTION_NAME = "security_frames"


class FrameIndexer:
    """Store frame descriptions in ChromaDB and search them by meaning."""

    def __init__(self, persist_dir: str = "./chroma_db", encoder=None):
        self.persist_dir = persist_dir
        # Persist data to disk so it survives across sessions
        os.makedirs(self.persist_dir, exist_ok=True)
        self._client = chromadb.PersistentClient(path=self.persist_dir)

        # create or get the collection
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},   # cosine similarity for text
        )

        # use a local model — no API calls, no quota issues
        if encoder is None:
            from sentence_transformers import SentenceTransformer
            encoder = SentenceTransformer(EMBEDDING_MODEL)
        self._encoder = encoder

    # ──────────────────────────────────────────────
    # Write
    # ──────────────────────────────────────────────

    def index_frame(
        self,
        frame_id: int,
        description: str,
        metadata: Dict[str, Any],
    ) -> None:
        """Turn a frame into a vector and store it."""
        # clean up the metadata — ChromaDB is picky
        clean_meta: Dict[str, Any] = {}
        for k, v in metadata.items():
            if isinstance(v, list):
                clean_meta[k] = ", ".join(str(x) for x in v)
            elif v is None:
                clean_meta[k] = ""
            else:
                clean_meta[k] = str(v)

        embedding = self._encoder.encode(description).tolist()

        # upsert = update or insert, doesn't matter if we call it twice
        self._collection.upsert(
            ids=[str(frame_id)],
            embeddings=[embedding],
            documents=[description],
            metadatas=[clean_meta],
        )

    # ──────────────────────────────────────────────
    # Read
    # ──────────────────────────────────────────────

    def query(self, query_text: str, n_results: int = 5) -> Dict[str, Any]:
        """Search for frames by meaning — "show trucks" actually works."""
        try:
            total = self._collection.count()
            if total == 0:
                return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

            # can't ask for more results than we have
            actual_n = min(n_results, total)

            query_embedding = self._encoder.encode(query_text).tolist()
            return self._collection.query(
                query_embeddings=[query_embedding],
                n_results=actual_n,
            )
        except Exception:
            # if something breaks, just return nothing
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    def get_all_frames(self) -> Dict[str, Any]:
        """Get all the frames we've indexed."""
        return self._collection.get(include=["documents", "metadatas"])

    def count(self) -> int:
        """How many frames did we index."""
        try:
            return self._collection.count()
        except Exception:
            return 0

    def query_by_timerange(self, query_text: str, start_hour: int, end_hour: int, n_results: int = 5) -> Dict[str, Any]:
        """Search for frames by meaning AND time — filter to night or day."""
        # ask for extra results to filter down
        results = self.query(query_text, n_results=n_results * 3)

        filtered_ids = []
        filtered_docs = []
        filtered_metas = []
        filtered_distances = []

        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        ids = results.get("ids", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for doc_id, doc, meta, dist in zip(ids, docs, metas, distances):
            ts = meta.get("timestamp", "")
            if ts:
                try:
                    hour = int(ts.split(":")[0])
                    # night wraps around
                    if start_hour < end_hour:
                        if start_hour <= hour < end_hour:
                            filtered_ids.append(doc_id)
                            filtered_docs.append(doc)
                            filtered_metas.append(meta)
                            filtered_distances.append(dist)
                    else:  # Wraparound (night)
                        if hour >= start_hour or hour < end_hour:
                            filtered_ids.append(doc_id)
                            filtered_docs.append(doc)
                            filtered_metas.append(meta)
                            filtered_distances.append(dist)
                except (ValueError, IndexError):
                    pass

        return {
            "ids": [filtered_ids],
            "documents": [filtered_docs],
            "metadatas": [filtered_metas],
            "distances": [filtered_distances],
        }

    def format_results(self, results: Dict[str, Any]) -> str:
        """Pretty-print search results for humans."""
        docs  = results.get("documents", [[]])[0]
        metas = results.get("metadatas",  [[]])[0]

        if not docs:
            return "No matching frames found."

        lines = []
        for i, (doc, meta) in enumerate(zip(docs, metas), start=1):
            ts  = meta.get("timestamp", "?")
            loc = meta.get("location",  "?")
            obj = meta.get("objects",   "?")
            lines.append(f"  {i}. [{ts} | {loc}] Objects: {obj}\n     {doc[:120]}")

        return "\n".join(lines)
