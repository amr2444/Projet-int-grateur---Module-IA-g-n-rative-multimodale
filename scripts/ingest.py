"""Ingestion complète du corpus MaintiDoc (livrable 2, partie 2.1).

Usage :
    python scripts/ingest.py --corpus corpus/                       # tout le corpus
    python scripts/ingest.py --corpus corpus/ --documents manuel_pompe_cp50 codes_alarme_pompes
    python scripts/ingest.py --corpus corpus/ --ocr easyocr
    python scripts/ingest.py --corpus corpus/ --sans-stockage         # sans Docker (essai à blanc)

Étapes : lecture de l'inventaire -> extraction (PyMuPDF / OCR) -> découpage -> métadonnées ->
écriture de data/elements.jsonl -> dépôt des fichiers dans MinIO et des métadonnées dans
PostgreSQL. L'indexation (embeddings + Qdrant) est faite ensuite par scripts/index.py.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import REGLAGES as R  # noqa: E402
from src.ingestion.extraction_pdf import extraire  # noqa: E402
from src.ingestion.inventaire import lire_inventaire  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description="Ingestion du corpus MaintiDoc")
    p.add_argument("--corpus", type=Path, default=R.corpus, help="dossier du corpus (contient inventaire.csv)")
    p.add_argument("--documents", nargs="*", help="limiter à quelques document_id (pour commencer petit)")
    p.add_argument("--ocr", default=R.ocr_engine, choices=["tesseract", "easyocr"], help="moteur OCR")
    p.add_argument("--sans-stockage", action="store_true", help="ne pas écrire dans PostgreSQL ni MinIO")
    a = p.parse_args()

    corpus = a.corpus.resolve()
    documents = lire_inventaire(corpus / "inventaire.csv")
    if a.documents:
        inconnus = set(a.documents) - {d.document_id for d in documents}
        if inconnus:
            print(f"document_id inconnus : {sorted(inconnus)}")
            return 1
        documents = [d for d in documents if d.document_id in a.documents]

    objets = R.data_dir / "objets"
    if objets.exists() and not a.documents:
        shutil.rmtree(objets)                  # ingestion complète : on repart de zéro
    objets.mkdir(parents=True, exist_ok=True)

    print(f"Corpus : {corpus}  |  {len(documents)} document(s)  |  OCR : {a.ocr}\n")
    tous, temps, erreurs = [], {}, []
    for doc in documents:
        t0 = time.perf_counter()
        try:
            elements = extraire(doc, corpus, objets, a.ocr, R.tesseract_cmd)
        except Exception as e:  # noqa: BLE001  – un document en erreur n'arrête pas tout
            erreurs.append(f"{doc.document_id} : {type(e).__name__} : {e}")
            print(f"  ÉCHEC {doc.document_id} : {e}")
            continue
        temps[doc.document_id] = time.perf_counter() - t0
        tous.append((doc, elements))
        types = Counter(e.type_element for e in elements)
        print(f"  {doc.document_id:42s} {doc.format:10s} {temps[doc.document_id]:6.1f} s  "
              + "  ".join(f"{k}={v}" for k, v in sorted(types.items())))

    # Fichier d'échange avec l'indexation (régénérable, ignoré par Git)
    sortie = R.data_dir / "elements.jsonl"
    mode = "a" if a.documents and sortie.exists() else "w"
    if mode == "a":                            # ingestion partielle : on remplace les documents traités
        traites = {d.document_id for d, _ in tous}
        anciens = [l for l in sortie.read_text(encoding="utf-8").splitlines()
                   if json.loads(l)["document_id"] not in traites]
        sortie.write_text("\n".join(anciens) + ("\n" if anciens else ""), encoding="utf-8")
    with open(sortie, "a" if mode == "a" else "w", encoding="utf-8") as f:
        for _, elements in tous:
            for e in elements:
                ligne = e.payload() | {"texte_index": e.texte_index, "image_locale": e.image_locale,
                                       "index_texte": e.index_texte, "index_image": e.index_image}
                f.write(json.dumps(ligne, ensure_ascii=False) + "\n")

    if not a.sans_stockage:
        from src.ingestion.stockage import StockageMinio, StockagePostgres
        t0 = time.perf_counter()
        minio = StockageMinio(R.minio_endpoint, R.minio_access_key, R.minio_secret_key, R.minio_bucket)
        pg = StockagePostgres(R.pg_dsn)
        for doc, elements in tous:
            cle_original = f"originaux/{doc.fichier}"
            minio.deposer(doc.chemin(corpus), cle_original)
            pg.remplacer_document(doc, cle_original, elements)
        n_objets = minio.deposer_dossier(objets)
        if not a.documents:
            supprimes = pg.supprimer_absents([d.document_id for d, _ in tous])
            if supprimes:
                print(f"\n{supprimes} document(s) absent(s) de l'inventaire supprimé(s) de PostgreSQL")
        pg.fermer()
        print(f"\nStockage : {len(tous)} original(aux) et {n_objets} image(s) dans MinIO, "
              f"métadonnées dans PostgreSQL ({time.perf_counter() - t0:.1f} s)")

    total = Counter(e.type_element for _, els in tous for e in els)
    resume = {
        "documents_traites": len(tous), "documents_en_erreur": erreurs,
        "elements_par_type": dict(total), "elements_total": sum(total.values()),
        "a_indexer_texte": sum(e.index_texte for _, els in tous for e in els),
        "a_indexer_image": sum(e.index_image for _, els in tous for e in els),
        "moteur_ocr": a.ocr, "duree_extraction_s": round(sum(temps.values()), 1),
    }
    (R.data_dir / "ingestion_resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nRésumé :", json.dumps(resume, ensure_ascii=False, indent=2))
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
