"""Accès aux métadonnées des éléments (PostgreSQL) et aux fichiers (MinIO) pour l'API.

Versions « mémoire » équivalentes pour les tests automatiques.
"""
from __future__ import annotations

from typing import Protocol


class Registre(Protocol):
    def element(self, element_id: str) -> dict | None: ...
    def page(self, document_id: str, page: int) -> dict | None: ...
    def journaliser(self, utilisateur: str, ressource: str, decision: str) -> None: ...


class Objets(Protocol):
    def lire(self, cle: str) -> bytes: ...


class RegistrePostgres:
    def __init__(self, dsn: str):
        import psycopg
        from psycopg.rows import dict_row

        self.conn = psycopg.connect(dsn, autocommit=True, row_factory=dict_row)

    def element(self, element_id):
        ligne = self.conn.execute("SELECT payload FROM elements WHERE element_id = %s", (element_id,)).fetchone()
        return ligne["payload"] if ligne else None

    def page(self, document_id, page):
        ligne = self.conn.execute(
            "SELECT payload FROM elements WHERE document_id = %s AND page = %s AND type_element = 'page'",
            (document_id, page)).fetchone()
        return ligne["payload"] if ligne else None

    def journaliser(self, utilisateur, ressource, decision):
        self.conn.execute("INSERT INTO journal_acces (utilisateur, ressource, decision) VALUES (%s,%s,%s)",
                          (utilisateur, ressource, decision))


class ObjetsMinio:
    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str):
        from minio import Minio

        self.client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)
        self.bucket = bucket

    def lire(self, cle):
        reponse = self.client.get_object(self.bucket, cle)
        try:
            return reponse.read()
        finally:
            reponse.close()
            reponse.release_conn()


class RegistreMemoire:
    def __init__(self, elements: list[dict]):
        self.elements = {e["element_id"]: e for e in elements}
        self.journal: list[tuple[str, str, str]] = []

    def element(self, element_id):
        return self.elements.get(element_id)

    def page(self, document_id, page):
        return next((e for e in self.elements.values() if e["document_id"] == document_id
                     and e["page"] == page and e["type_element"] == "page"), None)

    def journaliser(self, utilisateur, ressource, decision):
        self.journal.append((utilisateur, ressource, decision))


class ObjetsMemoire:
    def __init__(self, contenus: dict[str, bytes]):
        self.contenus = contenus

    def lire(self, cle):
        return self.contenus[cle]
