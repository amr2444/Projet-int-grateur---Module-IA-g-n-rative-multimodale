"""OCR local des pages scannées. Deux moteurs interchangeables (benchmark exigé) :
- tesseract : logiciel Tesseract 5 via pytesseract, langue « fra » ;
- easyocr   : réseau de neurones (détection CRAFT + reconnaissance), langue « fr ».

Chaque moteur renvoie le texte de la page (lignes dans l'ordre de lecture) et une confiance
moyenne entre 0 et 1, conservée dans les métadonnées de l'élément (confiance_ocr).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from PIL import Image


@dataclass
class ResultatOCR:
    texte: str
    confiance: float          # moyenne des confiances des mots retenus, 0 à 1
    moteur: str


def ocr_tesseract(image: Image.Image, cmd: str = "") -> ResultatOCR:
    import pytesseract

    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd
    d = pytesseract.image_to_data(image, lang="fra", config="--psm 3",
                                  output_type=pytesseract.Output.DICT)
    lignes: dict[tuple, list[str]] = {}
    confs = []
    for i, mot in enumerate(d["text"]):
        c = float(d["conf"][i])
        if not mot.strip() or c < 0:
            continue
        cle = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        lignes.setdefault(cle, []).append(mot)
        confs.append(c / 100)
    # Une ligne vide entre paragraphes : le découpage s'appuie dessus.
    texte, precedent = [], None
    for cle in sorted(lignes):
        if precedent and cle[:2] != precedent[:2]:
            texte.append("")
        texte.append(" ".join(lignes[cle]))
        precedent = cle
    return ResultatOCR("\n".join(texte), sum(confs) / len(confs) if confs else 0.0, "tesseract")


@lru_cache(maxsize=1)
def _lecteur_easyocr():
    import easyocr
    return easyocr.Reader(["fr"], gpu=False, verbose=False)


def ocr_easyocr(image: Image.Image) -> ResultatOCR:
    import numpy as np

    resultats = _lecteur_easyocr().readtext(np.asarray(image.convert("RGB")), paragraph=False)
    # Tri en ordre de lecture : par ligne (hauteur arrondie), puis de gauche à droite.
    resultats.sort(key=lambda r: (round(min(p[1] for p in r[0]) / 15), min(p[0] for p in r[0])))
    lignes, confs, y_prec = [], [], None
    for boite, texte, conf in resultats:
        y = min(p[1] for p in boite)
        if y_prec is not None and y - y_prec > 40:      # grand saut vertical : nouveau paragraphe
            lignes.append("")
        lignes.append(texte)
        confs.append(float(conf))
        y_prec = y
    return ResultatOCR("\n".join(lignes), sum(confs) / len(confs) if confs else 0.0, "easyocr")


def ocr(image: Image.Image, moteur: str = "tesseract", tesseract_cmd: str = "") -> ResultatOCR:
    if moteur == "tesseract":
        return ocr_tesseract(image, tesseract_cmd)
    if moteur == "easyocr":
        return ocr_easyocr(image)
    raise ValueError(f"Moteur OCR inconnu : {moteur} (tesseract ou easyocr)")
