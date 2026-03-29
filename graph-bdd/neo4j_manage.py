"""
neo4j_manage.py — Neo4j database management: backup, delete, restore.

Usage:
    python neo4j_manage.py backup                     # create a backup
    python neo4j_manage.py delete                     # backup + wipe database
    python neo4j_manage.py restore                    # restore latest backup
    python neo4j_manage.py restore <file>             # restore specific backup
    python neo4j_manage.py list                       # list available backups
"""

from dotenv import load_dotenv
from neo4j import GraphDatabase
import argparse
import json
import os
import sys
from datetime import datetime

load_dotenv("./.env")

NEO4J_URL = os.environ.get("NEO4J_URL", "bolt://localhost:7687")
NEO4J_USER = os.environ.get("NEO4J_USERNAME", "neo4j")
NEO4J_PASS = os.environ["NEO4J_PASSWORD"]
BACKUP_DIR = "backups"


def get_driver():
    return GraphDatabase.driver(NEO4J_URL, auth=(NEO4J_USER, NEO4J_PASS))


def backup(driver) -> str:
    """Export all nodes and relationships to a timestamped JSON file."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(BACKUP_DIR, f"neo4j_backup_{timestamp}.json")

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

    data = {"nodes": nodes, "relationships": rels}
    with open(backup_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    size_mb = os.path.getsize(backup_path) / 1024 / 1024
    print(f"✓ Backup created: {backup_path}")
    print(f"  {len(nodes)} nodes, {len(rels)} relationships ({size_mb:.1f} MB)")
    return backup_path

def delete_all(driver):
    """Delete all nodes and relationships from the database."""
    with driver.session() as session:
        result = session.run("MATCH (n) DETACH DELETE n RETURN count(n) AS deleted")
        count = result.single()["deleted"]
    print(f"✓ Deleted {count} nodes (and all their relationships).")

def get_latest_backup() -> str | None:
    """Return the path to the most recent backup file."""
    if not os.path.isdir(BACKUP_DIR):
        return None
    files = sorted(
        (f for f in os.listdir(BACKUP_DIR) if f.endswith(".json")),
        reverse=True,
    )
    return os.path.join(BACKUP_DIR, files[0]) if files else None


def restore(driver, backup_path: str):
    """Restore nodes and relationships from a backup JSON file."""
    if not os.path.exists(backup_path):
        print(f"✗ File not found: {backup_path}")
        sys.exit(1)

    with open(backup_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    nodes = data["nodes"]
    rels = data["relationships"]
    print(f"Restoring from {backup_path}")
    print(f"  {len(nodes)} nodes, {len(rels)} relationships")

    # Map old elementId → new elementId
    eid_map: dict[str, str] = {}

    with driver.session() as session:
        # Recreate nodes
        for node in nodes:
            labels_str = ":".join(f"`{l}`" for l in node["labels"]) if node["labels"] else "Node"
            result = session.run(
                f"CREATE (n:{labels_str} $props) RETURN elementId(n) AS eid",
                props=node["props"],
            )
            eid_map[node["eid"]] = result.single()["eid"]

        # Recreate relationships
        created = 0
        skipped = 0
        for rel in rels:
            src_eid = eid_map.get(rel["src"])
            dst_eid = eid_map.get(rel["dst"])
            if not src_eid or not dst_eid:
                skipped += 1
                continue
            rel_type = rel["type"]
            session.run(
                f"""
                MATCH (a), (b)
                WHERE elementId(a) = $src AND elementId(b) = $dst
                CREATE (a)-[r:`{rel_type}` $props]->(b)
                """,
                src=src_eid,
                dst=dst_eid,
                props=rel.get("props", {}),
            )
            created += 1

    print(f"✓ Restored {len(nodes)} nodes, {created} relationships")
    if skipped:
        print(f"  ⚠ {skipped} relationships skipped (missing source/target)")

def list_backups():
    if not os.path.isdir(BACKUP_DIR):
        print("No backups directory found.")
        return
    files = sorted(f for f in os.listdir(BACKUP_DIR) if f.endswith(".json"))
    if not files:
        print("No backups found.")
        return
    print(f"Available backups ({len(files)}):\n")
    for f in files:
        path = os.path.join(BACKUP_DIR, f)
        size_mb = os.path.getsize(path) / 1024 / 1024
        print(f"  {f}  ({size_mb:.1f} MB)")

def main():
    parser = argparse.ArgumentParser(description="Neo4j database management: backup, delete, restore")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("backup", help="Create a backup of the database")

    sub.add_parser("delete", help="Wipe the database (automatic backup first)")

    p_restore = sub.add_parser("restore", help="Restore from a backup file")
    p_restore.add_argument("file", nargs="?", default=None, help="Backup file path (default: latest)")

    sub.add_parser("list", help="List available backups")

    args = parser.parse_args()
    driver = get_driver()

    try:
        if args.command == "backup":
            backup(driver)

        elif args.command == "delete":
            print("Creating automatic backup before delete...")
            backup(driver)
            print()
            delete_all(driver)

        elif args.command == "restore":
            backup_path = args.file or get_latest_backup()
            if not backup_path:
                print("✗ No backup files found.")
                sys.exit(1)
            print("Wiping current database before restore...")
            delete_all(driver)
            print()
            restore(driver, backup_path)

        elif args.command == "list":
            list_backups()
    finally:
        driver.close()


if __name__ == "__main__":
    main()
