#!/usr/bin/env python3
"""
rag_aapl.py

Simple RAG over AAPL SEC filings:

- Loads 10-Q and 10-K HTML files from: StockAnalysis/AAPL/10-Q_Filings, 10-K_Filings
- Extracts text, chunks it, embeds with a Hugging Face sentence-transformer
- Builds a FAISS index
- Uses a Hugging Face LLM for answer generation with retrieved context

Requirements (install in your venv):

    pip install beautifulsoup4 lxml sentence-transformers faiss-cpu transformers accelerate

You may also want:
    pip install torch   # or follow HF install instructions for GPU/CPU
"""

import os
import glob
import textwrap

from typing import List, Tuple

import numpy as np
from bs4 import BeautifulSoup

from sentence_transformers import SentenceTransformer
import faiss

from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline


########################################
# CONFIG
########################################

# Base dir for your project (this script is assumed to live at project root)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Path to AAPL filings
AAPL_BASE = os.path.join(BASE_DIR, "StockAnalysis", "AAPL")
TEN_Q_DIR = os.path.join(AAPL_BASE, "10-Q_Filings")
TEN_K_DIR = os.path.join(AAPL_BASE, "10-K_Filings")

# Embedding model (lightweight, good default)
EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# LLM model (pick any HF causal LM that fits your machine)
# Examples:
#   "microsoft/Phi-3-mini-4k-instruct"
#   "HuggingFaceH4/zephyr-7b-beta"    (needs GPU / more RAM)
#   "google/gemma-2-2b-it"
LLM_MODEL_NAME = "microsoft/Phi-3-mini-4k-instruct"

# Chunking
CHUNK_SIZE = 800       # characters
CHUNK_OVERLAP = 200    # characters
TOP_K = 5              # number of chunks to retrieve


########################################
# FILE LOADING / TEXT CLEANING
########################################

def find_filing_paths() -> List[str]:
    """Return list of all AAPL 10-Q and 10-K HTML filing paths."""
    paths = []
    for d in [TEN_Q_DIR, TEN_K_DIR]:
        if os.path.isdir(d):
            paths.extend(sorted(glob.glob(os.path.join(d, "*.html"))))
    return paths


def html_to_text(html_content: str) -> str:
    """Convert HTML to cleaned text."""
    soup = BeautifulSoup(html_content, "lxml")
    # Remove scripts and styles
    for tag in soup(["script", "style", "noscript"]):
        tag.extract()
    text = soup.get_text(separator=" ")
    # Collapse whitespace
    text = " ".join(text.split())
    return text


def load_all_text_chunks() -> Tuple[List[str], List[str]]:
    """
    Load, parse, and chunk all AAPL filings.

    Returns:
        chunks: list of text chunks
        metadatas: list of metadata strings (e.g., filename + range)
    """
    filing_paths = find_filing_paths()
    if not filing_paths:
        raise RuntimeError(f"No filings found under: {TEN_Q_DIR} or {TEN_K_DIR}")

    chunks = []
    metadatas = []

    for path in filing_paths:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            html = f.read()
        text = html_to_text(html)
        # Chunk the text
        start = 0
        length = len(text)
        while start < length:
            end = min(start + CHUNK_SIZE, length)
            chunk = text[start:end]
            chunks.append(chunk)
            metadatas.append(f"{os.path.basename(path)} [{start}:{end}]")
            start = end - CHUNK_OVERLAP  # overlap for context
            if start < 0:
                start = 0

    return chunks, metadatas


########################################
# EMBEDDINGS + FAISS INDEX
########################################

class RAGIndex:
    def __init__(self, embed_model_name: str = EMBED_MODEL_NAME):
        self.embed_model = SentenceTransformer(embed_model_name)
        self.index = None  # FAISS index
        self.chunks: List[str] = []
        self.metadatas: List[str] = []

    def build(self, chunks: List[str], metadatas: List[str]) -> None:
        """Build FAISS index from text chunks."""
        self.chunks = chunks
        self.metadatas = metadatas

        print(f"[RAGIndex] Embedding {len(chunks)} chunks with {EMBED_MODEL_NAME}...")
        embeddings = self.embed_model.encode(chunks, batch_size=32, show_progress_bar=True)
        embeddings = np.array(embeddings, dtype="float32")

        dim = embeddings.shape[1]
        self.index = faiss.IndexFlatIP(dim)  # cosine-ish if we L2-normalize
        # normalize
        faiss.normalize_L2(embeddings)
        self.index.add(embeddings)
        print(f"[RAGIndex] FAISS index built with {self.index.ntotal} vectors.")

    def retrieve(self, query: str, top_k: int = TOP_K) -> List[Tuple[str, str]]:
        """Return top-k (chunk, metadata) pairs for a query."""
        if self.index is None:
            raise RuntimeError("Index is not built yet.")

        q_emb = self.embed_model.encode([query])
        q_emb = np.array(q_emb, dtype="float32")
        faiss.normalize_L2(q_emb)
        distances, indices = self.index.search(q_emb, top_k)

        results = []
        for idx in indices[0]:
            if idx == -1:
                continue
            results.append((self.chunks[idx], self.metadatas[idx]))
        return results


########################################
# LLM WRAPPER
########################################

class RAGLLM:
    def __init__(self, model_name: str = LLM_MODEL_NAME, device: str = None):
        print(f"[RAGLLM] Loading LLM: {model_name} ...")
        # Let HF auto-detect device if not provided
        self.generator = pipeline(
            "text-generation",
            model=model_name,
            tokenizer=model_name,
            device=device  # can be -1 (CPU), or 0 for GPU; if None HF chooses
        )
        print("[RAGLLM] LLM loaded.")

    def answer(self, question: str, context_chunks: List[Tuple[str, str]], max_new_tokens: int = 256) -> str:
        """
        Generate an answer to `question` using retrieved context.

        context_chunks: list of (text, metadata)
        """
        context_texts = [c for c, _ in context_chunks]
        context_block = "\n\n---\n\n".join(context_texts)

        prompt = f"""You are a financial analyst specializing in SEC 10-Q and 10-K filings.

You are given context from AAPL (Apple Inc.) filings. Use ONLY this context to answer the question.
If the answer is not contained in the context, say you don't know and do not hallucinate numbers.

Context:
{context_block}

Question:
{question}

Answer clearly and concisely in 2–5 paragraphs, referencing the context where useful.
"""

        outputs = self.generator(
            prompt,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            temperature=0.2,
        )
        # For text-generation pipeline, the answer is in outputs[0]["generated_text"]
        full_text = outputs[0]["generated_text"]
        # Strip the prompt if model echoes it
        if full_text.startswith(prompt):
            answer = full_text[len(prompt):].strip()
        else:
            answer = full_text.strip()
        return answer


########################################
# MAIN CLI LOOP
########################################

def main():
    print("=== AAPL RAG Demo ===")
    print(f"Loading filings from:\n  {TEN_Q_DIR}\n  {TEN_K_DIR}")

    chunks, metadatas = load_all_text_chunks()
    print(f"Loaded {len(chunks)} chunks from AAPL filings.")

    rag_index = RAGIndex()
    rag_index.build(chunks, metadatas)

    rag_llm = RAGLLM()

    print("\nYou can now ask questions about AAPL's SEC filings.")
    print("Example questions:")
    print("  - What trends do you see in AAPL's revenue and profitability?")
    print("  - How has management described key risks recently?")
    print("  - What does AAPL say about liquidity and cash position?")
    print("Type 'exit' or 'quit' to stop.\n")

    while True:
        try:
            question = input("Q: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting...")
            break

        if question.lower() in {"exit", "quit"}:
            print("Goodbye.")
            break
        if not question:
            continue

        # Retrieve context
        retrieved = rag_index.retrieve(question, top_k=TOP_K)
        print(f"[RAG] Retrieved {len(retrieved)} chunks from index.\n")

        # Generate answer
        answer = rag_llm.answer(question, retrieved)
        print("\n" + "-" * 80)
        print(textwrap.fill(answer, width=100))
        print("-" * 80 + "\n")


if __name__ == "__main__":
    main()
