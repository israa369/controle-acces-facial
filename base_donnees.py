"""Enregistre les personnes autorisées et l'historique des accès (SQLite)."""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import numpy as np

import securite

FICHIER = Path(__file__).parent / "acces.db"
DEBUT_CHIFFRE = b"gAAAA"  # début de toute donnée chiffrée avec Fernet


def connecter():
    """Ouvre la base et crée les tables si elles n'existent pas encore."""
    connexion = sqlite3.connect(FICHIER)
    connexion.executescript("""
        CREATE TABLE IF NOT EXISTS personnes (
            nom TEXT PRIMARY KEY COLLATE NOCASE,
            empreinte BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS historique (
            id INTEGER PRIMARY KEY,
            date TEXT NOT NULL,
            nom TEXT NOT NULL,
            autorise INTEGER NOT NULL,
            score REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            hachage BLOB NOT NULL
        );
    """)
    _chiffrer_anciennes_empreintes(connexion)
    return closing(connexion)


def _chiffrer_anciennes_empreintes(connexion):
    """Chiffre les empreintes enregistrées par les premières versions du programme."""
    lignes = connexion.execute("SELECT nom, empreinte FROM personnes").fetchall()
    en_clair = [(nom, donnees) for nom, donnees in lignes
                if not donnees.startswith(DEBUT_CHIFFRE)]
    if len(en_clair) == len(lignes):
        securite.creer_cle()  # rien n'est encore chiffré : on peut créer la clé
    if en_clair:
        with connexion:
            connexion.executemany("UPDATE personnes SET empreinte = ? WHERE nom = ?",
                                  [(securite.chiffrer(d), nom) for nom, d in en_clair])
        connexion.execute("VACUUM")  # efface les restes non chiffrés du fichier


def _preparer(empreinte):
    return securite.chiffrer(empreinte.astype(np.float32).tobytes())


def ajouter_personne(connexion, nom, empreinte):
    """Enregistre une personne. On garde son empreinte, pas sa photo."""
    try:
        with connexion:
            connexion.execute("INSERT INTO personnes VALUES (?, ?)",
                              (nom, _preparer(empreinte)))
    except sqlite3.IntegrityError:
        raise ValueError(f"{nom} est déjà enregistré(e).") from None


def remplacer_personne(connexion, nom, empreinte):
    """Enregistre une personne, ou met à jour son empreinte si elle existe déjà."""
    with connexion:
        connexion.execute("INSERT OR REPLACE INTO personnes VALUES (?, ?)",
                          (nom, _preparer(empreinte)))


def supprimer_personne(connexion, nom):
    with connexion:
        resultat = connexion.execute("DELETE FROM personnes WHERE nom = ?", (nom,))
    if resultat.rowcount == 0:
        raise ValueError(f"Personne inconnue : {nom}")


def lire_personnes(connexion):
    """Renvoie un dictionnaire {nom: empreintes}, avec une empreinte par ligne."""
    lignes = connexion.execute("SELECT nom, empreinte FROM personnes ORDER BY nom")
    return {nom: np.frombuffer(securite.dechiffrer(donnees), dtype=np.float32).reshape(-1, 128).copy()
            for nom, donnees in lignes}


def lire_noms(connexion):
    return [nom for nom, in connexion.execute("SELECT nom FROM personnes ORDER BY nom")]


def ajouter_acces(connexion, nom, autorise, score):
    date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connexion:
        connexion.execute(
            "INSERT INTO historique (date, nom, autorise, score) VALUES (?, ?, ?, ?)",
            (date, nom, int(autorise), float(score)))


def lire_historique(connexion, limite=20):
    """Renvoie les derniers accès, du plus récent au plus ancien."""
    return connexion.execute(
        "SELECT date, nom, autorise, score FROM historique ORDER BY id DESC LIMIT ?",
        (limite,)).fetchall()


def compter_aujourd_hui(connexion):
    """Renvoie le nombre d'accès (autorisés, refusés) de la journée."""
    autorises, total = connexion.execute(
        "SELECT COALESCE(SUM(autorise), 0), COUNT(*) FROM historique WHERE date LIKE ?",
        (datetime.now().strftime("%Y-%m-%d") + "%",)).fetchone()
    return autorises, total - autorises


def lire_admin(connexion):
    """Renvoie le mot de passe haché, ou None s'il n'est pas encore choisi."""
    ligne = connexion.execute("SELECT hachage FROM admin").fetchone()
    return ligne[0] if ligne else None


def creer_admin(connexion, hachage):
    """Enregistre le mot de passe. Renvoie False s'il en existe déjà un."""
    with connexion:
        resultat = connexion.execute("INSERT OR IGNORE INTO admin VALUES (1, ?)", (hachage,))
    return resultat.rowcount == 1
