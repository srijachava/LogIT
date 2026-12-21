"""Build an allowlisted source-only archive. No .env, keys, local databases or logs."""
import tarfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
archive = root / ".local" / "oracle-source.tar.gz"
archive.parent.mkdir(exist_ok=True)
files = ["Caddyfile", "compose.yaml", "compose.production.yaml", "backend/Dockerfile",
         "backend/requirements.lock", "backend/.dockerignore", "frontend/.dockerignore",
         "frontend/Dockerfile","frontend/package-lock.json","frontend/package.json",
         "frontend/next.config.ts","frontend/tsconfig.json"]
for folder, extensions in [("frontend/app",{".tsx",".ts",".css"}),("backend/app",{".py",".sql"})]:
    files.extend(str(p.relative_to(root)) for p in (root/folder).rglob("*") if p.suffix in extensions)
with tarfile.open(archive,"w:gz") as tar:
    for name in sorted(files):
        path = root/name
        if path.resolve()!=path or not path.is_file():
            raise ValueError(name)
        tar.add(path,arcname=name,recursive=False)
print(f"Packaged {len(files)} source files")
