"""Benchmark OCR (exigé : au moins 2 outils sur les documents scannés du corpus).

Usage :  python scripts/benchmark_ocr.py            (Tesseract fra contre EasyOCR fr)

Mêmes conditions pour chaque moteur : les 4 documents scannés (format = pdf_scanne dans
l'inventaire), mêmes pages rendues à 200 dpi, même machine, un processus séparé par moteur.
Qualité : taux d'erreur caractères (CER) et mots (WER) par rapport au texte de référence
(eval/ocr_reference/, texte exact des documents avant numérisation), et nombre de valeurs
critiques retrouvées (ex. « 25 N·m », « 2000 h »). Résultats : eval/benchmark_outils.csv
et eval/benchmark_ocr_details.csv.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import REGLAGES as R  # noqa: E402
from src.evaluation_commune import cer, compact, ecrire_benchmark, wer  # noqa: E402

MOTEURS = {"tesseract": "Apache-2.0", "easyocr": "Apache-2.0"}
REFERENCE = R.racine / "eval" / "ocr_reference"
# Valeurs dont la lecture correcte compte le plus pour les tests (contradictions, codes, dates)
VALEURS_CLES = {
    "proc_vidange_cp50_v1": ["25 N·m", "0,4 L", "ISO VG 68", "P-30", "PM-CP50-02", "2023"],
    "proc_vidange_huile_vs37_v1": ["2000 h", "18 L", "MD-Lub C46", "PM-VS37-02", "2021"],
    "checklist_inspection_pompes": ["5,9", "T-022", "POMPE-A-01", "2026-09-29", "13,8"],
    "proc_purge_condensats": ["A-40", "PM-AIR-06", "2 à 3 bar", "PS-11"],
}


def un_moteur(moteur: str) -> dict:
    """Exécuté dans un processus séparé : OCR de toutes les pages scannées avec un moteur."""
    import pymupdf
    from PIL import Image

    from src.indexation.mesures import mesurer
    from src.ingestion.inventaire import lire_inventaire
    from src.ingestion.ocr import ocr

    scannes = [d for d in lire_inventaire(R.inventaire) if d.format == "pdf_scanne"]
    pages = []
    for d in scannes:
        with pymupdf.open(d.chemin(R.corpus)) as pdf:
            for n, page in enumerate(pdf, start=1):
                pix = page.get_pixmap(dpi=200)
                pages.append((d.document_id, n, Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")))
    details, textes = [], {}
    with mesurer() as m:
        for doc_id, n, image in pages:
            res = ocr(image, moteur, R.tesseract_cmd)
            textes.setdefault(doc_id, []).append(res.texte)
            ref_fichier = REFERENCE / f"{doc_id}_p{n:02d}.txt"
            ref = ref_fichier.read_text(encoding="utf-8") if ref_fichier.exists() else ""
            details.append({"moteur": moteur, "document_id": doc_id, "page": n,
                            "cer": round(cer(ref, res.texte), 4), "wer": round(wer(ref, res.texte), 4),
                            "confiance": round(res.confiance, 3)})
    trouvees = total = 0
    for doc_id, valeurs in VALEURS_CLES.items():
        texte = compact(" ".join(textes.get(doc_id, [])))
        for v in valeurs:
            total += 1
            trouvees += compact(v) in texte
    return {"moteur": moteur, "pages": len(pages), "secondes": round(m.secondes, 1),
            "memoire_pic_mo": m.memoire_pic_mo, "details": details,
            "cer_moyen": sum(x["cer"] for x in details) / max(1, len(details)),
            "wer_moyen": sum(x["wer"] for x in details) / max(1, len(details)),
            "valeurs_trouvees": trouvees, "valeurs_total": total}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--un-seul", help=argparse.SUPPRESS)
    p.add_argument("--moteurs", nargs="+", default=list(MOTEURS))
    a = p.parse_args()
    if a.un_seul:                                     # mode sous-processus
        print("RESULTAT_JSON=" + json.dumps(un_moteur(a.un_seul)))
        return 0

    resultats = []
    for moteur in a.moteurs:
        print(f"OCR avec {moteur} (processus séparé)...")
        sortie = subprocess.run([sys.executable, __file__, "--un-seul", moteur], capture_output=True, text=True)
        ligne = next((l for l in sortie.stdout.splitlines() if l.startswith("RESULTAT_JSON=")), None)
        if ligne is None:
            print(f"  ÉCHEC {moteur} :\n{sortie.stderr[-1500:]}")
            continue
        r = json.loads(ligne.split("=", 1)[1])
        resultats.append(r)
        print(f"  CER {r['cer_moyen']:.1%}  WER {r['wer_moyen']:.1%}  valeurs clés {r['valeurs_trouvees']}/"
              f"{r['valeurs_total']}  {r['secondes']} s  {r['memoire_pic_mo']:.0f} Mo")
    if not resultats:
        return 1

    meilleur = min(resultats, key=lambda r: (r["cer_moyen"], -r["valeurs_trouvees"], r["secondes"]))
    lignes = [{
        "composant": "OCR", "option": r["moteur"],
        "qualite": f"CER {r['cer_moyen']:.1%} ; WER {r['wer_moyen']:.1%} ; valeurs clés {r['valeurs_trouvees']}/{r['valeurs_total']}",
        "temps": f"{r['secondes']} s pour {r['pages']} pages ({r['secondes'] / max(1, r['pages']):.1f} s/page)",
        "memoire": f"{r['memoire_pic_mo']:.0f} Mo (pic)", "licence": MOTEURS[r["moteur"]],
        "decision": "Retenu" if r is meilleur else "Écarté",
        "details": "4 documents scannés, 10 pages, 200 dpi, CPU",
    } for r in resultats]
    ecrire_benchmark(R.racine / "eval" / "benchmark_outils.csv", "OCR", lignes)
    with open(R.racine / "eval" / "benchmark_ocr_details.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["moteur", "document_id", "page", "cer", "wer", "confiance"])
        w.writeheader()
        for r in resultats:
            w.writerows(r["details"])
    print(f"\nRetenu : {meilleur['moteur']} -> mettre OCR_ENGINE={meilleur['moteur']} dans .env")
    return 0


if __name__ == "__main__":
    sys.exit(main())
