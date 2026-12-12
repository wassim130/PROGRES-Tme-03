
# ==========================================
# QUESTION 05
# ==========================================

import time
import requests
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


# H : j ai defini un User-Agent avec le nom du projet et mon adresse mail sorbonne
UA = "PROGRES-TME3 (etudiant Sorbonne Universite; contact: Wassim_Rayane.Biskri@etu.sorbonne-universite.fr)"


# LLM : cette fonction permet de gerer les requetes HTTP
# et de recommencer automatiquement en cas de 429 ou 5xx
def _requete(session, method, url, max_tries, base_delay, **kw):

    for essai in range(1, max_tries + 1):

        try:
            r = session.request(
                method,
                url,
                timeout=60,
                allow_redirects=True,
                **kw
            )

        except requests.RequestException as e:
            if essai == max_tries:
                raise RuntimeError(
                    f"Echec apres {max_tries} essais : {url}"
                ) from e

            attente = base_delay * 2 ** (essai - 1)

            print(
                f"Erreur reseau, essai {essai}/{max_tries}, "
                f"attente {attente}s"
            )

            time.sleep(attente)
            continue

        # LLM : on verifie si le serveur demande de recommencer
        if r.status_code == 429 or 500 <= r.status_code <= 599:

            attente = base_delay * 2 ** (essai - 1)

            # LLM : Retry-After peut contenir un nombre de secondes
            # ou une date HTTP
            retry_after = r.headers.get("Retry-After")

            if retry_after:
                try:
                    attente = float(retry_after)

                except ValueError:
                    try:
                        date = parsedate_to_datetime(retry_after)

                        if date.tzinfo is None:
                            date = date.replace(tzinfo=timezone.utc)

                        attente = max(
                            0,
                            (date - datetime.now(timezone.utc)).total_seconds()
                        )

                    except (TypeError, ValueError):
                        pass

            code = r.status_code
            r.close()

            if essai == max_tries:
                raise RuntimeError(
                    f"Abandon apres {max_tries} essais. "
                    f"Derniere erreur HTTP : {code} ({url})"
                )

            print(
                f"{method} -> {code}, "
                f"essai {essai}/{max_tries}, "
                f"attente {attente:.1f}s"
            )

            time.sleep(attente)
            continue

        # H : je verifie les autres erreurs HTTP
        try:
            r.raise_for_status()
        except requests.RequestException:
            r.close()
            raise

        return r

    raise RuntimeError(f"Echec du telechargement : {url}")


# LLM : cette fonction verifie si le fichier existe deja
# avant de lancer un nouveau telechargement
def download(url, dest, session, max_tries=5, base_delay=1):

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)

    # H : j utilise le User-Agent defini precedemment
    session.headers.update({"User-Agent": UA})

    # H : je verifie si le fichier existe deja
    if dest.exists():

        # LLM : HEAD permet de recuperer les informations du fichier
        # sans telecharger son contenu
        h = _requete(
            session,
            "HEAD",
            url,
            max_tries,
            base_delay
        )

        try:
            taille = h.headers.get("Content-Length")

            # LLM : si les tailles correspondent, le fichier est deja present
            if taille is not None and int(taille) == dest.stat().st_size:
                print("deja present :", dest.name)
                return dest

        finally:
            h.close()

    # H : je lance le telechargement si le fichier est absent ou incomplet
    r = _requete(
        session,
        "GET",
        url,
        max_tries,
        base_delay,
        stream=True
    )

    # LLM : le fichier temporaire evite de garder un fichier incomplet
    tmp = dest.with_name(dest.name + ".part")

    try:
        # LLM : iter_content permet de recevoir le fichier par blocs
        # sans charger tout son contenu en memoire
        with r, open(tmp, "wb") as f:

            for bloc in r.iter_content(chunk_size=1024 * 1024):
                if bloc:
                    f.write(bloc)

        # H : je remplace le fichier final par le fichier telecharge
        tmp.replace(dest)

    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise

    print("telecharge :", dest.name)

    return dest


# question 1 :
# H : j ai cree une session pour reutiliser les connexions HTTP
s = requests.Session()

# H : j ai utilise cette URL qui renvoie aleatoirement 200 ou 429
url_test = "https://httpbin.org/status/200,429"

# H : je supprime l ancien fichier pour refaire le test
Path("data/httpbin.txt").unlink(missing_ok=True)

# H : je lance le test avec un maximum de 6 tentatives
for i in range(10):
    print(f"\nTest {i + 1}")

    Path("data/httpbin.txt").unlink(missing_ok=True)

    try:
        download(
            "https://httpbin.org/status/200,429",
            "data/httpbin.txt",
            s,
            max_tries=6,
            base_delay=1
        )
    except RuntimeError as e:
        print(e)


# question 2 :
# H : j ai defini les codes des 8 departements d Ile-de-France
deps = ["75", "77", "78", "91", "92", "93", "94", "95"]

# H : j ai construit l URL a partir du code du departement
base = "https://files.data.gouv.fr/geo-dvf/latest/csv/2024/departements/{}.csv.gz"

# H : je lance le telechargement une premiere fois
for passage in range(1, 3):

    print(f"\n--- Passage {passage} ---")

    for d in deps:

        download(
            base.format(d),
            f"data/{d}_2024.csv.gz",
            s
        )


# question 3 : 
# LLM : cette fonction reprend la methode de filtrage
# utilisee dans la question 2 de l exercice 04
def mediane_m2(path):

    # H : j ai selectionne uniquement les colonnes necessaires
    cols = [
        "id_mutation",
        "nature_mutation",
        "type_local",
        "valeur_fonciere",
        "surface_reelle_bati"
    ]

    df = pd.read_csv(
        path,
        usecols=cols,
        compression="gzip",
        low_memory=False
    )

    # H : je garde uniquement les ventes
    ventes = df[df["nature_mutation"] == "Vente"]

    # LLM : il compte les appartements dans chaque mutation
    nb = (
        ventes[ventes["type_local"] == "Appartement"]
        .groupby("id_mutation")
        .size()
    )

    # LLM : il garde les mutations avec un seul appartement
    un_seul = nb[nb == 1].index

    # LLM : il identifie les mutations contenant aussi une maison
    # ou un local commercial pour les exclure
    autres = ventes[
        ventes["type_local"].isin(
            ["Maison", "Local industriel. commercial ou assimilé"]
        )
    ]["id_mutation"].unique()

    # LLM : il retire les mutations qui ne respectent pas les conditions
    ids = un_seul.difference(autres)

    # H : je recupere les appartements retenus
    ap = ventes[
        ventes["id_mutation"].isin(ids)
        & (ventes["type_local"] == "Appartement")
    ].copy()

    # H + LLM : nous avons elimine les surfaces invalides
    # et les valeurs foncieres manquantes
    ap = ap[
        (ap["surface_reelle_bati"] > 0)
        & ap["valeur_fonciere"].notna()
    ]

    # LLM : il calcule le prix au metre carre
    ap["prix_m2"] = (
        ap["valeur_fonciere"] / ap["surface_reelle_bati"]
    )

    # H : j ai retire les prix extremes
    ap = ap[ap["prix_m2"].between(1000, 30000)]

    # H : je retourne le nombre d appartements et la mediane
    return len(ap), ap["prix_m2"].median()


# H : je calcule les resultats pour les huit departements
resultats = {
    d: mediane_m2(f"data/{d}_2024.csv.gz")
    for d in deps
}

# H : j affiche les resultats dans un tableau
print("\n--- Prix median au m2 par departement ---")

print(
    pd.DataFrame(
        resultats,
        index=["appartements", "médiane €/m²"]
    ).T.round(0)
)



#reponse qst 
#[H] J'ai testé la fonction avec l'URL HTTPBin qui renvoie aléatoirement une réponse 200 ou 429. J'ai lancé plusieurs essais pour vérifier que le programme attendait avant de recommencer. J'ai observé que le délai augmentait à chaque tentative (1, 2, 4, 8 puis 16 secondes) et que le programme abandonnait après 6 essais si le serveur continuait à répondre 429. 
#Je n'ai pas pu tester directement le header `Retry-After`, car HTTPBin ne me l'a pas renvoyé pendant mes tests. Je n'ai pas non plus testé une véritable erreur 5xx. Ces cas sont néanmoins prévus dans mon code