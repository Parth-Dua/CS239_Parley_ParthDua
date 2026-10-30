"""Build the two CS 239 archives: {name}-{app}-{uid}-requirements.tar.gz and {name}-{app}-{uid}-whole.tar.gz."""
import os
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = "parley"
EXCLUDE = {".env", ".venv", "node_modules", "dist", "__pycache__", ".pytest_cache", ".ruff_cache", ".work", ".git",
           ".DS_Store", "parley_cs239.egg-info", "tsconfig.tsbuildinfo"}
WHOLE = ["README.md", "LICENSE", "pyproject.toml", "uv.lock", ".env.example", ".gitignore", "requirements.md",
         "policies.md", "src", "tests", "ui", "traces", "submission", "scripts"]


def skip(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
    return None if set(Path(info.name).parts) & EXCLUDE else info


def main() -> None:
    name, uid = os.getenv("CS239_NAME", "student"), os.getenv("CS239_UID", "uid")
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    req = out / f"{name}-{APP}-{uid}-requirements.tar.gz"
    with tarfile.open(req, "w:gz") as tar:
        tar.add(ROOT / "submission", arcname=APP, filter=skip)
    whole = out / f"{name}-{APP}-{uid}-whole.tar.gz"
    with tarfile.open(whole, "w:gz") as tar:
        for item in WHOLE:
            tar.add(ROOT / item, arcname=item, filter=skip)
        tar.add(ROOT / "README.md", arcname="src/README.md")  # required location in the course format
    print(f"Created {req.relative_to(ROOT)} and {whole.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
