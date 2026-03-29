"""
kg_build_causa_sabag.py — Build a PropertyGraphIndex from SRT transcripts
of the Causa Sabag Montiel trial and store it in Neo4j.

Reads SRT files from output-causa-sabag/, parses them into text documents,
then builds a LlamaIndex PropertyGraphIndex with KG extraction stored in Neo4j.

Usage:
    python kg_build_causa_sabag.py                # full pipeline
    python kg_build_causa_sabag.py --dry-run      # list files, don't call API
"""

from dotenv import load_dotenv
from constants import ENTITIES, RELATIONS, VALIDATION_SCHEMA, EXTRACT_PROMPT_TEMPLATE, RELATION_PROPS
import nest_asyncio
import argparse
import json
import logging
import os
import re
import sys
import threading
import time
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.core import PropertyGraphIndex, Document, Settings
from llama_index.core.indices.property_graph import SchemaLLMPathExtractor
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.llms.azure_openai import AzureOpenAI as AzureOpenAILlama
from llama_index.graph_stores.neo4j import Neo4jPropertyGraphStore
from pathlib import Path
import logging
import sys

nest_asyncio.apply()
load_dotenv("./.env")
SRT_DIR = "../output-causa-sabag"
PROCESSED_FILE = "processed_docs.json"

def parse_srt(filepath: str) -> str:
    """Parse an SRT file into clean text, preserving speaker labels."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    blocks = re.split(r"\n\n+", content.strip())
    lines = []
    for block in blocks:
        parts = block.strip().split("\n")
        # SRT block: index, timestamp, text (one or more lines)
        if len(parts) >= 3:
            text = " ".join(parts[2:]).strip()
            if text:
                lines.append(text)
        elif len(parts) == 2 and "-->" not in parts[0]:
            # Sometimes malformed: just text lines
            lines.append(parts[-1].strip())

    return "\n".join(lines)


def parse_hearing_date(filename: str) -> str:
    """Extract a human-readable date from the SRT filename.
    E.g. '...watchv=XXX_TOCF N°6 - Causa Sabag Montiel_31_julio_2024.srt' -> '31 de julio de 2024'
    """
    m = re.search(r"_(\d+)_(\w+)_(\d{4})\.srt$", filename)
    if m:
        return f"{m.group(1)} de {m.group(2)} de {m.group(3)}"
    return filename


def parse_youtube_url(filename: str) -> str | None:
    """Extract the YouTube URL from the filename prefix.
    E.g. 'httpswww.youtube.comwatchv=0SGvPClrffI_TOCF ...' -> 'https://www.youtube.com/watch?v=0SGvPClrffI'
    """
    m = re.match(r"httpswww\.youtube\.comwatchv=([A-Za-z0-9_-]+)_", filename)
    if m:
        return f"https://www.youtube.com/watch?v={m.group(1)}"
    return None

def load_srt_documents() -> list[Document]:
    """Load all SRT files from SRT_DIR as LlamaIndex Documents."""
    srt_files = sorted(
        f for f in os.listdir(SRT_DIR)
        if f.lower().endswith(".srt")
    )

    if not srt_files:
        print(f"No SRT files found in {SRT_DIR}/")
        sys.exit(1)

    documents = []
    for srt_name in srt_files:
        srt_path = os.path.join(SRT_DIR, srt_name)
        text = parse_srt(srt_path)
        if not text.strip():
            print(f"  ⚠ Skipping empty file: {srt_name}")
            continue

        hearing_date = parse_hearing_date(srt_name)
        youtube_url = parse_youtube_url(srt_name)
        doc_id = os.path.splitext(srt_name)[0]

        metadata = {
            "file_name": srt_name,
            "hearing_date": hearing_date,
            "source": "TOCF N°6 - Causa Sabag Montiel",
        }
        if youtube_url:
            metadata["youtube_url"] = youtube_url

        doc = Document(
            text=text,
            doc_id=doc_id,
            metadata=metadata,
        )
        documents.append(doc)

    print(f"  Loaded {len(documents)} SRT documents from {SRT_DIR}/")
    return documents


def get_neo4j_graph_store() -> Neo4jPropertyGraphStore:
    """Create a Neo4jPropertyGraphStore from environment variables."""
    return Neo4jPropertyGraphStore(
        username=os.environ.get("NEO4J_USERNAME", "neo4j"),
        password=os.environ["NEO4J_PASSWORD"],
        url=os.environ.get("NEO4J_URL", "bolt://localhost:7687"),
    )

def run_kg_phase(documents: list[Document]):
    """Build or update the PropertyGraphIndex from SRT texts, storing in Neo4j."""

    # ── LLM: Azure OpenAI ──
    api_key = os.environ.get("AZURE_OPENAI_API_KEY", "").strip()
    endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "").strip()
    deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-5-mini").strip()
    api_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-12-01-preview")

    if not api_key or not endpoint:
        print("Error: AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT must be set in .env")
        sys.exit(1)

    llm_azure = AzureOpenAILlama(
        engine=deployment,
        model=os.environ.get("AZURE_OPENAI_MODEL_NAME", "gpt-5-mini"),
        api_key=api_key,
        azure_endpoint=endpoint,
        api_version=api_version,
        temperature=1,
        timeout=600.0,
        max_retries=5,
    )
    Settings.llm = llm_azure
    Settings.chunk_size = 3000
    Settings.chunk_overlap = 200

    nomic_embed = HuggingFaceEmbedding(
        model_name="nomic-ai/nomic-embed-text-v1.5",
        trust_remote_code=True,
        device="cuda"  
    )

    Settings.embed_model = nomic_embed

    # ── Neo4j graph store ──
    graph_store = get_neo4j_graph_store()

    # ── KG extractor ──
    kg_extractor = SchemaLLMPathExtractor(
        llm=llm_azure,
        possible_entities=ENTITIES,
        possible_relations=RELATIONS,
        possible_relation_props=RELATION_PROPS,
        kg_validation_schema=VALIDATION_SCHEMA,
        max_triplets_per_chunk=10,
        extract_prompt=EXTRACT_PROMPT_TEMPLATE,
        num_workers=40,
        strict=True,
        allow_additional_properties=False,
    )

    # Print entities and relations for debugging
    print(f"Possible entity types: {ENTITIES}")
    print(f"Possible relation types: {RELATIONS}")
    print(f"Possible relation properties: {[p[0] for p in RELATION_PROPS]}")
    print(f"Validation schema: {VALIDATION_SCHEMA}")
    BATCH_SIZE = int(os.environ.get("KG_BATCH_SIZE", "4"))

    # ── Load processed tracking ──
    processed_ids: set[str] = set()
    if os.path.exists(PROCESSED_FILE):
        with open(PROCESSED_FILE, "r", encoding="utf-8") as f:
            processed_ids = set(json.load(f))
        print(f"  {len(processed_ids)} documents already processed.")

    remaining = [d for d in documents if d.doc_id not in processed_ids]

    print(f"\n{'=' * 60}")
    print(f"  BUILD PropertyGraphIndex → Neo4j")
    print(f"  {len(documents)} total documents, {len(remaining)} remaining")
    print(f"{'=' * 60}\n")

    if not remaining:
        print("All documents already processed.")
        return

    # ── Create index from first batch if starting fresh ──
    if not processed_ids:
        first_batch = remaining[:BATCH_SIZE]
        remaining = remaining[BATCH_SIZE:]

        print(f"Creating new index from first {len(first_batch)} document(s)...")
        for d in first_batch:
            sz = len(d.text.encode("utf-8"))
            print(f"  • {d.doc_id[:80]} ({sz:,}B)")

        index = PropertyGraphIndex.from_documents(
            first_batch,
            kg_extractors=[kg_extractor],
            property_graph_store=graph_store,
            show_progress=True,
        )
        for doc in first_batch:
            processed_ids.add(doc.doc_id)

        _save_processed(processed_ids)
        print(f"  Initial index created with {len(first_batch)} doc(s).")
    else:
        # Reconnect to existing Neo4j data
        index = PropertyGraphIndex.from_existing(
            property_graph_store=graph_store,
            kg_extractors=[kg_extractor],
        )

    print(f"{len(remaining)} documents remaining.\n")

    # ── Insert remaining documents one by one with checkpoints ──
    CIRCUIT_BREAKER_WINDOW = int(os.environ.get("CIRCUIT_BREAKER_WINDOW", "5"))
    consecutive_failures = 0
    failed_ids: list[str] = []

    for i, doc in enumerate(remaining, 1):
        sz = len(doc.text.encode("utf-8"))
        print(f"[{i}/{len(remaining)}] Inserting {doc.doc_id[:80]} ({sz:,}B)...")

        try:
            index.insert(doc)
            consecutive_failures = 0
        except Exception as e:
            print(f"  ✗ SKIPPED: {e}")
            failed_ids.append(doc.doc_id)
            consecutive_failures += 1
            if consecutive_failures >= CIRCUIT_BREAKER_WINDOW:
                print(
                    f"\n⚠️  CIRCUIT BREAKER: {CIRCUIT_BREAKER_WINDOW} consecutive failures.\n"
                    f"   Stopping early."
                )
                break
            continue

        processed_ids.add(doc.doc_id)
        _save_processed(processed_ids)
        print(f"  ✓ Checkpoint ({len(processed_ids)}/{len(documents)})")

    if failed_ids:
        print(f"\n⚠ {len(failed_ids)} document(s) failed:")
        for fid in failed_ids:
            print(f"  - {fid}")

    print("\nDone.")


def _save_processed(processed_ids: set[str]):
    with open(PROCESSED_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(processed_ids), f)

def main():
    parser = argparse.ArgumentParser(
        description="Build KG from Causa Sabag Montiel SRT transcripts → Neo4j"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="List documents that would be processed, don't call APIs",
    )
    args = parser.parse_args()

    print(f"\n{'=' * 60}")
    print(f"  Causa Sabag Montiel — KG Builder")
    print(f"{'=' * 60}\n")

    documents = load_srt_documents()

    if args.dry_run:
        print("\n  DRY RUN — documents that would be processed:")
        for doc in documents:
            sz = len(doc.text.encode("utf-8"))
            print(f"    • {doc.doc_id[:80]} ({sz:,}B) — {doc.metadata.get('hearing_date', '?')}")
        print(f"\n  Total: {len(documents)} documents")
        return

    run_kg_phase(documents)

if __name__ == "__main__":
    main()
