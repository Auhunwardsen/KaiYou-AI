"""Seed Blackhole from explicitly named project guides without scanning user folders."""
from pathlib import Path
from kaiyou import absorb, guide_catalog


def main():
    suite = Path(__file__).resolve().parents[2]
    catalog = guide_catalog.load_catalog(suite)
    if not catalog or not catalog[0]:
        raise SystemExit("No current guides available in docs/catalog.json")
    docs = [path for paths in catalog[0].values() for path in paths]
    Path(absorb.root()).mkdir(parents=True, exist_ok=True)
    memory = absorb._memory()
    updated = 0
    try:
        for file in docs:
            if file.resolve() == file and file.is_file():
                updated += memory.absorb(file) is not None
        print(f"{updated} new or changed guides from {len(docs)} eligible files.")
    finally:
        memory.close()


if __name__ == "__main__":
    main()
