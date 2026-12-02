"""Élément recherchable : passage, tableau, figure, photo ou page.

Un élément porte (1) le texte à indexer avec BGE-M3, (2) éventuellement une image à indexer
avec l'encodeur texte-image, et (3) ses métadonnées, recopiées dans la charge utile Qdrant
et dans PostgreSQL pour permettre le filtrage par groupe et des citations vérifiables.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

from .inventaire import DocumentInventaire

TYPES = ("passage", "tableau", "figure", "photo", "page")


def identifiant(document_id: str, page: int, type_element: str, numero: int) -> str:
    """Ex. manuel_pompe_cp50#p09#tableau01 : lisible, unique et stable d'une ingestion à l'autre."""
    return f"{document_id}#p{page:02d}#{type_element}{numero:02d}"


@dataclass
class Element:
    element_id: str
    document_id: str
    version: str
    page: int
    type_element: str                       # passage | tableau | figure | photo | page
    equipement_id: list[str]
    famille: str
    groupes_acces: list[str]
    titre_document: str
    langue: str
    usage_test: str
    numero_element: str = ""                # ex. « Tableau 8.1 », « Figure 7.1 »
    section: str = ""                       # titre de section de la page
    texte: str = ""                         # extrait affiché à l'utilisateur
    texte_index: str = ""                   # texte encodé par BGE-M3 (avec contexte)
    source_texte: str = "natif"             # natif | ocr | inventaire
    confiance_ocr: Optional[float] = None
    image_locale: str = ""                  # chemin local de l'image (encodeur texte-image)
    objet_minio: str = ""                   # clé MinIO de l'image de l'élément
    page_objet_minio: str = ""              # clé MinIO du rendu de la page d'origine
    index_texte: bool = False
    index_image: bool = False
    bbox: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.type_element not in TYPES:
            raise ValueError(f"type_element inconnu : {self.type_element}")

    @classmethod
    def depuis_document(cls, doc: DocumentInventaire, page: int, type_element: str, numero: int, **kw) -> "Element":
        return cls(element_id=identifiant(doc.document_id, page, type_element, numero),
                   document_id=doc.document_id, version=doc.version, page=page, type_element=type_element,
                   equipement_id=list(doc.equipement_id), famille=doc.famille,
                   groupes_acces=list(doc.groupes_acces), titre_document=doc.titre, langue=doc.langue,
                   usage_test=doc.usage_test, **kw)

    def payload(self) -> dict:
        """Charge utile Qdrant / ligne PostgreSQL (sans les chemins locaux)."""
        d = asdict(self)
        for cle in ("texte_index", "image_locale", "index_texte", "index_image"):
            d.pop(cle)
        return d
