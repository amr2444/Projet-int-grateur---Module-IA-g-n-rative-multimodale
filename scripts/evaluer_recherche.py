"""Première évaluation de la recherche (livrable 2, partie 2.5 + bonus Recall@5 / MRR@10).

Usage :  python scripts/evaluer_recherche.py

Pour chaque question de eval/questions_test.csv et pour les deux configurations
(« texte » : texte seul ; « texte_images » : texte + images fusionnés par RRF) :
  - recherche avec l'identité indiquée (contrôle d'accès actif) ;
  - rang du premier élément attendu (document_id + page) dans les 10 premiers ;
  - « dans_top5 » : oui / non ;
  - questions « acces » : vérifie que le document ciblé n'apparaît jamais.
Une photo est utilisée seulement par la configuration texte_images (la configuration
texte seul l'ignore, par définition).

Sorties : eval/resultats_evaluation.csv (une ligne par question et configuration) et
eval/resultats_metriques.json (Recall@5 et MRR@10 par configuration).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import REGLAGES as R  # noqa: E402
from src.evaluation_commune import mrr_a_k, rappel_a_k  # noqa: E402
from src.recherche.moteur import CONFIGS  # noqa: E402

QUESTIONS = R.racine / "eval" / "questions_test.csv"
_ATTENDU = re.compile(r"([a-z0-9_]+)\s+p\.(\d+)")
_CIBLE_ACCES = re.compile(r"accès refusé\s*:\s*([a-z0-9_]+)")


def lire_questions(chemin: Path = QUESTIONS) -> list[dict]:
    with open(chemin, encoding="utf-8", newline="") as f:
        questions = list(csv.DictReader(f))
    for q in questions:
        q["attendus"] = {(d, int(p)) for d, p in _ATTENDU.findall(q["elements_attendus"])}
        m = _CIBLE_ACCES.search(q["elements_attendus"])
        q["cible_interdite"] = m.group(1) if m else None
    return questions


def rang_premier_attendu(resultats: list[dict], attendus: set[tuple[str, int]]) -> int | None:
    for r in resultats:
        if (r["document_id"], r["page"]) in attendus:
            return r["rang"]
    return None


def evaluer(moteur, questions: list[dict]) -> tuple[list[dict], dict]:
    lignes, metriques = [], {}
    for config in CONFIGS:
        rangs, rang_par_question = [], {}
        for q in questions:
            photo = (R.racine / q["photo"]) if (q["photo"] and config == "texte_images") else None
            rep = moteur.rechercher(q["question"], q["utilisateur"], photo, config, k=10)
            res = rep["resultats"]
            top5 = " | ".join(f"{r['document_id']} p.{r['page']} ({r['type_element']})" for r in res[:5])
            ligne = {"question_id": q["question_id"], "config": config, "type_question": q["type_question"],
                     "utilisateur": q["utilisateur"], "photo_utilisee": "oui" if photo else "non",
                     "elements_attendus": q["elements_attendus"], "top5": top5}
            if q["cible_interdite"]:
                fuite = any(r["document_id"] == q["cible_interdite"] for r in res)
                ligne |= {"rang_premier_bon": "", "dans_top5": "", "acces_respecte": "non" if fuite else "oui"}
            else:
                rang = rang_premier_attendu(res, q["attendus"])
                rangs.append(rang)
                rang_par_question[q["question_id"]] = rang
                ligne |= {"rang_premier_bon": rang or "", "dans_top5": "oui" if rang and rang <= 5 else "non",
                          "acces_respecte": "oui"}
            lignes.append(ligne)
        acces = [l for l in lignes if l["config"] == config and l["type_question"] == "acces"]
        metriques[config] = {
            "questions_evaluees": len(rangs),
            "trouvees_top5": sum(1 for r in rangs if r and r <= 5),
            "recall@5": round(rappel_a_k(rangs, 5), 3),
            "mrr@10": round(mrr_a_k(rangs, 10), 3),
            "questions_acces": len(acces),
            "acces_respecte": sum(l["acces_respecte"] == "oui" for l in acces),
        }
        # Détail par type de question (photo, contradictoire, ambigu, texte)
        for t in sorted({q["type_question"] for q in questions if not q["cible_interdite"]}):
            rangs_t = [rang_par_question[q["question_id"]] for q in questions
                       if q["type_question"] == t and not q["cible_interdite"]]
            metriques[config][f"recall@5_{t}"] = round(rappel_a_k(rangs_t, 5), 3)
    return lignes, metriques


def main() -> int:
    from src.recherche.fabrique import construire_moteur

    questions = lire_questions()
    print(f"{len(questions)} questions, configurations : {', '.join(CONFIGS)}\n")
    lignes, metriques = evaluer(construire_moteur(), questions)
    colonnes = ["question_id", "config", "type_question", "utilisateur", "photo_utilisee", "elements_attendus",
                "rang_premier_bon", "dans_top5", "acces_respecte", "top5"]
    with open(R.racine / "eval" / "resultats_evaluation.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=colonnes)
        w.writeheader()
        w.writerows(lignes)
    (R.racine / "eval" / "resultats_metriques.json").write_text(json.dumps(metriques, ensure_ascii=False, indent=2),
                                                               encoding="utf-8")
    print(f"{'Question':9s} {'type':15s} " + "  ".join(f"{c:>14s}" for c in CONFIGS))
    for q in questions:
        cellules = []
        for c in CONFIGS:
            l = next(x for x in lignes if x["question_id"] == q["question_id"] and x["config"] == c)
            cellules.append(f"accès {l['acces_respecte']}" if q["cible_interdite"]
                            else (f"rang {l['rang_premier_bon']}" if l["rang_premier_bon"] else "absent"))
        print(f"{q['question_id']:9s} {q['type_question']:15s} " + "  ".join(f"{x:>14s}" for x in cellules))
    print("\n" + json.dumps(metriques, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
