
# ==========================================
# QUESTION 01
# ==========================================

# H : j ai importe la bibliotheque pandas pour manipuler les donnees
import pandas as pd
import time
import tracemalloc
import urllib.request
import os
import pyarrow as pa
import pyarrow.parquet as pq

# H : j ai mis l url du fichier csv.gz de Paris dans une variable
url = "https://files.data.gouv.fr/geo-dvf/latest/csv/2024/departements/75.csv.gz"

# H : j ai utilise read_csv() pour charger les donnees
# LLM : il m a explique le role de compression="gzip" et low_memory=False
df = pd.read_csv(url, compression="gzip", low_memory=False)

# H : j ai affiche le nombre total de lignes
print("Lignes :", len(df))

# LLM : il m a explique comment supprimer les doublons avec drop_duplicates()
# puis compter les differentes natures de mutation avec value_counts()
print(df.drop_duplicates("id_mutation")["nature_mutation"].value_counts())

# H : j ai filtre les donnees pour garder uniquement les ventes
ventes = df[df["nature_mutation"] == "Vente"]

# LLM : il m a explique l utilisation de nunique() pour compter
# les identifiants de mutation uniques
print("Ventes :", ventes["id_mutation"].nunique())


# ==========================================
# QUESTION 02
# ==========================================

# H : j ai repris le filtre des ventes de la premiere question
ventes = df[df["nature_mutation"] == "Vente"]

# LLM : il m a propose de compter les appartements par mutation
nb_appart = ventes[ventes["type_local"] == "Appartement"].groupby("id_mutation").size()

# LLM : il m a explique comment garder les mutations contenant un seul appartement
un_seul = nb_appart[nb_appart == 1].index

# LLM : il m a propose d identifier les ventes contenant aussi une maison
# ou un local commercial pour les exclure
autres = ventes[ventes["type_local"].isin(
    ["Maison", "Local industriel. commercial ou assimilé"]
)]["id_mutation"].unique()

# LLM : il m a explique comment utiliser difference() pour exclure ces mutations
ids = un_seul.difference(autres)

# LLM : il m a propose de recuperer uniquement les appartements retenus
ap = ventes[
    ventes["id_mutation"].isin(ids) &
    (ventes["type_local"] == "Appartement")
].copy()

# H + LLM : nous avons ajoute les conditions pour eliminer les donnees invalides
ap = ap[
    (ap["surface_reelle_bati"] > 0) &
    ap["valeur_fonciere"].notna()
]

# LLM : il m a explique le calcul du prix au metre carre
ap["prix_m2"] = ap["valeur_fonciere"] / ap["surface_reelle_bati"]

# LLM : il m a propose de retirer les prix extremes
ap = ap[ap["prix_m2"].between(1000, 30000)]

# H : j ai affiche le nombre d appartements et la mediane
print("Appartements retenus :", len(ap))
print("Médiane Paris :", round(ap["prix_m2"].median()), "€/m²")

# LLM : il m a explique comment retrouver le numero de arrondissement
ap["arrondissement"] = ap["code_commune"].astype(int) - 75100

# LLM : il m a propose de calculer le nombre de ventes et la mediane par arrondissement
print(ap.groupby("arrondissement")["prix_m2"].agg(["count", "median"]).round(0))

# H : j ai compare les resultats aux prix immobiliers publies pour Paris en 2024
# et verifie que le classement des arrondissements correspond a la geographie des prix


# ==========================================
# QUESTION 03
# ==========================================

# H : j ai defini le lien du fichier national 2025
url = "https://files.data.gouv.fr/geo-dvf/latest/csv/2025/full.csv.gz"

# H : j ai telecharge le fichier uniquement s il n existe pas deja
csv_file = "dvf_2025.csv.gz"

if not os.path.exists(csv_file):
    urllib.request.urlretrieve(url, csv_file)

# H : j ai initialise les mesures du temps et de la memoire
tracemalloc.start()
debut = time.perf_counter()

# H + LLM : nous avons initialise le compteur et les identifiants deja traites
compteur = pd.Series(dtype=int)
precedents = set()

# LLM : il m a explique comment lire le fichier par blocs de 200 000 lignes
# en selectionnant uniquement les colonnes necessaires
# H : j ai utilise dtype=object pour eviter le probleme de compatibilite Arrow
for c in pd.read_csv(
    csv_file,
    usecols=["id_mutation", "nature_mutation", "code_departement"],
    dtype=object,
    chunksize=200_000
):

    # LLM : il m a propose de garder uniquement les ventes
    # et de supprimer les doublons dans chaque bloc
    c = c[c["nature_mutation"] == "Vente"].drop_duplicates("id_mutation")

    # LLM : il m a explique comment exclure les mutations deja comptees
    c = c[~c["id_mutation"].isin(precedents)]

    # H : j ai utilise value_counts() pour compter les ventes par departement
    compteur = compteur.add(
        c["code_departement"].value_counts(),
        fill_value=0
    )

    # LLM : il m a explique pourquoi il faut conserver tous les identifiants
    # deja traites pour eviter de compter deux fois une mutation
    precedents.update(c["id_mutation"].dropna())

# H : j ai affiche les resultats
print(compteur.sort_index().astype(int))

# H : j ai affiche le temps et le pic memoire
print("Temps :", round(time.perf_counter() - debut, 1), "s")
print("Pic memoire :", round(tracemalloc.get_traced_memory()[1] / 1e6), "Mo")

# H : j ai arrete le suivi de la memoire
tracemalloc.stop()


# ==========================================
# QUESTION 04
# ==========================================

# H : j ai repris le fichier national telecharge precedemment
parquet_file = "dvf_2025.parquet"

# H : j ai selectionne les colonnes utilisees dans la question precedente
colonnes = ["id_mutation", "nature_mutation", "code_departement"]

# LLM : il m a propose d utiliser ParquetWriter pour convertir le fichier
# progressivement sans charger toutes les donnees en memoire

# H : j ai recupere les noms de toutes les colonnes du fichier
noms_colonnes = pd.read_csv(csv_file, nrows=0).columns.tolist()

# LLM : il m a explique comment definir un schema Parquet
# pour conserver les memes types de donnees entre les blocs
schema = pa.schema([
    pa.field(nom, pa.string())
    for nom in noms_colonnes
])

# H : j ai lance la mesure du temps de conversion
debut = time.perf_counter()

# LLM : il m a propose de lire le fichier par blocs et de les ecrire
# directement dans le fichier Parquet
with pq.ParquetWriter(
    parquet_file,
    schema,
    compression="snappy"
) as writer:

    for c in pd.read_csv(
        csv_file,
        dtype=str,
        chunksize=100_000
    ):

        # LLM : conversion de chaque bloc en table Parquet
        table = pa.Table.from_pandas(
            c,
            schema=schema,
            preserve_index=False,
            safe=False
        )

        writer.write_table(table)

# H : j ai recupere le temps de conversion
temps_conversion = time.perf_counter() - debut

# H : j ai recupere les tailles des deux fichiers
taille_csv = os.path.getsize(csv_file) / 1e6
taille_parquet = os.path.getsize(parquet_file) / 1e6

print("\n--- Comparaison des tailles ---")
print("Taille CSV :", round(taille_csv, 2), "Mo")
print("Taille Parquet :", round(taille_parquet, 2), "Mo")
print("Temps conversion :", round(temps_conversion, 2), "s")

# H + LLM : nous avons compare le temps de lecture des memes colonnes

# H : j ai mesure le temps de lecture du CSV
debut = time.perf_counter()

df_csv = pd.read_csv(
    csv_file,
    usecols=colonnes,
    dtype=str
)

temps_csv = time.perf_counter() - debut

# H : j ai mesure le temps de lecture du fichier Parquet
debut = time.perf_counter()

df_parquet = pd.read_parquet(
    parquet_file,
    columns=colonnes
)

temps_parquet = time.perf_counter() - debut

# H : j ai affiche les temps de lecture pour les comparer
print("\n--- Comparaison des temps de lecture ---")
print("Temps lecture CSV :", round(temps_csv, 2), "s")
print("Temps lecture Parquet :", round(temps_parquet, 2), "s")

# H : j ai verifie que les deux fichiers contiennent le meme nombre de lignes
print("Lignes CSV :", len(df_csv))
print("Lignes Parquet :", len(df_parquet))
