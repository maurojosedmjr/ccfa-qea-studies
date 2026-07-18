"""
Chunk the scraped lesson/reference corpus (data/lessons.json) with chonkie's
LateChunker: embeds each full document once, then pools token embeddings per
chunk, so chunk vectors carry whole-document context instead of being
embedded in isolation.
"""
import json
from pathlib import Path

from chonkie import LateChunker

IN_PATH = Path("data/lessons.json")
OUT_PATH = Path("data/lesson_chunks.jsonl")

# modernbert-embed-base (chonkie's own default) supports an 8192-token context,
# comfortably covering whole lesson pages (~2-4k tokens) in one forward pass.
# all-MiniLM-L6-v2 caps at 256 tokens, so full-doc embedding would silently
# truncate and LateChunker would fall back to plain per-chunk embeddings,
# defeating the point of "late" (whole-document-context) chunking.
chunker = LateChunker(embedding_model="nomic-ai/modernbert-embed-base", chunk_size=400)


def main():
    docs = json.loads(IN_PATH.read_text())
    with OUT_PATH.open("w") as f:
        for doc in docs:
            chunks = chunker.chunk(doc["text"])
            for i, c in enumerate(chunks):
                f.write(
                    json.dumps(
                        {
                            "url": doc["url"],
                            "title": doc["title"],
                            "chunk_index": i,
                            "text": c.text,
                            "token_count": c.token_count,
                            "embedding": c.embedding.tolist(),
                        }
                    )
                    + "\n"
                )
            print(f"{doc['url']}: {len(chunks)} chunks")


if __name__ == "__main__":
    main()
