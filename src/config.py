"""Configuration centrale de MaintiDoc, lue dans le fichier .env (voir .env.example).

Tous les modules importent leurs réglages d'ici : un seul endroit à modifier.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parent.parent
load_dotenv(RACINE / ".env")


def _env(nom: str, defaut: str = "") -> str:
    return os.getenv(nom, defaut).strip()


@dataclass(frozen=True)
class Reglages:
    # Chemins
    racine: Path = RACINE
    corpus: Path = RACINE / "corpus"
    inventaire: Path = RACINE / "corpus" / "inventaire.csv"
    utilisateurs: Path = RACINE / "config" / "utilisateurs.yaml"
    data_dir: Path = field(default_factory=lambda: RACINE / _env("DATA_DIR", "data"))

    # Qdrant
    qdrant_url: str = field(default_factory=lambda: _env("QDRANT_URL", "http://localhost:6333"))
    collection_textes: str = "maintidoc_textes"
    collection_images: str = "maintidoc_images"

    # PostgreSQL
    pg_host: str = field(default_factory=lambda: _env("POSTGRES_HOST", "localhost"))
    pg_port: int = field(default_factory=lambda: int(_env("POSTGRES_PORT", "5432")))
    pg_db: str = field(default_factory=lambda: _env("POSTGRES_DB", "maintidoc"))
    pg_user: str = field(default_factory=lambda: _env("POSTGRES_USER", "maintidoc"))
    pg_password: str = field(default_factory=lambda: _env("POSTGRES_PASSWORD"))

    # MinIO
    minio_endpoint: str = field(default_factory=lambda: _env("MINIO_ENDPOINT", "localhost:9000"))
    minio_access_key: str = field(default_factory=lambda: _env("MINIO_ACCESS_KEY"))
    minio_secret_key: str = field(default_factory=lambda: _env("MINIO_SECRET_KEY"))
    minio_bucket: str = field(default_factory=lambda: _env("MINIO_BUCKET", "maintidoc"))

    # Modèles
    text_model: str = field(default_factory=lambda: _env("TEXT_MODEL", "BAAI/bge-m3"))
    clip_model: str = field(default_factory=lambda: _env("CLIP_MODEL", "st:clip-ViT-B-32-multilingual-v1"))

    # OCR
    ocr_engine: str = field(default_factory=lambda: _env("OCR_ENGINE", "tesseract"))
    tesseract_cmd: str = field(default_factory=lambda: _env("TESSERACT_CMD"))

    @property
    def pg_dsn(self) -> str:
        return (f"host={self.pg_host} port={self.pg_port} dbname={self.pg_db} "
                f"user={self.pg_user} password={self.pg_password}")


REGLAGES = Reglages()
