"""Vérifie que l'environnement MaintiDoc est prêt (étape 1 du livrable 2).

Usage :  python scripts/verifier_installation.py
Contrôle : version de Python, bibliothèques, fichier .env, services Docker (Qdrant,
PostgreSQL, MinIO), Tesseract et sa langue française. Chaque ligne affiche OK ou ÉCHEC
avec une piste de correction. Aucun modèle n'est téléchargé ici.
"""
from __future__ import annotations

import importlib
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

resultats: list[tuple[str, bool, str]] = []


def verifier(nom: str, ok: bool, detail: str = "") -> None:
    resultats.append((nom, ok, detail))
    print(f"[{'OK' if ok else 'ÉCHEC':5}] {nom}" + (f" – {detail}" if detail else ""))


# 1. Python
v = sys.version_info
verifier("Python 3.10 à 3.12", (3, 10) <= (v.major, v.minor) <= (3, 12),
         f"version {platform.python_version()} (3.11 recommandé)")

# 2. Bibliothèques
for module, paquet in [("fitz", "pymupdf"), ("torch", "torch"), ("sentence_transformers", "sentence-transformers"),
                       ("open_clip", "open_clip_torch"), ("pytesseract", "pytesseract"), ("easyocr", "easyocr"),
                       ("qdrant_client", "qdrant-client"), ("psycopg", "psycopg"), ("minio", "minio"),
                       ("fastapi", "fastapi"), ("streamlit", "streamlit"), ("yaml", "pyyaml"),
                       ("dotenv", "python-dotenv"), ("pytest", "pytest")]:
    try:
        m = importlib.import_module(module)
        verifier(f"bibliothèque {paquet}", True, getattr(m, "__version__", ""))
    except Exception as e:  # noqa: BLE001
        verifier(f"bibliothèque {paquet}", False, f"{type(e).__name__} : pip install -r requirements.txt")

# 3. Fichier .env
from src.config import REGLAGES as R  # noqa: E402

env = R.racine / ".env"
verifier("fichier .env présent", env.exists(), "copier .env.example en .env puis le remplir")
verifier("mots de passe renseignés dans .env",
         bool(R.pg_password and R.minio_access_key and len(R.minio_secret_key) >= 8),
         "POSTGRES_PASSWORD, MINIO_ACCESS_KEY et MINIO_SECRET_KEY (≥ 8 caractères)")

# 4. Services Docker
try:
    from qdrant_client import QdrantClient
    QdrantClient(url=R.qdrant_url, timeout=5).get_collections()
    verifier("Qdrant joignable", True, R.qdrant_url)
except Exception as e:  # noqa: BLE001
    verifier("Qdrant joignable", False, f"{type(e).__name__} : lancer docker compose up -d")

try:
    import psycopg
    with psycopg.connect(R.pg_dsn, connect_timeout=5) as c:
        version = c.execute("select version()").fetchone()[0].split(",")[0]
    verifier("PostgreSQL joignable", True, version)
except Exception as e:  # noqa: BLE001
    verifier("PostgreSQL joignable", False, f"{type(e).__name__} : docker compose up -d ; vérifier le mot de passe")

try:
    from minio import Minio
    client = Minio(R.minio_endpoint, R.minio_access_key, R.minio_secret_key, secure=False)
    client.bucket_exists(R.minio_bucket)
    verifier("MinIO joignable", True, R.minio_endpoint)
except Exception as e:  # noqa: BLE001
    verifier("MinIO joignable", False, f"{type(e).__name__} : docker compose up -d ; vérifier les clés")

# 5. Tesseract (OCR n°1)
try:
    import pytesseract
    if R.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = R.tesseract_cmd
    langues = pytesseract.get_languages(config="")
    verifier("Tesseract installé", True, str(pytesseract.get_tesseract_version()))
    verifier("Tesseract : langue française (fra)", "fra" in langues, f"langues : {', '.join(langues)}")
except Exception as e:  # noqa: BLE001
    verifier("Tesseract installé", False,
             f"{type(e).__name__} : installer Tesseract (voir README) ou renseigner TESSERACT_CMD")

# 6. Corpus
verifier("corpus/inventaire.csv présent", R.inventaire.exists())
verifier("Docker en ligne de commande", shutil.which("docker") is not None)

echecs = [n for n, ok, _ in resultats if not ok]
print("\n" + ("Tout est prêt." if not echecs else f"{len(echecs)} point(s) à corriger : " + " ; ".join(echecs)))
sys.exit(0 if not echecs else 1)
