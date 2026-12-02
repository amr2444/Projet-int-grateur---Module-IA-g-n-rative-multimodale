"""Mesure du temps et de la mémoire (pic de RSS du processus) pour les benchmarks et le README."""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass

import psutil


@dataclass
class Mesure:
    secondes: float = 0.0
    memoire_pic_mo: float = 0.0       # pic absolu de mémoire du processus pendant le bloc
    memoire_ajoutee_mo: float = 0.0   # pic moins la mémoire au début du bloc


@contextmanager
def mesurer(intervalle: float = 0.05):
    """with mesurer() as m: ...  -> m.secondes, m.memoire_pic_mo, m.memoire_ajoutee_mo"""
    proc = psutil.Process()

    def rss_mo() -> float:
        """Mémoire du processus ET de ses sous-processus (ex. tesseract.exe lancé par pytesseract)."""
        total = proc.memory_info().rss
        for enfant in proc.children(recursive=True):
            try:
                total += enfant.memory_info().rss
            except psutil.Error:
                pass
        return total / 2**20

    debut_mo = rss_mo()
    pic = [debut_mo]
    actif = [True]

    def echantillonner():
        while actif[0]:
            pic[0] = max(pic[0], rss_mo())
            time.sleep(intervalle)

    fil = threading.Thread(target=echantillonner, daemon=True)
    m = Mesure()
    t0 = time.perf_counter()
    fil.start()
    try:
        yield m
    finally:
        actif[0] = False
        fil.join()
        pic[0] = max(pic[0], rss_mo())
        m.secondes = time.perf_counter() - t0
        m.memoire_pic_mo = round(pic[0], 1)
        m.memoire_ajoutee_mo = round(pic[0] - debut_mo, 1)
