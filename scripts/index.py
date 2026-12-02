"""Indexation (livrable 2, partie 2.2) : data/elements.jsonl -> Qdrant.

Usage :
    python scripts/index.py                      # index texte (BGE-M3) + index images (CLIP_MODEL du .env)
    python scripts/index.py --seulement texte
    python scripts/index.py --clip openclip:xlm-roberta-base-ViT-B-32/laion5b_s13b_b90k

Les modèles sont téléchargés depuis Hugging Face au premier lancement (BGE-M3 ≈ 2,3 Go,
CLIP ≈ 0,6 à 1,2 Go), puis gardés en cache. Résultat : data/index_resume.json (modèles,
nombre de vecteurs, temps et mémoire), à reporter dans le README et le rapport.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import REGLAGES as R  # noqa: E402
from src.indexation.mesures import mesurer  # noqa: E402
from src.indexation.qdrant_store import connecter, inserer, recreer_collection  # noqa: E402

CHAMPS_LOCAUX = ("texte_index", "image_locale", "index_texte", "index_image")


def main() -> int:
    p = argparse.ArgumentParser(description="Indexation MaintiDoc dans Qdrant")
    p.add_argument("--seulement", choices=["texte", "images"], help="n'indexer qu'une des deux collections")
    p.add_argument("--clip", default=R.clip_model, help="encodeur texte-image (défaut : CLIP_MODEL du .env)")
    a = p.parse_args()

    fichier = R.data_dir / "elements.jsonl"
    if not fichier.exists():
        print("data/elements.jsonl introuvable : lancer d'abord python scripts/ingest.py --corpus corpus/")
        return 1
    elements = [json.loads(l) for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip()]
    client = connecter(R.qdrant_url)
    resume = {"qdrant": R.qdrant_url}

    if a.seulement in (None, "texte"):
        from src.indexation.encodeurs import EncodeurTexteBGE
        a_indexer = [e for e in elements if e["index_texte"] and e["texte_index"].strip()]
        with mesurer() as m_chargement:
            enc = EncodeurTexteBGE(R.text_model)
        with mesurer() as m:
            vecteurs = enc.encoder([e["texte_index"] for e in a_indexer])
            recreer_collection(client, R.collection_textes, enc.dim)
            inserer(client, R.collection_textes,
                    [{k: v for k, v in e.items() if k not in CHAMPS_LOCAUX} | {"modele": enc.nom} for e in a_indexer],
                    vecteurs)
        resume["texte"] = {"modele": enc.nom, "dimension": enc.dim, "vecteurs": len(a_indexer),
                           "chargement_s": round(m_chargement.secondes, 1), "indexation_s": round(m.secondes, 1),
                           "memoire_pic_mo": max(m_chargement.memoire_pic_mo, m.memoire_pic_mo)}
        print(f"Index texte : {len(a_indexer)} vecteurs ({enc.nom}, dim {enc.dim}) en {m.secondes:.1f} s")
        del enc

    if a.seulement in (None, "images"):
        from src.indexation.encodeurs import charger_encodeur_image
        a_indexer = [e for e in elements if e["index_image"] and Path(e["image_locale"]).is_file()]
        with mesurer() as m_chargement:
            enc = charger_encodeur_image(a.clip)
        with mesurer() as m:
            vecteurs = enc.encoder_images([e["image_locale"] for e in a_indexer])
            recreer_collection(client, R.collection_images, enc.dim)
            inserer(client, R.collection_images,
                    [{k: v for k, v in e.items() if k not in CHAMPS_LOCAUX} | {"modele": enc.nom} for e in a_indexer],
                    vecteurs)
        resume["images"] = {"modele": enc.nom, "dimension": enc.dim, "vecteurs": len(a_indexer),
                            "chargement_s": round(m_chargement.secondes, 1), "indexation_s": round(m.secondes, 1),
                            "memoire_pic_mo": max(m_chargement.memoire_pic_mo, m.memoire_pic_mo)}
        print(f"Index images : {len(a_indexer)} vecteurs ({enc.nom}, dim {enc.dim}) en {m.secondes:.1f} s")

    (R.data_dir / "index_resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
