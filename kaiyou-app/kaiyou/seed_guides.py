"""Seed Blackhole from explicitly named project guides without scanning user folders."""
from pathlib import Path
from kaiyou import absorb


def main():
    suite = Path(__file__).resolve().parents[2]
    docs = [suite / "START HERE.md", suite / "kaiyou-app" / "README.md",
            suite / "fl-companion" / "README.md", suite / "docs" / "reference" / "GPU_VIDEO.md",
            suite / "docs" / "reference" / "ON_DEVICE.md"]
    docs.extend(sorted((suite / "kaiyou-app" / "docs").glob("*.md")))
    Path(absorb.root()).mkdir(parents=True, exist_ok=True)
    memory = absorb._memory()
    updated = 0
    try:
        for file in docs:
            if file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(suite):
                updated += memory.absorb(file) is not None
        hits = memory.recall("NVENC")["evidence"]
        assert hits, "No NVENC reference found"
        print(f"{updated} new or changed guides. Blackhole retrieved {len(hits)} NVENC references.")
    finally:
        memory.close()


if __name__ == "__main__":
    main()
