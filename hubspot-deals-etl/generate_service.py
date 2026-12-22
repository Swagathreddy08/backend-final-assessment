"""Materialize the pinned DLT generator first, then apply the reviewed Flask overlay."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
UPSTREAM = "https://github.com/Glynac-AI/Backend-Tools-and-assessment.git"
REVISION = "fdb987fe4583d4a5ec9bafa2597256c06a724dae"
DOCKER = """FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py smoke.py smoke_client.py live_smoke.py live_recovery.py ./
COPY services/__init__.py services/hubspot_api_service.py services/data_source.py services/extraction_service.py ./services/
RUN groupadd -g 10001 app && useradd -m -u 10001 -g app app && mkdir /state && chown app:app /state
USER app
EXPOSE 5200
CMD ["gunicorn","--bind","0.0.0.0:5200","--workers","1","--threads","4","app:app"]
"""
REQUIREMENTS = """dlt[postgres]>=1.0,<2
Flask>=3.0,<4
flask-restx>=1.3,<2
gunicorn>=23,<24
psycopg2-binary>=2.9,<3
"""

def generate(output):
    if output.exists():
        raise SystemExit("Output exists; choose a fresh directory")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "upstream"
        subprocess.run(["git", "clone", UPSTREAM, str(root)], check=True)
        subprocess.run(["git", "checkout", "--detach", REVISION], cwd=root, check=True)
        config = json.loads((HERE / "generator-config.json").read_text())
        config_file = root / "assessment-config.json"
        config_file.write_text(json.dumps(config))
        subprocess.run(["python", "dlt_generator.py", "-c", config_file.name], cwd=root, check=True)
        generated = root / config["project_name"]
        for required in ("app.py", "services", "docs", "docker-compose.yml"):
            if not (generated / required).exists():
                raise RuntimeError(f"Missing generated component: {required}")
        shutil.copytree(generated, output)
    for name in ("app.py",):
        shutil.copy2(HERE / "flask_app.py", output / name)
    for relative in (
        ".env.example", ".dockerignore", "README.md", "smoke.py", "smoke_client.py",
        "live_smoke.py", "live_recovery.py",
        "services/__init__.py", "services/hubspot_api_service.py", "services/data_source.py",
        "services/extraction_service.py", "docs/api-integration.md",
        "docs/database-schema.md", "docs/api-documentation.md",
    ):
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(HERE / relative, target)
    # Explicit copy allowlist in the image prevents shipping obsolete template modules or secrets.
    for name in ("Dockerfile", "Dockerfile.dev", "Dockerfile.stage", "Dockerfile.prod"):
        (output / name).write_text(DOCKER)
    (output / "requirements.txt").write_text(REQUIREMENTS)
    # Both compose names point to the hardened lab-only config, not upstream default credentials.
    for name in ("compose.yaml", "docker-compose.yml"):
        shutil.copy2(HERE / "compose.yaml", output / name)
    (output / "README.md").write_text(
        "# Generated HubSpot Deals Flask service\n\n"
        "This directory was materialized with the pinned DLT generator, then updated for the "
        "HubSpot API and hardened single-tenant Flask runtime. Run only the supplied secure "
        "Compose configuration. Copy .env.example to .env and set unique values. "
        "For local development use port 5200; use PORT=5201 or PORT=5202 for isolated test deployments. "
        "The API exposes /health, /docs/, /openapi.json and /api/v1/ endpoints. "
        "The other template files are retained for structure review; they are not part of the running image.\n"
    )
    (output / "GENERATOR-PROVENANCE.json").write_text(json.dumps({
        "upstream": UPSTREAM, "revision": REVISION, "config": config,
        "overlay": "Flask RESTX + verified HubSpot DLT services and secure Docker configuration",
    }, indent=2) + "\n")
    print("Generated service structure and applied reviewed Flask overlay.")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    generate(p.parse_args().output.resolve())
