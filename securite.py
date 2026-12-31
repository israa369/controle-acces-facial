"""Chiffrement des empreintes et protection du mot de passe administrateur."""

import hashlib
import hmac
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

# La clé est gardée hors du projet : copier la base ne suffit pas pour lire les empreintes
FICHIER_CLE = Path.home() / ".acces_faciale" / "cle.key"


def creer_cle():
    """Crée la clé de chiffrement au premier lancement."""
    if not FICHIER_CLE.exists():
        FICHIER_CLE.parent.mkdir(parents=True, exist_ok=True)
        with open(FICHIER_CLE, "xb") as fichier:  # "x" : n'écrase jamais une clé
            fichier.write(Fernet.generate_key())


def lire_cle():
    if not FICHIER_CLE.exists():
        raise ValueError(f"Clé de chiffrement introuvable : {FICHIER_CLE}")
    return Fernet(FICHIER_CLE.read_bytes())


def chiffrer(donnees):
    return lire_cle().encrypt(donnees)


def dechiffrer(donnees):
    try:
        return lire_cle().decrypt(donnees)
    except InvalidToken:
        raise ValueError("Empreinte illisible : la clé de chiffrement a changé.") from None


def hacher_mot_de_passe(mot_de_passe, sel=None):
    """Transforme le mot de passe : on ne garde jamais le mot de passe lui-même."""
    sel = sel or os.urandom(16)
    return sel + hashlib.scrypt(mot_de_passe.encode(), salt=sel, n=2**14, r=8, p=1)


def verifier_mot_de_passe(mot_de_passe, hachage):
    return hmac.compare_digest(hacher_mot_de_passe(mot_de_passe, hachage[:16]), hachage)
