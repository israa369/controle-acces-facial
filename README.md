# Contrôle d'accès par reconnaissance faciale

Prototype de contrôle d'accès : une caméra reconnaît les personnes enregistrées, autorise ou refuse l'accès et garde un historique. Une page web permet à l'administrateur de gérer les personnes.

Projet personnel réalisé par Israa Hguig, étudiante en Master 1 Objets Connectés à l'Université de Poitiers.

## Fonctionnalités

- **Inscription guidée** : la personne tourne la tête en cercle, et le programme garde 9 empreintes de son visage (de face et dans 8 directions).
- **Reconnaissance en temps réel** avec la caméra.
- **Historique** : date, personne, résultat et score de ressemblance.
- **Page administrateur** protégée par mot de passe : inscrire, retirer, consulter les accès.
- **Empreintes chiffrées** : aucune photo n'est enregistrée.

## Fonctionnement

1. **YuNet** détecte le visage et la position des yeux, du nez et de la bouche.
2. **SFace** transforme le visage en une empreinte de 128 nombres.
3. L'empreinte est comparée à celles des personnes enregistrées (similarité cosinus).
4. L'accès est autorisé si le score atteint le seuil de 0,6.

YuNet et SFace sont des modèles déjà entraînés, fournis par [OpenCV Zoo](https://github.com/opencv/opencv_zoo).

Lors de mes essais avec une seule photo de référence, les scores de la bonne personne (environ 0,4) étaient trop proches du seuil conseillé (0,363). Passer à plusieurs prises avec la caméra les a fait monter à environ 0,8, ce qui a permis de choisir un seuil plus strict.

## Technologies

Python, OpenCV, FastAPI, SQLite, HTML/CSS

## Installation

Testé sous Windows 11 avec Python 3.12. Dans PowerShell :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Télécharger ensuite les deux modèles :

```powershell
curl.exe -L --create-dirs -o modeles/yunet.onnx https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
curl.exe -L --create-dirs -o modeles/sface.onnx https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx
```

## Utilisation

```powershell
# Page administrateur : http://127.0.0.1:8000
.\.venv\Scripts\python.exe admin.py

# Contrôle d'accès avec la caméra
.\.venv\Scripts\python.exe reconnaissance.py

# Sans la page web
.\.venv\Scripts\python.exe gestion.py inscrire Alice
.\.venv\Scripts\python.exe gestion.py lister
.\.venv\Scripts\python.exe gestion.py historique
```

## Organisation du code

| Fichier | Rôle |
|---|---|
| `reconnaissance.py` | Détection, comparaison des visages et caméra d'accès |
| `inscription.py` | Inscription guidée en cercle |
| `base_donnees.py` | Personnes, historique et mot de passe (SQLite) |
| `securite.py` | Chiffrement des empreintes et hachage du mot de passe |
| `admin.py` | Serveur de la page administrateur |
| `gestion.py` | Gestion en ligne de commande |

## Sécurité

- Empreintes chiffrées avec Fernet, clé gardée hors du projet.
- Mot de passe haché avec scrypt, connexion bloquée une minute après 5 erreurs.
- Protection CSRF des formulaires, page accessible uniquement depuis l'ordinateur.

## Limites

- Une photo de bonne qualité peut tromper la caméra : il faudrait une caméra 3D ou infrarouge.
- Le seuil a été réglé avec peu de personnes.
- Il s'agit d'un prototype. Les données biométriques sont des données sensibles au sens du RGPD : un usage réel demanderait un cadre légal adapté.

## Améliorations possibles

- Commander une serrure ou des LED avec une carte STM32 ou Arduino.
- Gérer des zones avec des droits différents.
