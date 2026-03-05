"""
rag_engine.py — Retrieval-Augmented Generation engine.

Orchestrates the full pipeline: ingest → parse → chunk → embed → store,
and handles user queries via semantic search + Gemini LLM reasoning.
Includes Mermaid diagram and Google Imagen architecture image generation.
"""

from __future__ import annotations

import base64
import io
import os
import json
from pathlib import Path

import requests
from dotenv import load_dotenv
from google import genai

from .repo_loader import RepoLoader
from .file_parser import FileParser
from .chunker import CodeChunker, CodeChunk
from .embedder import CodeEmbedder
from .vector_store import VectorStore

load_dotenv()

# ── Gemini config ───────────────────────────────────────────────────────
GEMINI_MODEL = "gemini-2.0-flash"
IMAGEN_MODEL = "gemini-3.1-flash-image-preview"

GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = (
    "You are a senior software architect. When given code snippets and a "
    "question, provide a clear, structured explanation. Reference specific "
    "files and functions. Use markdown formatting."
)

ARCHITECTURE_PROMPT = (
    "You are a senior software architect. Based on the following code "
    "snippets from a repository, generate:\n"
    "1. A concise textual architecture summary describing the main "
    "components, their responsibilities, and how they interact.\n"
    "2. A Mermaid diagram (```mermaid ... ```) that visualises the "
    "architecture.\n\n"
    "Code snippets:\n{snippets}"
)

IMAGEN_ARCHITECTURE_PROMPT = (
    "Generate a clean, professional software architecture diagram for a "
    "codebase with these components:\n{components}\n\n"
    "Style: Modern tech diagram with a dark background, glowing neon "
    "connections in indigo/cyan/purple, clean labeled boxes for each "
    "component, directional arrows showing data flow. "
    "Minimal, sleek, futuristic aesthetic."
)


class RAGEngine:
    """End-to-end RAG pipeline for codebase analysis."""

    def __init__(self) -> None:
        self.loader = RepoLoader()
        self.parser = FileParser()
        self.chunker = CodeChunker()
        self.embedder = CodeEmbedder()
        self.store: VectorStore | None = None
        self.chunks: list[CodeChunk] = []
        self.repo_name: str = ""

        # Load all API keys for rotation
        keys_str = os.getenv("GEMINI_API_KEYS", "")
        if not keys_str:
            # Fallback to single key
            single = os.getenv("GEMINI_API_KEY", "")
            keys_str = single
        self._api_keys = [k.strip() for k in keys_str.split(",") if k.strip()]
        self._key_index = 0
        self._clients = [genai.Client(api_key=k) for k in self._api_keys] if self._api_keys else []

        # Groq fallback
        self._groq_key = os.getenv("GROQ_API_KEY", "")

    @property
    def client(self):
        """Current active Gemini client."""
        if not self._clients:
            return None
        return self._clients[self._key_index % len(self._clients)]

    def _rotate_key(self):
        """Switch to the next API key."""
        if len(self._clients) > 1:
            old = self._key_index
            self._key_index = (self._key_index + 1) % len(self._clients)
            print(f"[KeyRotation] Switched from key #{old} → #{self._key_index}")

    # ------------------------------------------------------------------
    # Ingestion
    # ------------------------------------------------------------------

    def ingest(self, repo_url: str) -> dict:
        """Clone, parse, chunk, embed, and index a repository.

        Returns:
            A summary dict with counts of files, units, and chunks.
        """
        # 1. Clone & scan
        repo_path, files = self.loader.load(repo_url)
        self.repo_name = repo_path.name

        # 2. Parse all files into code units
        all_units = []
        for rel_path, language in files:
            full_path = repo_path / rel_path
            units = self.parser.parse(full_path, language)
            # Attach relative path for friendlier metadata
            for u in units:
                u.filename = rel_path
            all_units.extend(units)

        # 3. Chunk
        self.chunks = self.chunker.chunk_units(all_units)

        # 4. Embed
        embeddings = self.embedder.embed_chunks(self.chunks)

        # 5. Index
        self.store = VectorStore(dimension=self.embedder.dimension)
        metadata_list = [c.metadata for c in self.chunks]
        self.store.add_embeddings(embeddings, metadata_list)

        return {
            "repo": self.repo_name,
            "files_scanned": len(files),
            "code_units": len(all_units),
            "chunks_indexed": len(self.chunks),
        }

    def list_cached_repos(self) -> list[str]:
        """Return names of repos already cloned in data/repos/."""
        repos_dir = self.loader.repos_dir
        if not repos_dir.exists():
            return []
        return sorted([
            d.name for d in repos_dir.iterdir()
            if d.is_dir() and not d.name.startswith(".")
        ])

    def load_cached(self, repo_name: str) -> dict:
        """Re-index an already-cloned repo without re-cloning."""
        repo_path = self.loader.repos_dir / repo_name
        if not repo_path.exists():
            raise FileNotFoundError(f"Cached repo '{repo_name}' not found.")

        self.repo_name = repo_name

        # Scan for supported files
        files = self.loader._scan_files(repo_path)

        # Parse → chunk → embed → index (all local, no API)
        all_units = []
        for rel_path, language in files:
            full_path = repo_path / rel_path
            units = self.parser.parse(full_path, language)
            for u in units:
                u.filename = rel_path
            all_units.extend(units)

        self.chunks = self.chunker.chunk_units(all_units)
        embeddings = self.embedder.embed_chunks(self.chunks)
        self.store = VectorStore(dimension=self.embedder.dimension)
        self.store.add_embeddings(embeddings, [c.metadata for c in self.chunks])

        return {
            "repo": self.repo_name,
            "files_scanned": len(files),
            "code_units": len(all_units),
            "chunks_indexed": len(self.chunks),
        }

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def query(self, question: str, top_k: int = 5) -> dict:
        """Answer a user question using retrieved code context.

        Returns:
            Dict with ``answer`` (str) and ``sources`` (list of metadata).
        """
        if self.store is None or self.store.size == 0:
            return {
                "answer": "No repository has been ingested yet. Please call /ingest first.",
                "sources": [],
            }

        # Retrieve
        query_vec = self.embedder.embed_query(question)
        results = self.store.search(query_vec, top_k=top_k)

        # Build context for LLM
        context_parts: list[str] = []
        for r in results:
            header = (
                f"File: {r.get('filename', '?')} | "
                f"Lines {r.get('start_line', '?')}–{r.get('end_line', '?')} | "
                f"{r.get('unit_type', '')} {r.get('unit_name', '')}"
            )
            content = r.get("content", "")
            if not content:
                # Lookup content from stored chunks by matching metadata
                for chunk in self.chunks:
                    if (
                        chunk.metadata.get("filename") == r.get("filename")
                        and chunk.metadata.get("start_line") == r.get("start_line")
                    ):
                        content = chunk.content
                        break
            context_parts.append(f"### {header}\n```\n{content}\n```")

        context = "\n\n".join(context_parts)
        prompt = (
            f"User question: {question}\n\n"
            f"Relevant code from the repository:\n\n{context}"
        )

        answer = self._ask_gemini(prompt)

        return {
            "answer": answer,
            "context": context,
            "sources": [
                {k: v for k, v in r.items() if k != "score"} for r in results
            ],
        }

    # ------------------------------------------------------------------
    # Architecture generation (Mermaid)
    # ------------------------------------------------------------------

    def generate_architecture(self) -> dict:
        """Generate an architecture summary with a Mermaid diagram.

        Returns:
            Dict with ``summary`` (str) containing both text and Mermaid.
        """
        if not self.chunks:
            return {
                "summary": "No repository has been ingested yet. Please call /ingest first."
            }

        # Sample up to 30 chunks for architecture context
        sample = self.chunks[:30]
        snippets = "\n\n".join(
            f"[{c.metadata.get('filename', '?')} — {c.metadata.get('unit_name', '?')}]\n{c.content[:500]}"
            for c in sample
        )

        prompt = ARCHITECTURE_PROMPT.format(snippets=snippets)
        summary = self._ask_gemini(prompt)
        return {"summary": summary}

    # ------------------------------------------------------------------
    # Architecture image generation (Google Imagen)
    # ------------------------------------------------------------------

    def generate_architecture_image(self) -> dict:
        """Generate a visual architecture diagram using Google Imagen.

        Returns:
            Dict with ``image_base64`` (str, PNG base64) and ``description``.
        """
        if self.client is None:
            return {
                "image_base64": "",
                "description": "Gemini API key not configured. Set GEMINI_API_KEY in .env.",
            }

        if not self.chunks:
            return {
                "image_base64": "",
                "description": "No repository has been ingested yet. Please call /ingest first.",
            }

        # Gather component names for the prompt
        filenames = set()
        unit_names = set()
        for c in self.chunks:
            fn = c.metadata.get("filename", "")
            if fn:
                filenames.add(fn.split("/")[0] if "/" in fn else fn)
            name = c.metadata.get("unit_name", "")
            if name:
                unit_names.add(name)

        components = ", ".join(list(filenames)[:15])
        if unit_names:
            components += f" | Key units: {', '.join(list(unit_names)[:10])}"

        prompt = IMAGEN_ARCHITECTURE_PROMPT.format(components=components)

        last_err = ""
        for attempt in range(len(self._clients)):
            try:
                response = self.client.models.generate_content(
                    model=IMAGEN_MODEL,
                    contents=[prompt],
                    config=genai.types.GenerateContentConfig(
                        response_modalities=["IMAGE", "TEXT"],
                    ),
                )

                image_b64 = ""
                description = ""

                for part in response.candidates[0].content.parts:
                    if part.text is not None:
                        description += part.text
                    elif part.inline_data is not None:
                        raw_bytes = part.inline_data.data
                        image_b64 = base64.b64encode(raw_bytes).decode("utf-8")

                if not image_b64:
                    return {
                        "image_base64": "",
                        "description": description or "Image generation returned no image.",
                    }

                return {
                    "image_base64": image_b64,
                    "description": description or "Architecture diagram generated by Google Imagen.",
                }

            except Exception as exc:
                err_str = str(exc)
                last_err = err_str
                if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    print(f"[KeyRotation/Imagen] Key #{self._key_index} rate-limited, rotating...")
                    self._rotate_key()
                    continue
                return {
                    "image_base64": "",
                    "description": f"Imagen API error: {exc}",
                }

        return {
            "image_base64": "",
            "description": f"All API keys exhausted (429). Last error: {last_err}",
        }

    # ------------------------------------------------------------------
    # LLM helper
    # ------------------------------------------------------------------

    def _ask_gemini(self, user_prompt: str) -> str:
        """Send a prompt to Gemini with automatic key rotation on 429 errors.
        Falls back to Groq if all Gemini keys are exhausted."""
        if not self._clients and not self._groq_key:
            return (
                "No AI API key configured. "
                "Set GEMINI_API_KEYS or GROQ_API_KEY in your .env file."
            )

        # Try all Gemini keys first
        last_err = ""
        if self._clients:
            for attempt in range(len(self._clients)):
                try:
                    response = self.client.models.generate_content(
                        model=GEMINI_MODEL,
                        contents=user_prompt,
                        config=genai.types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT,
                            temperature=0.3,
                            max_output_tokens=4096,
                        ),
                    )
                    return response.text or "No response generated."
                except Exception as exc:
                    err_str = str(exc)
                    last_err = err_str
                    if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                        print(f"[KeyRotation] Key #{self._key_index} rate-limited, rotating...")
                        self._rotate_key()
                        continue
                    return f"Gemini API error: {exc}"

        # Fallback to Groq
        if self._groq_key:
            print("[Fallback] All Gemini keys exhausted → trying Groq...")
            return self._ask_groq(user_prompt)

        return f"All API keys exhausted (429). Last error: {last_err}"

    def _ask_groq(self, user_prompt: str) -> str:
        """Fallback: send prompt to Groq's Llama 3.3 70B."""
        try:
            resp = requests.post(
                GROQ_API_URL,
                headers={
                    "Authorization": f"Bearer {self._groq_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": GROQ_MODEL,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4096,
                },
                timeout=60,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
        except Exception as exc:
            return f"Groq API error: {exc}"

