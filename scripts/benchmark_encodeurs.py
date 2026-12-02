"""Benchmark des encodeurs texte-image (exigé : au moins 2 modèles).

Usage :  python scripts/benchmark_encodeurs.py
         python scripts/benchmark_encodeurs.py --encodeurs st:clip-ViT-B-32-multilingual-v1 openclip:ViT-B-32/laion2b_s34b_b79k

Mêmes conditions pour chaque encodeur : les mêmes 44 images du corpus (figures, photos, pages
scannées issues de data/elements.jsonl), les mêmes 20 requêtes EN FRANÇAIS
(eval/requetes_benchmark_images.csv, avec les images attendues), même machine, un processus
séparé par encodeur. La recherche se fait par similarité cosinus sur toutes les images (sans
filtre d'accès : on mesure l'encodeur seul).
Qualité : Recall@5 et MRR@10. Résultats : eval/benchmark_outils.csv et
eval/benchmark_encodeurs_details.csv (rang de la bonne image pour chaque requête).
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import REGLAGES as R  # noqa: E402
from src.evaluation_commune import ecrire_benchmark, mrr_a_k, premier_rang, rappel_a_k  # noqa: E402
from src.indexation.encodeurs import ENCODEURS_IMAGE  # noqa: E402

REQUETES = R.racine / "eval" / "requetes_benchmark_images.csv"


def un_encodeur(spec: str) -> dict:
    import numpy as np

    from src.indexation.encodeurs import charger_encodeur_image
    from src.indexation.mesures import mesurer

    elements = [json.loads(l) for l in (R.data_dir / "elements.jsonl").read_text(encoding="utf-8").splitlines()]
    images = [e for e in elements if e["index_image"] and Path(e["image_locale"]).is_file()]
    with open(REQUETES, encoding="utf-8", newline="") as f:
        requetes = list(csv.DictReader(f))
    with mesurer() as m:
        enc = charger_encodeur_image(spec)
        vec_images = np.array(enc.encoder_images([e["image_locale"] for e in images]))
        vec_requetes = np.array(enc.encoder_textes([q["requete"] for q in requetes]))
    scores = vec_requetes @ vec_images.T                    # vecteurs normalisés : cosinus
    rangs, details = [], []
    for q, ligne in zip(requetes, scores):
        ordre = [images[i]["element_id"] for i in np.argsort(-ligne)[:10]]
        attendus = {x.strip() for x in q["elements_attendus"].split(";")}
        r = premier_rang(ordre, attendus)
        rangs.append(r)
        details.append({"encodeur": spec, "requete_id": q["requete_id"], "rang_premier_bon": r or "",
                        "top1": ordre[0], "score_top1": round(float(ligne.max()), 3)})
    return {"encodeur": spec, "images": len(images), "requetes": len(requetes),
            "recall5": rappel_a_k(rangs, 5), "mrr10": mrr_a_k(rangs, 10),
            "secondes": round(m.secondes, 1), "memoire_pic_mo": m.memoire_pic_mo, "details": details}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--un-seul", help=argparse.SUPPRESS)
    p.add_argument("--encodeurs", nargs="+", default=list(ENCODEURS_IMAGE))
    a = p.parse_args()
    if a.un_seul:
        print("RESULTAT_JSON=" + json.dumps(un_encodeur(a.un_seul)))
        return 0

    resultats = []
    for spec in a.encodeurs:
        print(f"Encodeur {spec} (processus séparé ; téléchargement au premier lancement)...")
        sortie = subprocess.run([sys.executable, __file__, "--un-seul", spec], capture_output=True, text=True)
        ligne = next((l for l in sortie.stdout.splitlines() if l.startswith("RESULTAT_JSON=")), None)
        if ligne is None:
            print(f"  ÉCHEC {spec} :\n{sortie.stderr[-1500:]}")
            continue
        r = json.loads(ligne.split("=", 1)[1])
        resultats.append(r)
        print(f"  Recall@5 {r['recall5']:.0%}  MRR@10 {r['mrr10']:.2f}  {r['secondes']} s  {r['memoire_pic_mo']:.0f} Mo")
    if not resultats:
        return 1

    meilleur = max(resultats, key=lambda r: (r["recall5"], r["mrr10"], -r["secondes"]))
    lignes = [{
        "composant": "Encodeur texte-image", "option": r["encodeur"],
        "qualite": f"Recall@5 {r['recall5']:.0%} ({round(r['recall5'] * r['requetes'])}/{r['requetes']} requêtes) ; MRR@10 {r['mrr10']:.2f}",
        "temps": f"{r['secondes']} s (chargement + {r['images']} images + {r['requetes']} requêtes)",
        "memoire": f"{r['memoire_pic_mo']:.0f} Mo (pic)", "licence": ENCODEURS_IMAGE.get(r["encodeur"], "?"),
        "decision": "Retenu" if r is meilleur else "Écarté",
        "details": "20 requêtes en français, 44 images du corpus, CPU",
    } for r in resultats]
    ecrire_benchmark(R.racine / "eval" / "benchmark_outils.csv", "Encodeur texte-image", lignes)
    with open(R.racine / "eval" / "benchmark_encodeurs_details.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["encodeur", "requete_id", "rang_premier_bon", "top1", "score_top1"])
        w.writeheader()
        for r in resultats:
            w.writerows(r["details"])
    print(f"\nRetenu : {meilleur['encodeur']} -> mettre CLIP_MODEL={meilleur['encodeur']} dans .env, "
          "puis relancer python scripts/index.py --seulement images")
    return 0


if __name__ == "__main__":
    sys.exit(main())
