"""Recherche en ligne de commande (sans API ni interface).

Usage :
    python scripts/rechercher.py "Que signifie le code P-21 ?" --utilisateur tech_pompes
    python scripts/rechercher.py "Quel est ce voyant ?" --utilisateur tech_compresseurs --photo eval/photos/q06.jpg
    python scripts/rechercher.py "couple de serrage du couvercle de garniture" --utilisateur tech_pompes --config texte
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.recherche.fabrique import construire_moteur  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("question", nargs="?", default="")
    p.add_argument("--utilisateur", required=True)
    p.add_argument("--photo")
    p.add_argument("--config", default="texte_images", choices=["texte", "texte_images"])
    p.add_argument("-k", type=int, default=5)
    a = p.parse_args()
    rep = construire_moteur().rechercher(a.question, a.utilisateur, a.photo, a.config, a.k)
    print(f"\n{a.utilisateur} ({', '.join(rep['groupes'])}) | {rep['config']} | listes : {', '.join(rep['listes'])} "
          f"| {rep['duree_ms']} ms\n")
    for r in rep["resultats"]:
        print(f"{r['rang']}. [{r['type_element']}] {r['document_id']} p.{r['page']} {r['numero_element']} "
              f"(RRF {r['score']:.4f})")
        if r["extrait"]:
            print("   " + r["extrait"][:160].replace("\n", " "))
    if not rep["resultats"]:
        print("Aucun document accessible ne correspond.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
