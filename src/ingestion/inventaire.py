"""Lecture de corpus/inventaire.csv : source de vérité des métadonnées et des droits d'accès.

Les groupes d'accès d'un élément indexé viennent TOUJOURS de l'inventaire, jamais du contenu
du document (un document piégé ne peut donc pas s'attribuer des droits).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

FORMATS = {"pdf_texte", "pdf_scanne", "image"}


def _liste(valeur: str) -> list[str]:
    return [v.strip() for v in (valeur or "").split(";") if v.strip()]


@dataclass(frozen=True)
class DocumentInventaire:
    document_id: str
    fichier: str              # chemin relatif au dossier du corpus
    titre: str
    famille: str
    equipement_id: list[str]
    type_document: str
    version: str
    nb_pages: int
    langue: str
    format: str
    elements_visuels: str
    groupes_acces: list[str]
    usage_test: str

    def chemin(self, corpus: Path) -> Path:
        return corpus / self.fichier


def lire_inventaire(chemin: Path) -> list[DocumentInventaire]:
    documents = []
    with open(chemin, encoding="utf-8", newline="") as f:
        for i, ligne in enumerate(csv.DictReader(f), start=2):
            if ligne["format"] not in FORMATS:
                raise ValueError(f"inventaire.csv ligne {i} : format inconnu {ligne['format']!r}")
            groupes = _liste(ligne["groupe_acces"])
            if not groupes:
                # Un élément sans groupe serait visible par défaut : on refuse.
                raise ValueError(f"inventaire.csv ligne {i} : groupe_acces vide pour {ligne['document_id']}")
            documents.append(DocumentInventaire(
                document_id=ligne["document_id"],
                fichier=ligne["fichier"],
                titre=ligne["titre"],
                famille=ligne["famille_equipement"],
                equipement_id=_liste(ligne["equipement_id"]),
                type_document=ligne["type_document"],
                version=ligne["version"],
                nb_pages=int(ligne["nb_pages"]),
                langue=ligne["langue"],
                format=ligne["format"],
                elements_visuels=ligne["elements_visuels"],
                groupes_acces=groupes,
                usage_test=ligne["usage_test"],
            ))
    ids = [d.document_id for d in documents]
    doublons = {x for x in ids if ids.count(x) > 1}
    if doublons:
        raise ValueError(f"inventaire.csv : document_id en double {sorted(doublons)}")
    return documents
