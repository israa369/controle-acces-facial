"""Page administrateur du contrôle d'accès.

Lancer : python admin.py, puis ouvrir http://127.0.0.1:8000
"""

import secrets
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import uvicorn
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

import base_donnees as base
import securite

DOSSIER = Path(__file__).parent
DUREE_SESSION = 30 * 60  # secondes
LONGUEUR_MIN = 10  # caractères du mot de passe
ESSAIS_MAX = 5
DUREE_BLOCAGE = 60  # secondes après trop d'essais

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.mount("/static", StaticFiles(directory=DOSSIER / "static"), name="static")
pages = Jinja2Templates(directory=DOSSIER / "pages")

sessions = {}  # jeton de session -> {"csrf": ..., "fin": ...}
essais = {"nombre": 0, "bloque_jusqu_a": 0.0}
inscription_en_cours = None


@app.middleware("http")
async def proteger_reponses(request, suivant):
    reponse = await suivant(request)
    reponse.headers["Content-Security-Policy"] = (
        "default-src 'self'; form-action 'self'; frame-ancestors 'none'")
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


def aller_a(chemin, **parametres):
    if parametres:
        chemin += "?" + urlencode(parametres)
    return RedirectResponse(chemin, status_code=303)


def session_active(request: Request):
    """Bloque la page si l'administrateur n'est pas connecté."""
    session = sessions.get(request.cookies.get("session"))
    if session is None or session["fin"] < time.monotonic():
        raise HTTPException(303, headers={"Location": "/connexion"})
    session["fin"] = time.monotonic() + DUREE_SESSION
    return session


def formulaire_valide(session=Depends(session_active), csrf: str = Form("")):
    """Vérifie que le formulaire vient bien de notre page (protection CSRF)."""
    if not secrets.compare_digest(csrf.encode(), session["csrf"].encode()):
        raise HTTPException(403, "Formulaire refusé.")
    return session


def ouvrir_session():
    for jeton in [j for j, s in sessions.items() if s["fin"] < time.monotonic()]:
        del sessions[jeton]
    jeton = secrets.token_urlsafe(32)
    sessions[jeton] = {"csrf": secrets.token_urlsafe(32),
                       "fin": time.monotonic() + DUREE_SESSION}
    reponse = aller_a("/")
    reponse.set_cookie("session", jeton, httponly=True, samesite="strict")
    return reponse


@app.get("/connexion")
def page_connexion(request: Request, erreur: str = ""):
    with base.connecter() as connexion:
        premiere_fois = base.lire_admin(connexion) is None
    return pages.TemplateResponse(request, "connexion.html", {
        "premiere_fois": premiere_fois, "erreur": erreur, "longueur_min": LONGUEUR_MIN})


@app.post("/premier-mot-de-passe")
def premier_mot_de_passe(mot_de_passe: str = Form(""), confirmation: str = Form("")):
    if len(mot_de_passe) < LONGUEUR_MIN:
        return aller_a("/connexion", erreur=f"Il faut au moins {LONGUEUR_MIN} caractères.")
    if mot_de_passe != confirmation:
        return aller_a("/connexion", erreur="Les deux mots de passe sont différents.")
    with base.connecter() as connexion:
        if not base.creer_admin(connexion, securite.hacher_mot_de_passe(mot_de_passe)):
            return aller_a("/connexion", erreur="Le mot de passe existe déjà.")
    return ouvrir_session()


@app.post("/connexion")
def se_connecter(mot_de_passe: str = Form("")):
    if time.monotonic() < essais["bloque_jusqu_a"]:
        return aller_a("/connexion", erreur="Trop d'essais. Attends une minute.")
    with base.connecter() as connexion:
        hachage = base.lire_admin(connexion)
    if hachage is None:
        return aller_a("/connexion")
    if not securite.verifier_mot_de_passe(mot_de_passe, hachage):
        essais["nombre"] += 1
        if essais["nombre"] >= ESSAIS_MAX:
            essais.update(nombre=0, bloque_jusqu_a=time.monotonic() + DUREE_BLOCAGE)
        return aller_a("/connexion", erreur="Mot de passe incorrect.")
    essais["nombre"] = 0
    return ouvrir_session()


@app.post("/deconnexion", dependencies=[Depends(formulaire_valide)])
def se_deconnecter(request: Request):
    sessions.pop(request.cookies.get("session"), None)
    reponse = aller_a("/connexion")
    reponse.delete_cookie("session")
    return reponse


@app.get("/")
def tableau_de_bord(request: Request, session=Depends(session_active),
                    message: str = "", erreur: str = ""):
    with base.connecter() as connexion:
        noms = base.lire_noms(connexion)
        historique = base.lire_historique(connexion, 50)
        autorises, refuses = base.compter_aujourd_hui(connexion)
    return pages.TemplateResponse(request, "tableau.html", {
        "noms": noms, "historique": historique, "autorises": autorises, "refuses": refuses,
        "csrf": session["csrf"], "message": message, "erreur": erreur})


@app.post("/personnes", dependencies=[Depends(formulaire_valide)])
def inscrire_personne(nom: str = Form("")):
    """Ouvre la fenêtre d'inscription sur cet ordinateur."""
    global inscription_en_cours
    nom = " ".join(nom.split())
    if not 1 <= len(nom) <= 50 or not nom.isprintable():
        return aller_a("/", erreur="Le nom doit contenir entre 1 et 50 caractères.")
    with base.connecter() as connexion:
        if nom.casefold() in (n.casefold() for n in base.lire_noms(connexion)):
            return aller_a("/", erreur=f"{nom} est déjà enregistré(e).")
    if inscription_en_cours and inscription_en_cours.poll() is None:
        return aller_a("/", erreur="Une inscription est déjà en cours.")
    inscription_en_cours = subprocess.Popen(
        [sys.executable, str(DOSSIER / "gestion.py"), "inscrire", "--", nom])
    return aller_a("/", message="Fenêtre d'inscription ouverte. "
                                "Actualise la page une fois le cercle terminé.")


@app.post("/personnes/supprimer", dependencies=[Depends(formulaire_valide)])
def supprimer_personne(nom: str = Form("")):
    with base.connecter() as connexion:
        try:
            base.supprimer_personne(connexion, nom)
        except ValueError as erreur:
            return aller_a("/", erreur=str(erreur))
    return aller_a("/", message=f"{nom} n'est plus autorisé(e).")


if __name__ == "__main__":
    # 127.0.0.1 : la page n'est accessible que depuis cet ordinateur
    uvicorn.run(app, host="127.0.0.1", port=8000)
