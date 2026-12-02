"""Stockage des métadonnées (PostgreSQL) et des fichiers (MinIO), outils imposés.

PostgreSQL : table documents (copie de l'inventaire) et table elements (une ligne par élément,
             avec groupes_acces en colonne pour les contrôles d'accès de l'API).
MinIO      : bucket unique ; clés  originaux/<fichier>, pages/<doc>/pNNN.png,
             figures/<element>.png, photos/<doc>.jpg
"""
from __future__ import annotations

import json
import mimetypes
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    document_id   TEXT PRIMARY KEY,
    fichier       TEXT NOT NULL,
    titre         TEXT NOT NULL,
    famille       TEXT NOT NULL,
    version       TEXT NOT NULL,
    format        TEXT NOT NULL,
    nb_pages      INTEGER NOT NULL,
    groupes_acces TEXT[] NOT NULL,
    objet_minio   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS elements (
    element_id       TEXT PRIMARY KEY,
    document_id      TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    page             INTEGER NOT NULL,
    type_element     TEXT NOT NULL,
    groupes_acces    TEXT[] NOT NULL,
    objet_minio      TEXT,
    page_objet_minio TEXT,
    payload          JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS elements_document ON elements(document_id);
CREATE TABLE IF NOT EXISTS journal_acces (
    id          BIGSERIAL PRIMARY KEY,
    horodatage  TIMESTAMPTZ NOT NULL DEFAULT now(),
    utilisateur TEXT NOT NULL,
    ressource   TEXT NOT NULL,
    decision    TEXT NOT NULL
);
"""


class StockagePostgres:
    def __init__(self, dsn: str):
        import psycopg

        self.conn = psycopg.connect(dsn, autocommit=True)
        self.conn.execute(SCHEMA)

    def remplacer_document(self, doc, objet_minio: str, elements: list) -> None:
        """Supprime puis réinsère un document et ses éléments : une ré-ingestion ne laisse
        jamais d'éléments obsolètes."""
        with self.conn.transaction():
            self.conn.execute("DELETE FROM documents WHERE document_id = %s", (doc.document_id,))
            self.conn.execute(
                "INSERT INTO documents VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (doc.document_id, doc.fichier, doc.titre, doc.famille, doc.version, doc.format,
                 doc.nb_pages, doc.groupes_acces, objet_minio))
            with self.conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO elements VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    [(e.element_id, e.document_id, e.page, e.type_element, e.groupes_acces,
                      e.objet_minio or None, e.page_objet_minio or None,
                      json.dumps(e.payload(), ensure_ascii=False)) for e in elements])

    def supprimer_absents(self, ids_presents: list[str]) -> int:
        cur = self.conn.execute("DELETE FROM documents WHERE NOT (document_id = ANY(%s))", (ids_presents,))
        return cur.rowcount

    def fermer(self) -> None:
        self.conn.close()


class StockageMinio:
    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str):
        from minio import Minio

        self.client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)
        self.bucket = bucket
        if not self.client.bucket_exists(bucket):
            self.client.make_bucket(bucket)

    def deposer(self, chemin_local: Path, cle: str) -> None:
        type_mime = mimetypes.guess_type(str(chemin_local))[0] or "application/octet-stream"
        self.client.fput_object(self.bucket, cle, str(chemin_local), content_type=type_mime)

    def deposer_dossier(self, racine: Path) -> int:
        n = 0
        for f in racine.rglob("*"):
            if f.is_file():
                self.deposer(f, f.relative_to(racine).as_posix())
                n += 1
        return n
