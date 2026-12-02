"""Contrôle de cohérence entre l'ingestion (data/elements.jsonl) et corpus/inventaire.csv.

Usage :  python scripts/verifier_ingestion.py
Vérifie :
1. chaque élément porte les métadonnées obligatoires (document_id, version, page, element_id,
   type_element, equipement_id, famille, groupes_acces) identiques à l'inventaire ;
2. chaque figure / tableau déclaré dans la colonne elements_visuels de l'inventaire
   (ex. « fig 7.1 p.8 ; tableau 8.1 p.9 ») est retrouvé avec ce numéro, à cette page ;
3. chaque document de l'inventaire a produit au moins un élément indexable.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import REGLAGES as R  # noqa: E402
from src.ingestion.inventaire import lire_inventaire  # noqa: E402

OBLIGATOIRES = ["document_id", "version", "page", "element_id", "type_element",
                "equipement_id", "famille", "groupes_acces"]
PREFIXES = {"fig": "Figure", "tableau": "Tableau", "planche": "Planche", "folio": "Folio",
            "schéma": "Schéma", "table": "Table"}
_VISUEL = re.compile(r"(fig|tableau|planche|folio|schéma|table)\s+([\w.]+)\s+p\.(\d+)", re.IGNORECASE)


def _norm(numero: str) -> str:
    """« Table 1 » (documents en anglais) et « Tableau 1 » désignent le même type d'élément."""
    n = numero.lower().strip()
    return "tableau" + n[len("table"):] if n.startswith("table ") else n


def main() -> int:
    inventaire = {d.document_id: d for d in lire_inventaire(R.inventaire)}
    elements = [json.loads(l) for l in (R.data_dir / "elements.jsonl").read_text(encoding="utf-8").splitlines()]
    erreurs = []

    # 1. Métadonnées
    for e in elements:
        manquants = [c for c in OBLIGATOIRES if e.get(c) in (None, "", [])]
        if manquants:
            erreurs.append(f"{e.get('element_id')} : métadonnées manquantes {manquants}")
            continue
        d = inventaire.get(e["document_id"])
        if d is None:
            erreurs.append(f"{e['element_id']} : document absent de l'inventaire")
        elif (e["groupes_acces"] != d.groupes_acces or e["version"] != d.version
              or e["famille"] != d.famille or e["equipement_id"] != d.equipement_id):
            erreurs.append(f"{e['element_id']} : métadonnées différentes de l'inventaire")

    # 2. Figures et tableaux déclarés
    trouves = defaultdict(set)
    for e in elements:
        if e["numero_element"]:
            numero = e["numero_element"].split(" (partie")[0]
            trouves[e["document_id"]].add((_norm(numero), e["page"]))
    attendus = retrouves = 0
    manquants_visuels = []
    for d in inventaire.values():
        for prefixe, num, page in _VISUEL.findall(d.elements_visuels):
            attendus += 1
            cle = (_norm(f"{PREFIXES[prefixe.lower()]} {num}"), int(page))
            if cle in trouves[d.document_id]:
                retrouves += 1
            else:
                manquants_visuels.append(f"{d.document_id} : {prefixe} {num} p.{page}")

    # 3. Documents sans élément indexable
    indexables = {e["document_id"] for e in elements if e.get("index_texte") or e.get("index_image")}
    for doc_id in inventaire:
        if doc_id not in indexables:
            erreurs.append(f"{doc_id} : aucun élément indexable")

    print(f"Éléments contrôlés           : {len(elements)}")
    print(f"Métadonnées / documents      : {'OK' if not erreurs else f'{len(erreurs)} erreur(s)'}")
    print(f"Figures et tableaux déclarés : {retrouves}/{attendus} retrouvés avec le bon numéro et la bonne page")
    scannes = {d.document_id for d in inventaire.values() if d.format == "pdf_scanne"}
    for m in manquants_visuels:
        cause = " (document scanné : structure non reconstruite par l'OCR, page indexée comme image)" \
            if m.split(" :")[0] in scannes else ""
        print("  non retrouvé :", m + cause)
    for err in erreurs[:30]:
        print("  ERREUR :", err)
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
