"""One reproducible database image for isolated checks, release and production."""
from hashlib import sha256
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "infrastructure/postgres/Dockerfile"


def image_tag():
    return "networkis-db:pgvector-" + sha256(DOCKERFILE.read_bytes().replace(b'\r\n', b'\n')).hexdigest()[:16]


def ensure_image(docker):
    tag = image_tag()
    result = subprocess.run([docker, "image", "inspect", tag, "--format", "{{.Id}}"],
                            capture_output=True, text=True)
    if result.returncode:
        subprocess.run([docker, "build", "--file", str(DOCKERFILE), "--tag", tag,
                        str(DOCKERFILE.parent)], check=True)
        result = subprocess.run([docker, "image", "inspect", tag, "--format", "{{.Id}}"],
                                capture_output=True, text=True, check=True)
    return result.stdout.strip()
