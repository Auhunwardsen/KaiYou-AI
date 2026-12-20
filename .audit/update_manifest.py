import hashlib
import os

manifest_path = "SHA256SUMS.txt"
if not os.path.exists(manifest_path):
    raise SystemExit(0)

updated_lines = []
changed = 0
with open(manifest_path, "r", encoding="utf-8", errors="ignore") as f:
    for line in f:
        stripped = line.rstrip("\r\n")
        if not stripped.strip() or stripped.lstrip().startswith("#"):
            updated_lines.append(stripped)
            continue
        parts = stripped.split(None, 1)
        if len(parts) == 2 and len(parts[0]) == 64:
            old_hash, raw_path = parts
            prefix = "*" if raw_path.startswith("*") else ""
            rel_path = raw_path[1:] if prefix else raw_path
            sep = stripped[64:len(stripped) - len(raw_path)]
            norm_path = rel_path.replace("/", os.sep)
            if os.path.isfile(norm_path):
                h = hashlib.sha256()
                with open(norm_path, "rb") as target:
                    for chunk in iter(lambda: target.read(65536), b""):
                        h.update(chunk)
                new_hash = h.hexdigest()
                if new_hash != old_hash:
                    changed += 1
                updated_lines.append(f"{new_hash}{sep}{prefix}{rel_path}")
            else:
                updated_lines.append(stripped)
        else:
            updated_lines.append(stripped)

with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(updated_lines) + "\n")

print(f"Updated SHA256SUMS.txt ({changed} refreshed).")