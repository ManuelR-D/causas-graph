"""
merge_nodes_neo4j.py — Ad-hoc merge of specific Neo4j nodes by name.

Provide 2+ node names to merge into one. The node with most relationships
is kept as canonical, others are merged into it.

Usage:
    python merge_nodes_neo4j.py "Sabag Montiel" "Fernando Sabag Montiel" "Sabag montiel, Fernando"
    python merge_nodes_neo4j.py --into "Fernando Sabag Montiel" "Sabag Montiel" "F. Sabag Montiel"
    python merge_nodes_neo4j.py --dry-run "Node A" "Node B"
    python merge_nodes_neo4j.py --search "Sabag"     # find nodes matching a pattern
"""

from dotenv import load_dotenv
from neo4j import GraphDatabase
import argparse
import json
import os
from datetime import datetime

load_dotenv("./.env")

NEO4J_URL = os.environ.get("NEO4J_URL", "bolt://localhost:7687")
NEO4J_USER = os.environ.get("NEO4J_USERNAME", "neo4j")
NEO4J_PASS = os.environ["NEO4J_PASSWORD"]
BACKUP_DIR = "backups"


def get_driver():
    return GraphDatabase.driver(NEO4J_URL, auth=(NEO4J_USER, NEO4J_PASS))


def _safe(v):
    try:
        json.dumps(v)
        return v
    except (TypeError, ValueError):
        return str(v)


def backup_graph(driver) -> str:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(BACKUP_DIR, f"neo4j_backup_{timestamp}.json")
    print(f"Creating backup → {backup_path}")
    with driver.session() as session:
        nodes = [dict(r) for r in session.run(
            "MATCH (n) RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props")]
        rels = [dict(r) for r in session.run(
            "MATCH (a)-[r]->(b) RETURN elementId(a) AS src, elementId(b) AS dst, "
            "type(r) AS rel_type, properties(r) AS props")]
    for n in nodes:
        n["props"] = {k: _safe(v) for k, v in n["props"].items()}
    for r in rels:
        r["props"] = {k: _safe(v) for k, v in r["props"].items()}
    with open(backup_path, "w", encoding="utf-8") as f:
        json.dump({"nodes": nodes, "relationships": rels}, f, ensure_ascii=False, indent=2)
    size_mb = os.path.getsize(backup_path) / 1024 / 1024
    print(f"  ✓ {len(nodes)} nodes, {len(rels)} rels ({size_mb:.1f} MB)")
    return backup_path

def search_nodes(driver, pattern: str, label: str = None):
    """Find nodes whose id contains the pattern (case-insensitive), optionally filtered by label."""
    if label:
        query = (
            f"MATCH (n:`{label}`) "
            "WHERE n.id IS NOT NULL AND toLower(n.id) CONTAINS toLower($pattern) "
            "OPTIONAL MATCH (n)-[r]-() "
            "WITH n, count(r) AS rel_count "
            "RETURN n.id AS name, labels(n) AS labels, rel_count "
            "ORDER BY rel_count DESC"
        )
    else:
        query = (
            "MATCH (n) "
            "WHERE n.id IS NOT NULL AND toLower(n.id) CONTAINS toLower($pattern) "
            "OPTIONAL MATCH (n)-[r]-() "
            "WITH n, count(r) AS rel_count "
            "RETURN n.id AS name, labels(n) AS labels, rel_count "
            "ORDER BY rel_count DESC"
        )
    with driver.session() as session:
        result = session.run(query, pattern=pattern)
        return [dict(r) for r in result]


def find_node_by_name(driver, name: str) -> list[dict]:
    """Find nodes with exact id match."""
    with driver.session() as session:
        result = session.run("""
            MATCH (n {id: $name})
            OPTIONAL MATCH (n)-[r]-()
            WITH n, count(r) AS rel_count
            RETURN elementId(n) AS eid, n.id AS name, labels(n) AS labels, rel_count
        """, name=name)
        return [dict(r) for r in result]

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
        description="Ad-hoc merge of specific Neo4j nodes by name"
    )
    parser.add_argument("names", nargs="*", help="Node names to merge (2+ required)")
    parser.add_argument("--into", type=str, default=None,
                        help="Force this name as the canonical (kept) node and final name")
    parser.add_argument("--search", type=str, default=None,
                        help="Search for nodes matching a pattern (no merge)")
    parser.add_argument("--label", type=str, default=None,
                        help="Filter --search results by label (e.g. PERSONA, LUGAR)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-backup", action="store_true")
    args = parser.parse_args()

    driver = get_driver()

    # Search mode
    if args.search:
        results = search_nodes(driver, args.search, label=args.label)
        label_msg = f" (label: {args.label})" if args.label else ""
        if not results:
            print(f"No nodes found matching '{args.search}'{label_msg}")
        else:
            print(f"Nodes matching '{args.search}'{label_msg}:\n")
            for r in results:
                labels = [l for l in r["labels"] if not l.startswith("__")]
                print(f"  • {r['name']}")
                print(f"    labels: {labels}  rels: {r['rel_count']}")
            print(f"\n  Total: {len(results)} node(s)")
        driver.close()
        return

    # Merge mode — count --into as part of the names if provided
    all_names = list(args.names)
    if args.into and args.into not in all_names:
        all_names.insert(0, args.into)

    if len(all_names) < 2:
        parser.error("Provide at least 2 node names to merge. Use --search to find nodes.")

    # Resolve all nodes
    names_to_find = all_names

    all_found = []
    not_found = []
    for name in names_to_find:
        nodes = find_node_by_name(driver, name)
        if not nodes:
            not_found.append(name)
        else:
            all_found.extend(nodes)

    if not_found:
        print(f"⚠ Not found in Neo4j:")
        for n in not_found:
            print(f"  - '{n}'")
        print(f"\nUse --search to find the exact name. Aborting.")
        driver.close()
        return

    if len(all_found) < 2:
        print("Need at least 2 nodes to merge. Aborting.")
        driver.close()
        return

    # Deduplicate by eid (same node found via multiple names)
    seen_eids = set()
    unique_nodes = []
    for n in all_found:
        if n["eid"] not in seen_eids:
            seen_eids.add(n["eid"])
            unique_nodes.append(n)

    if len(unique_nodes) < 2:
        print("All names resolve to the same node. Nothing to merge.")
        driver.close()
        return

    # Pick canonical
    if args.into:
        canonical = next((n for n in unique_nodes if n["name"] == args.into), None)
        if not canonical:
            print(f"⚠ --into name '{args.into}' not found among matched nodes. Aborting.")
            driver.close()
            return
        final_name = args.into
    else:
        # Most relationships wins
        unique_nodes.sort(key=lambda n: n["rel_count"], reverse=True)
        canonical = unique_nodes[0]
        final_name = canonical["name"]

    to_merge = [n for n in unique_nodes if n["eid"] != canonical["eid"]]

    print(f"Merge plan:\n")
    print(f"  canonical: {canonical['name']} ({canonical['rel_count']} rels)")
    for n in to_merge:
        labels = [l for l in n["labels"] if not l.startswith("__")]
        print(f"  → merge:   {n['name']} ({n['rel_count']} rels) {labels}")
    if final_name != canonical["name"]:
        print(f"  → rename to: {final_name}")
    print()

    if args.dry_run:
        print("(dry run — no changes)")
        driver.close()
        return

    if not args.no_backup:
        backup_graph(driver)

    print("Merging...\n")
    merged = failed = 0
    with driver.session() as session:
        for n in to_merge:
            try:
                session.execute_write(merge_node, n["eid"], canonical["eid"])
                merged += 1
                print(f"  ✓ {n['name']} → {canonical['name']}")
            except Exception as e:
                failed += 1
                print(f"  ✗ {n['name']}: {e}")

        if final_name != canonical["name"]:
            try:
                session.execute_write(rename_node, canonical["eid"], final_name)
                print(f"  ✓ Renamed → {final_name}")
            except Exception as e:
                print(f"  ✗ Rename: {e}")

    print(f"\nDone. Merged: {merged}, Failed: {failed}")
    driver.close()


if __name__ == "__main__":
    main()
