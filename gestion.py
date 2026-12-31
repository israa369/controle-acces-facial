"""Gère les personnes autorisées et affiche l'historique.

python gestion.py inscrire Israa                 (avec la caméra, conseillé)
python gestion.py ajouter Israa photos/moi.png   (avec une photo)
python gestion.py lister
python gestion.py supprimer Israa
python gestion.py historique
"""

import argparse
import sys

import base_donnees as base
import inscription
import reconnaissance as reco


def main():
    analyseur = argparse.ArgumentParser(description="Gestion du contrôle d'accès")
    actions = analyseur.add_subparsers(dest="action", required=True)
    inscrire = actions.add_parser("inscrire", help="enregistrer une personne avec la caméra")
    inscrire.add_argument("nom")
    ajouter = actions.add_parser("ajouter", help="enregistrer une personne")
    ajouter.add_argument("nom")
    ajouter.add_argument("photo")
    supprimer = actions.add_parser("supprimer", help="retirer une personne")
    supprimer.add_argument("nom")
    actions.add_parser("lister", help="afficher les personnes autorisées")
    actions.add_parser("historique", help="afficher les derniers accès")
    options = analyseur.parse_args()

    with base.connecter() as connexion:
        if options.action in ("inscrire", "ajouter"):
            nom = options.nom.strip()
            if not nom:
                raise ValueError("Le nom est vide.")
            detecteur, reconnaisseur = reco.charger_modeles()
            if options.action == "inscrire":
                empreinte = inscription.inscrire(detecteur, reconnaisseur)
                base.remplacer_personne(connexion, nom, empreinte)
            else:
                empreinte = reco.empreinte_photo(detecteur, reconnaisseur, options.photo)
                base.ajouter_personne(connexion, nom, empreinte)
            print(f"{nom} est maintenant autorisé(e).")
        elif options.action == "supprimer":
            base.supprimer_personne(connexion, options.nom.strip())
            print(f"{options.nom} n'est plus autorisé(e).")
        elif options.action == "lister":
            print("\n".join(base.lire_personnes(connexion)) or "Aucune personne enregistrée.")
        else:
            lignes = base.lire_historique(connexion)
            for date, nom, autorise, score in lignes:
                print(f"{date}  {'AUTORISE' if autorise else 'REFUSE':<8}  {score:5.2f}  {nom}")
            if not lignes:
                print("Aucun accès enregistré.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        sys.exit(str(erreur))
