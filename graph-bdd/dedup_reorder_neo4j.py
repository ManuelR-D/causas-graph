"""
dedup_reorder_neo4j.py — Deduplicate Neo4j nodes where names are reordered.

Merges nodes where the name tokens are the same but in different order.
E.g. "Sabag Montiel" + "Montiel Sabag" → single node.
Also handles "Fernando Sabag Montiel" vs "Sabag Montiel Fernando".

Normalization: lowercase, strip accents, sort tokens alphabetically.

Usage:
    python dedup_reorder_neo4j.py                # full dedup
    python dedup_reorder_neo4j.py --dry-run      # report without modifying
    python dedup_reorder_neo4j.py --no-backup    # skip backup
"""

from dotenv import load_dotenv
from neo4j import GraphDatabase
import argparse
import json
import os
import unicodedata
import re
from datetime import datetime
from collections import defaultdict

load_dotenv("./.env")

NEO4J_URL = os.environ.get("NEO4J_URL", "bolt://localhost:7687")
NEO4J_USER = os.environ.get("NEO4J_USERNAME", "neo4j")
NEO4J_PASS = os.environ["NEO4J_PASSWORD"]
BACKUP_DIR = "backups"


def get_driver():
    return GraphDatabase.driver(NEO4J_URL, auth=(NEO4J_USER, NEO4J_PASS))


def backup_graph(driver) -> str:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(BACKUP_DIR, f"neo4j_backup_{timestamp}.json")
    print(f"Creating backup → {backup_path}")
    with driver.session() as session:
        nodes = [dict(r) for r in session.run("""
            MATCH (n)
            RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props
        """)]
        rels = [dict(r) for r in session.run("""
            MATCH (a)-[r]->(b)
            RETURN elementId(a) AS src, elementId(b) AS dst,
                   type(r) AS rel_type, properties(r) AS props
        """)]
    # Serialize safely
    for n in nodes:
        n["props"] = {k: _safe(v) for k, v in n["props"].items()}
    for r in rels:
        r["props"] = {k: _safe(v) for k, v in r["props"].items()}
    with open(backup_path, "w", encoding="utf-8") as f:
        json.dump({"nodes": nodes, "relationships": rels}, f, ensure_ascii=False, indent=2)
    size_mb = os.path.getsize(backup_path) / 1024 / 1024
    print(f"  ✓ Backed up {len(nodes)} nodes, {len(rels)} rels ({size_mb:.1f} MB)")
    return backup_path


def _safe(v):
    try:
        json.dumps(v)
        return v
    except (TypeError, ValueError):
        return str(v)

def strip_accents(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(c for c in nfkd if unicodedata.category(c) != "Mn")


def normalize_sorted(name: str) -> str:
    """Normalize name: strip accents, lowercase, sort tokens alphabetically.
    'Sabag Montiel' and 'Montiel Sabag' both become 'montiel sabag'.
    """
    clean = strip_accents(name).lower().strip()
    clean = re.sub(r"[.,;:!?()\\[\\]{}\"\\']+", "", clean)
    tokens = sorted(clean.split())
    return " ".join(tokens)


def pick_best_name(names: list[str]) -> str:
    """Pick the best display name from a group.
    Prefers: has accents > title-like case > longest.
    """
    def score(name: str) -> tuple:
        has_accents = any(unicodedata.category(c) == "Mn"
                         for c in unicodedata.normalize("NFKD", name))
        is_not_shouting = not name.isupper()
        is_title = name[0].isupper() if name else False
        return (has_accents, is_not_shouting, is_title, len(name))
    return max(names, key=score)

def find_reorder_groups(driver) -> list[dict]:
    with driver.session() as session:
        result = session.run("""
            MATCH (n)
            WHERE n.id IS NOT NULL AND NOT n:Chunk
            OPTIONAL MATCH (n)-[r]-()
            WITH n, n.id AS name, labels(n) AS lbls, count(r) AS rel_count
            RETURN elementId(n) AS eid, name, lbls, rel_count
        """)
        all_nodes = [dict(r) for r in result]

    groups = defaultdict(list)
    for node in all_nodes:
        key = normalize_sorted(node["name"])
        if key and len(key.split()) >= 2:  # only multi-word names
            groups[key].append(node)

    duplicates = []
    for key, nodes in sorted(groups.items()):
        if len(nodes) < 2:
            continue
        # Skip if all names are identical (already handled by dedup_neo4j.py)
        unique_names = set(n["name"] for n in nodes)
        if len(unique_names) == 1:
            continue

        nodes_sorted = sorted(nodes, key=lambda n: n["rel_count"], reverse=True)
        canonical = nodes_sorted[0]
        all_names = [n["name"] for n in nodes]
        best_name = pick_best_name(all_names)

        duplicates.append({
            "sorted_key": key,
            "canonical_eid": canonical["eid"],
            "canonical_name": canonical["name"],
            "best_name": best_name,
            "canonical_rels": canonical["rel_count"],
            "duplicates": [
                {"eid": n["eid"], "name": n["name"], "labels": n["lbls"],
                 "rel_count": n["rel_count"]}
                for n in nodes_sorted[1:]
            ],
        })

    return duplicates


# ═══════════════════════════════════════════════════════════════════
#  Merge
# ═══════════════════════════════════════════════════════════════════
def merge_node(tx, orphan_eid, canonical_eid):
    tx.run("""
        MATCH (orphan)-[r]->(target)
        WHERE elementId(orphan) = $orphan_eid
          AND elementId(target) <> $canonical_eid
        WITH orphan, r, target, type(r) AS rt, properties(r) AS rp
        MATCH (c) WHERE elementId(c) = $canonical_eid
        CALL apoc.create.relationship(c, rt, rp, target) YIELD rel
        DELETE r
    """, orphan_eid=orphan_eid, canonical_eid=canonical_eid)
    tx.run("""
        MATCH (source)-[r]->(orphan)
        WHERE elementId(orphan) = $orphan_eid
          AND elementId(source) <> $canonical_eid
        WITH orphan, r, source, type(r) AS rt, properties(r) AS rp
        MATCH (c) WHERE elementId(c) = $canonical_eid
        CALL apoc.create.relationship(source, rt, rp, c) YIELD rel
        DELETE r
    """, orphan_eid=orphan_eid, canonical_eid=canonical_eid)
    tx.run("""
        MATCH (orphan)-[r]-(x)
        WHERE elementId(orphan) = $orphan_eid
        DELETE r
    """, orphan_eid=orphan_eid)
    tx.run("MATCH (n) WHERE elementId(n) = $eid DELETE n", eid=orphan_eid)


def rename_node(tx, eid, new_name):
    tx.run("MATCH (n) WHERE elementId(n) = $eid SET n.id = $name", eid=eid, name=new_name)

def main():
    parser = argparse.ArgumentParser(
        description="Deduplicate Neo4j nodes with reordered name tokens"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-backup", action="store_true")
    args = parser.parse_args()

    driver = get_driver()
    print("Scanning for reordered-name duplicates...\n")
    groups = find_reorder_groups(driver)

    if not groups:
        print("No reordered duplicates found.")
        driver.close()
        return

    total = sum(len(g["duplicates"]) for g in groups)
    print(f"Found {len(groups)} group(s) ({total} nodes to merge):\n")

    for g in groups:
        print(f"  [{g['sorted_key']}]")
        print(f"    canonical: {g['canonical_name']} ({g['canonical_rels']} rels)")
        for d in g["duplicates"]:
            print(f"    duplicate: {d['name']} ({d['rel_count']} rels)")
        if g["best_name"] != g["canonical_name"]:
            print(f"    → rename to: {g['best_name']}")
        print()

    if args.dry_run:
        print("(dry run — no changes)")
        driver.close()
        return

    if not args.no_backup:
        backup_graph(driver)

    print(f"\nMerging...\n")
    merged = failed = 0
    for g in groups:
        with driver.session() as session:
            for d in g["duplicates"]:
                try:
                    session.execute_write(merge_node, d["eid"], g["canonical_eid"])
                    merged += 1
                    print(f"  ✓ {d['name']} → {g['canonical_name']}")
                except Exception as e:
                    failed += 1
                    print(f"  ✗ {d['name']}: {e}")
            if g["best_name"] != g["canonical_name"]:
                try:
                    session.execute_write(rename_node, g["canonical_eid"], g["best_name"])
                    print(f"  ✓ Renamed → {g['best_name']}")
                except Exception as e:
                    print(f"  ✗ Rename: {e}")

    print(f"\nDone. Merged: {merged}, Failed: {failed}")
    driver.close()


if __name__ == "__main__":
    main()
