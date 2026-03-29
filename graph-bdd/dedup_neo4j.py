"""
dedup_neo4j.py — Deduplicate Neo4j nodes by normalized name.

Merges nodes that differ only by accents, case, or whitespace.
E.g. "Fernando Andrés" + "Fernando Andres" + "FERNANDO ANDRES" → single node.

Keeps the node with the most relationships as the canonical one, moves all
relationships from duplicates, then deletes the duplicates.

Usage:
    python dedup_neo4j.py                  # full dedup
    python dedup_neo4j.py --dry-run        # report duplicates without modifying
    python dedup_neo4j.py --no-backup      # skip backup
    python dedup_neo4j.py --min-group 3    # only merge groups of 3+ duplicates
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
        nodes_result = session.run("""
            MATCH (n)
            RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props
        """)
        nodes = []
        for r in nodes_result:
            node = {"eid": r["eid"], "labels": r["labels"], "props": {}}
            for k, v in r["props"].items():
                try:
                    json.dumps(v)
                    node["props"][k] = v
                except (TypeError, ValueError):
                    node["props"][k] = str(v)
            nodes.append(node)

        rels_result = session.run("""
            MATCH (a)-[r]->(b)
            RETURN elementId(a) AS src, elementId(b) AS dst,
                   type(r) AS rel_type, properties(r) AS props
        """)
        rels = []
        for r in rels_result:
            rel = {"src": r["src"], "dst": r["dst"], "type": r["rel_type"], "props": {}}
            for k, v in r["props"].items():
                try:
                    json.dumps(v)
                    rel["props"][k] = v
                except (TypeError, ValueError):
                    rel["props"][k] = str(v)
            rels.append(rel)

    backup = {"nodes": nodes, "relationships": rels}
    with open(backup_path, "w", encoding="utf-8") as f:
        json.dump(backup, f, ensure_ascii=False, indent=2)

    size_mb = os.path.getsize(backup_path) / 1024 / 1024
    print(f"  ✓ Backed up {len(nodes)} nodes, {len(rels)} relationships ({size_mb:.1f} MB)")
    return backup_path

def normalize_name(name: str) -> str:
    """Normalize a name for dedup comparison.
    - Strip accents (á→a, é→e, ñ→n, ü→u)
    - Lowercase
    - Collapse whitespace
    - Strip leading/trailing whitespace and punctuation
    """
    # Decompose unicode, remove combining marks (accents)
    nfkd = unicodedata.normalize("NFKD", name)
    without_accents = "".join(c for c in nfkd if unicodedata.category(c) != "Mn")
    # Lowercase
    lower = without_accents.lower()
    # Collapse whitespace
    collapsed = re.sub(r"\s+", " ", lower).strip()
    # Remove leading/trailing punctuation
    collapsed = collapsed.strip(".,;:!?()[]{}\"'")
    return collapsed


def pick_canonical_name(names: list[str]) -> str:
    """Pick the best canonical name from a group of duplicates.
    Prefers: has accents > title case > longest > first alphabetically.
    """
    def score(name: str) -> tuple:
        has_accents = any(unicodedata.category(c) == "Mn"
                         for c in unicodedata.normalize("NFKD", name))
        is_title = name == name.title() or (name[0].isupper() and not name.isupper())
        is_not_shouting = not name.isupper()
        return (has_accents, is_title, is_not_shouting, len(name))

    return max(names, key=score)

def find_duplicate_groups(driver) -> list[dict]:
    """Find groups of nodes with the same normalized name."""
    with driver.session() as session:
        result = session.run("""
            MATCH (n)
            WHERE n.id IS NOT NULL AND NOT n:Chunk
            OPTIONAL MATCH (n)-[r]-()
            WITH n, n.id AS name, labels(n) AS lbls, count(r) AS rel_count
            RETURN elementId(n) AS eid, name, lbls, rel_count
        """)
        all_nodes = [dict(r) for r in result]

    # Group by normalized name
    groups = defaultdict(list)
    for node in all_nodes:
        norm = normalize_name(node["name"])
        if norm:  # skip empty
            groups[norm].append(node)

    # Filter to groups with 2+ nodes (actual duplicates)
    duplicates = []
    for norm_name, nodes in sorted(groups.items()):
        if len(nodes) >= 2:
            # Pick canonical: the one with most relationships, ties broken by best name
            nodes_sorted = sorted(
                nodes,
                key=lambda n: (n["rel_count"], len(n["name"])),
                reverse=True,
            )
            canonical = nodes_sorted[0]
            # Override name with the nicest version
            all_names = [n["name"] for n in nodes]
            best_name = pick_canonical_name(all_names)

            duplicates.append({
                "normalized": norm_name,
                "canonical_eid": canonical["eid"],
                "canonical_name": canonical["name"],
                "best_name": best_name,
                "canonical_labels": canonical["lbls"],
                "canonical_rels": canonical["rel_count"],
                "duplicates": [
                    {
                        "eid": n["eid"],
                        "name": n["name"],
                        "labels": n["lbls"],
                        "rel_count": n["rel_count"],
                    }
                    for n in nodes_sorted[1:]
                ],
            })

    return duplicates


def merge_node_into_canonical(tx, orphan_eid, canonical_eid):
    """Move all relationships from orphan to canonical, then delete orphan."""
    # Move outgoing relationships
    tx.run("""
        MATCH (orphan)-[r]->(target)
        WHERE elementId(orphan) = $orphan_eid
          AND elementId(target) <> $canonical_eid
        WITH orphan, r, target, type(r) AS rel_type, properties(r) AS rel_props
        MATCH (canonical) WHERE elementId(canonical) = $canonical_eid
        CALL apoc.create.relationship(canonical, rel_type, rel_props, target) YIELD rel
        DELETE r
    """, orphan_eid=orphan_eid, canonical_eid=canonical_eid)

    # Move incoming relationships
    tx.run("""
        MATCH (source)-[r]->(orphan)
        WHERE elementId(orphan) = $orphan_eid
          AND elementId(source) <> $canonical_eid
        WITH orphan, r, source, type(r) AS rel_type, properties(r) AS rel_props
        MATCH (canonical) WHERE elementId(canonical) = $canonical_eid
        CALL apoc.create.relationship(source, rel_type, rel_props, canonical) YIELD rel
        DELETE r
    """, orphan_eid=orphan_eid, canonical_eid=canonical_eid)

    # Delete self-referencing relationships to orphan
    tx.run("""
        MATCH (orphan)-[r]-(x)
        WHERE elementId(orphan) = $orphan_eid
        DELETE r
    """, orphan_eid=orphan_eid)

    # Delete orphan node
    tx.run("""
        MATCH (orphan) WHERE elementId(orphan) = $orphan_eid
        DELETE orphan
    """, orphan_eid=orphan_eid)


def rename_node(tx, eid, new_name):
    """Update the id (name) of a node to the best canonical form."""
    tx.run("""
        MATCH (n) WHERE elementId(n) = $eid
        SET n.id = $new_name
    """, eid=eid, new_name=new_name)


def main():
    parser = argparse.ArgumentParser(
        description="Deduplicate Neo4j nodes by normalized name (accents, case, whitespace)"
    )
    parser.add_argument("--dry-run", action="store_true", help="Report duplicates without modifying")
    parser.add_argument("--no-backup", action="store_true", help="Skip backup before changes")
    parser.add_argument("--min-group", type=int, default=2,
                        help="Minimum group size to consider (default: 2)")
    args = parser.parse_args()

    driver = get_driver()

    # Find duplicates
    print("Scanning for duplicate nodes by normalized name...\n")
    groups = find_duplicate_groups(driver)
    groups = [g for g in groups if len(g["duplicates"]) >= args.min_group - 1]

    if not groups:
        print("No duplicates found.")
        driver.close()
        return

    total_dupes = sum(len(g["duplicates"]) for g in groups)
    print(f"Found {len(groups)} duplicate group(s) ({total_dupes} nodes to merge):\n")

    for g in groups:
        names = [g["canonical_name"]] + [d["name"] for d in g["duplicates"]]
        print(f"  [{g['normalized']}]")
        print(f"    canonical: {g['canonical_name']} ({g['canonical_rels']} rels)")
        for d in g["duplicates"]:
            print(f"    duplicate: {d['name']} ({d['rel_count']} rels) {d['labels']}")
        if g["best_name"] != g["canonical_name"]:
            print(f"    → rename to: {g['best_name']}")
        print()

    if args.dry_run:
        print(f"(dry run — no changes made)")
        driver.close()
        return

    # Backup
    if not args.no_backup:
        backup_graph(driver)

    # Merge
    print(f"\nMerging {total_dupes} duplicate(s) into {len(groups)} canonical nodes...\n")

    merged = 0
    failed = 0
    for g in groups:
        with driver.session() as session:
            # Merge each duplicate into canonical
            for d in g["duplicates"]:
                try:
                    session.execute_write(merge_node_into_canonical, d["eid"], g["canonical_eid"])
                    merged += 1
                    print(f"  ✓ {d['name']} → {g['canonical_name']}")
                except Exception as e:
                    failed += 1
                    print(f"  ✗ {d['name']}: {e}")

            # Rename canonical to best name form
            if g["best_name"] != g["canonical_name"]:
                try:
                    session.execute_write(rename_node, g["canonical_eid"], g["best_name"])
                    print(f"  ✓ Renamed → {g['best_name']}")
                except Exception as e:
                    print(f"  ✗ Rename failed: {e}")

    print(f"\nDone. Merged: {merged}, Failed: {failed}")
    driver.close()


if __name__ == "__main__":
    main()
