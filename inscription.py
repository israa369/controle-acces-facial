"""Inscription guidée : la personne regarde la caméra, puis tourne la tête en cercle.

Le programme garde une empreinte de face et une par direction. La personne
est ainsi reconnue même si elle ne regarde pas exactement la caméra.
"""

import math

import cv2
import numpy as np

import reconnaissance as reco

DIRECTIONS = 8  # nombre de parties du cercle à remplir
PRISES_FACE = 5  # images de face avant de commencer le cercle
ROTATION_COTE = 0.18  # mouvement minimal vers la gauche ou la droite
ROTATION_HAUTEUR = 0.08  # mouvement minimal vers le haut ou le bas
SCORE_MIN = 0.4  # ressemblance minimale avec les images de face

GRIS = (120, 120, 120)
BLANC = (255, 255, 255)


def mesurer_orientation(visage):
    """Position du nez par rapport aux yeux et à la bouche : (horizontale, verticale)."""
    oeil_a, oeil_b, nez, bouche_a, bouche_b = visage[4:14].reshape(5, 2)
    yeux = (oeil_a + oeil_b) / 2
    bouche = (bouche_a + bouche_b) / 2
    axe_yeux, axe_bouche = oeil_b - oeil_a, bouche - yeux
    horizontale = np.dot(nez - yeux, axe_yeux) / max(np.dot(axe_yeux, axe_yeux), 1e-6)
    verticale = np.dot(nez - yeux, axe_bouche) / max(np.dot(axe_bouche, axe_bouche), 1e-6)
    return np.array([horizontale, verticale])


class Inscription:
    """Suit la progression : d'abord de face, puis chaque direction du cercle."""

    def __init__(self, reconnaisseur):
        self.reconnaisseur = reconnaisseur
        self.faces = []
        self.orientations = []
        self.empreinte_face = None
        self.directions = {}

    @property
    def terminee(self):
        return len(self.directions) == DIRECTIONS

    def ajouter(self, visage, empreinte):
        orientation = mesurer_orientation(visage)
        if self.empreinte_face is None:
            self._ajouter_face(orientation, empreinte)
            return
        # Mouvement par rapport à la position de départ
        ecart = (orientation - self.orientation_face) / (ROTATION_COTE, ROTATION_HAUTEUR)
        if np.linalg.norm(ecart) < 1:
            return
        angle = math.atan2(ecart[1], ecart[0])
        direction = round(angle / (2 * math.pi / DIRECTIONS)) % DIRECTIONS
        score = reco.comparer(self.reconnaisseur, self.empreinte_face, empreinte)
        if direction not in self.directions and score >= SCORE_MIN:
            self.directions[direction] = empreinte

    def _ajouter_face(self, orientation, empreinte):
        if abs(orientation[0]) > ROTATION_COTE:
            return  # la personne ne regarde pas encore la caméra
        self.faces.append(empreinte / np.linalg.norm(empreinte))
        self.orientations.append(orientation)
        if len(self.faces) == PRISES_FACE:
            self.empreinte_face = np.mean(self.faces, axis=0).astype(np.float32)
            self.orientation_face = np.mean(self.orientations, axis=0)

    def empreintes(self):
        """Une ligne par empreinte : de face, puis chaque direction."""
        return np.vstack([self.empreinte_face, *self.directions.values()])


def bien_place(visage, image):
    """Vérifie que le visage est dans le cercle et assez proche."""
    hauteur, largeur = image.shape[:2]
    x, y, l, h = visage[:4]
    distance = math.hypot(x + l / 2 - largeur / 2, y + h / 2 - hauteur / 2)
    return distance < hauteur * 0.2 and h > hauteur * 0.25


def dessiner(image, inscription, message):
    """Affiche l'image en miroir, dans un cercle qui se remplit en vert."""
    image = cv2.flip(image, 1)
    hauteur, largeur = image.shape[:2]
    centre, rayon = (largeur // 2, hauteur // 2), int(hauteur * 0.38)

    masque = np.zeros((hauteur, largeur), np.uint8)
    cv2.circle(masque, centre, rayon, 255, -1)
    image[masque == 0] = 25

    pas = 360 / DIRECTIONS
    for direction in range(DIRECTIONS):
        # En miroir, la gauche et la droite sont inversées
        milieu = 180 - direction * pas
        couleur = reco.VERT if direction in inscription.directions else GRIS
        cv2.ellipse(image, centre, (rayon + 12, rayon + 12), 0,
                    milieu - pas / 2 + 3, milieu + pas / 2 - 3, couleur, 8, cv2.LINE_AA)

    (taille, _), _ = cv2.getTextSize(message, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
    cv2.putText(image, message, ((largeur - taille) // 2, hauteur - 12),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, BLANC, 2, cv2.LINE_AA)
    return image


def inscrire(detecteur, reconnaisseur):
    """Lance l'inscription avec la caméra et renvoie les empreintes."""
    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        raise ValueError("Impossible d'ouvrir la caméra.")
    inscription = Inscription(reconnaisseur)
    titre = "Inscription - Q pour annuler"
    try:
        while not inscription.terminee:
            lecture_ok, image = camera.read()
            if not lecture_ok:
                raise ValueError("La caméra ne renvoie plus d'image.")

            visages = reco.detecter_visages(detecteur, image)
            if len(visages) > 1:
                message = "Une seule personne SVP"
            elif not visages or not bien_place(visages[0], image):
                message = "Place ton visage dans le cercle"
            else:
                empreinte = reco.calculer_empreinte(reconnaisseur, image, visages[0])
                inscription.ajouter(visages[0], empreinte)
                message = ("Regarde la camera" if inscription.empreinte_face is None
                           else "Tourne doucement la tete en cercle")

            cv2.imshow(titre, dessiner(image, inscription, message))
            if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
                raise ValueError("Inscription annulée.")

        cv2.imshow(titre, dessiner(image, inscription, "Inscription terminee"))
        cv2.waitKey(1500)
    finally:
        camera.release()
        cv2.destroyAllWindows()
    return inscription.empreintes()
