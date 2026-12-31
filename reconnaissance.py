"""Contrôle d'accès : reconnaît à la caméra les personnes enregistrées.

Enregistrer d'abord une personne avec gestion.py, puis lancer :
python reconnaissance.py
Touche Q ou Échap pour quitter.
"""

import sys
import time
from pathlib import Path

import cv2
import numpy as np

import base_donnees as base

DOSSIER = Path(__file__).parent
MODELE_DETECTION = DOSSIER / "modeles" / "yunet.onnx"
MODELE_RECONNAISSANCE = DOSSIER / "modeles" / "sface.onnx"

# Ressemblance minimale pour autoriser l'accès. SFace conseille 0.363 ; valeur relevée
# après des essais avec la caméra (environ 0.8 pour la bonne personne).
# Plus le seuil est haut, plus le système est strict.
SEUIL = 0.6

INCONNU = "Inconnu"
IMAGES_CONFIRMATION = 5  # images identiques de suite avant de noter un passage
DELAI_ACTUALISATION = 2  # secondes avant de relire la liste des personnes
DELAI_ENTRE_PASSAGES = 10  # secondes avant de noter à nouveau la même personne

VERT = (0, 200, 0)  # OpenCV utilise l'ordre bleu, vert, rouge
ROUGE = (0, 0, 255)


def charger_image(chemin):
    """Lit une image, même si son chemin contient des accents."""
    chemin = Path(chemin)
    if not chemin.is_file():
        raise ValueError(f"Photo introuvable : {chemin}")
    donnees = np.fromfile(chemin, dtype=np.uint8)
    image = cv2.imdecode(donnees, cv2.IMREAD_COLOR) if donnees.size else None
    if image is None:
        raise ValueError(f"Ce fichier n'est pas une image lisible : {chemin}")
    return image


def reduire(image, taille_max=1000):
    """Réduit les grandes photos pour faciliter la détection."""
    hauteur, largeur = image.shape[:2]
    echelle = taille_max / max(hauteur, largeur)
    if echelle >= 1:
        return image
    return cv2.resize(image, None, fx=echelle, fy=echelle, interpolation=cv2.INTER_AREA)


def detecter_visages(detecteur, image):
    """Renvoie la liste des visages trouvés dans l'image."""
    hauteur, largeur = image.shape[:2]
    detecteur.setInputSize((largeur, hauteur))
    _, visages = detecteur.detect(image)
    return [] if visages is None else list(visages)


def calculer_empreinte(reconnaisseur, image, visage):
    """Redresse le visage puis le transforme en 128 nombres."""
    visage_aligne = reconnaisseur.alignCrop(image, visage)
    return reconnaisseur.feature(visage_aligne).copy()


def comparer(reconnaisseur, empreinte_a, empreinte_b):
    """Score de ressemblance : plus il est proche de 1, plus les visages se ressemblent."""
    return reconnaisseur.match(empreinte_a, empreinte_b, cv2.FaceRecognizerSF_FR_COSINE)


def charger_modeles():
    for modele in (MODELE_DETECTION, MODELE_RECONNAISSANCE):
        if not modele.is_file():
            raise ValueError(f"Modèle introuvable : {modele} (voir le README)")
    detecteur = cv2.FaceDetectorYN.create(str(MODELE_DETECTION), "", (320, 320), 0.8)
    reconnaisseur = cv2.FaceRecognizerSF.create(str(MODELE_RECONNAISSANCE), "")
    return detecteur, reconnaisseur


def empreinte_photo(detecteur, reconnaisseur, chemin):
    """Calcule l'empreinte d'une photo qui contient un seul visage."""
    photo = reduire(charger_image(chemin))
    visages = detecter_visages(detecteur, photo)
    if len(visages) != 1:
        raise ValueError(f"La photo doit contenir un seul visage ({len(visages)} trouvé(s)).")
    return calculer_empreinte(reconnaisseur, photo, visages[0])


def identifier(reconnaisseur, empreinte, personnes):
    """Cherche la personne la plus ressemblante. Renvoie (nom, autorise, score)."""
    # Chaque personne a plusieurs empreintes : on garde la plus ressemblante
    scores = {nom: max(comparer(reconnaisseur, empreinte, reference[None])
                       for reference in references)
              for nom, references in personnes.items()}
    if not scores:
        return INCONNU, False, 0.0
    nom = max(scores, key=scores.get)
    if scores[nom] >= SEUIL:
        return nom, True, scores[nom]
    return INCONNU, False, scores[nom]


class Passages:
    """Évite de noter le même passage à chaque image de la caméra."""

    def __init__(self):
        self.nom = None
        self.compteur = 0
        self.derniers = {}

    def a_noter(self, nom, maintenant):
        """Indique si ce passage doit être ajouté à l'historique (nom=None : personne)."""
        self.compteur = self.compteur + 1 if nom == self.nom else 1
        self.nom = nom
        if nom is None or self.compteur < IMAGES_CONFIRMATION:
            return False
        dernier = self.derniers.get(nom)
        if dernier is not None and maintenant - dernier < DELAI_ENTRE_PASSAGES:
            return False
        self.derniers[nom] = maintenant
        return True


def afficher_resultat(image, visage, nom, autorise, score):
    couleur = VERT if autorise else ROUGE
    texte = f"{nom} : {'ACCES AUTORISE' if autorise else 'ACCES REFUSE'} ({score:.2f})"
    x, y, largeur, hauteur = visage[:4].astype(int)
    cv2.rectangle(image, (x, y), (x + largeur, y + hauteur), couleur, 2)
    cv2.putText(image, texte, (max(x, 5), max(y - 10, 25)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, couleur, 2)


def main():
    with base.connecter() as connexion:
        personnes = base.lire_personnes(connexion)
        if not personnes:
            raise ValueError("Aucune personne enregistrée. "
                             "Exemple : python gestion.py inscrire Israa")
        detecteur, reconnaisseur = charger_modeles()
        passages = Passages()
        derniere_lecture = time.monotonic()

        camera = cv2.VideoCapture(0)
        if not camera.isOpened():
            raise ValueError("Impossible d'ouvrir la caméra.")
        try:
            while True:
                lecture_ok, image = camera.read()
                if not lecture_ok:
                    raise ValueError("La caméra ne renvoie plus d'image.")

                # Une personne retirée par l'administrateur est refusée tout de suite
                if time.monotonic() - derniere_lecture >= DELAI_ACTUALISATION:
                    personnes = base.lire_personnes(connexion)
                    derniere_lecture = time.monotonic()

                nom = None
                visages = detecter_visages(detecteur, image)
                if visages:
                    # Une personne à la fois : on garde le visage le plus proche
                    visage = max(visages, key=lambda v: v[2] * v[3])
                    empreinte = calculer_empreinte(reconnaisseur, image, visage)
                    nom, autorise, score = identifier(reconnaisseur, empreinte, personnes)
                    afficher_resultat(image, visage, nom, autorise, score)
                if passages.a_noter(nom, time.monotonic()):
                    base.ajouter_acces(connexion, nom, autorise, score)

                cv2.imshow("Controle d'acces - Q pour quitter", image)
                if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
                    break
        finally:
            camera.release()
            cv2.destroyAllWindows()


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        sys.exit(str(erreur))
