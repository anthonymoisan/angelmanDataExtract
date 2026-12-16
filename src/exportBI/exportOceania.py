import sys
import os
import pandas as pd
import time
import os
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
import pgeocode
import geopandas as gpd

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
# met le *parent* du script (souvent .../src) dans sys.path
SRC_DIR = Path(__file__).resolve().parents[1]  # .../src
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from exportBI.exportTools import get_google_sheet_data, T_ReaderAbstract, BuildDataframeFromRegistry
  
def _buildDataframeMapOceania_EN():
    # Get working directory
    wkdir = os.path.dirname(__file__)
    config = ConfigParser()
    filePath = f"{wkdir}/../../angelman_viz_keys/Config4.ini"
    if config.read(filePath):
        spreadsheet_id = config['OCEANIA']['SHEET_ID_MAP_OCEANIA']
        api_key = config['APIGoogleSheets']['KEY']
        sheet_name = 'Input'
        sheet_data = get_google_sheet_data(spreadsheet_id,sheet_name, api_key)
        df = pd.DataFrame(sheet_data['values'])# Utiliser la première ligne comme en-têtes
        df.columns = df.iloc[0]      # La première ligne devient les noms de colonnes
        df = df[1:].reset_index(drop=True)  # Supprimer la première ligne devenue inutile
        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
        df.rename(columns={"Id" : "id", "Genotype" : "genotype", "Gender" : "gender", "Postal_Code" : "postalCode", "Age" : "age", "Country" : "country"},inplace=True)     
        return df

def _enrichAustraliaCity(df, sua):

    df = df.copy().reset_index(drop=True)

    # Conservation des localités retournées par pgeocode
    df["locality"] = df["city"]
    df["sua_code"] = None

    # Sélection des données australiennes
    mask = (
        (df["country"] == "Australia")
        & df["latitude"].notna()
        & df["longitude"].notna()
    )

    if not mask.any():
        return df

    australia = df.loc[mask].copy()

    # Conversion des coordonnées GPS en points géographiques
    points = gpd.GeoDataFrame(
        australia,
        geometry=gpd.points_from_xy(
            australia["longitude"],
            australia["latitude"]
        ),
        crs="EPSG:4326"
    )

    # Jointure spatiale avec le référentiel ABS
    joined = gpd.sjoin(
        points,
        sua,
        how="left",
        predicate="within"
    )

    # Exclusion des correspondances multiples
    joined = joined[
        ~joined.index.duplicated(keep=False)
    ]

    # Identification des agglomérations valides
    valid = (
        joined["SUA_NAME21"].notna()
        & ~joined["SUA_NAME21"].str.startswith(
            "Not in a Significant Urban Area",
            na=False
        )
    )

    # Remplacement de la localité par l'agglomération
    df.loc[joined.index[valid], "city"] = (
        joined.loc[valid, "SUA_NAME21"]
    )

    # Conservation du code officiel de l'agglomération
    df.loc[joined.index[valid], "sua_code"] = (
        joined.loc[valid, "SUA_CODE21"]
    )

    return df

def _enrichNewZealandCity(df, nz):

    df = df.copy().reset_index(drop=True)

    # Conservation des données initiales pgeocode
    if "locality" not in df.columns:
        df["locality"] = df["city"]

    df["region_pgeocode"] = df["region"]
    df["nz_urban_code"] = None
    df["nz_urban_type"] = None
    df["nz_city_source"] = None

    # Sélection des colonnes utiles de Stats NZ
    nz = nz[
        [
            "UR2025_V1_",
            "UR2025_V_1",
            "IUR2025_V1",
            "TA2025_V_1",
            "REGC2025_V",
            "REGC2025_1",
            "SA32025__1",
            "geometry"
        ]
    ].rename(columns={
        "UR2025_V1_": "nz_urban_code",
        "UR2025_V_1": "nz_city",
        "IUR2025_V1": "nz_urban_type",
        "TA2025_V_1": "nz_province",
        "REGC2025_V": "nz_region_code",
        "REGC2025_1": "nz_region",
        "SA32025__1": "nz_sa3"
    }).to_crs("EPSG:4326")

    # Sélection des personnes en Nouvelle-Zélande
    mask = (
        (df["country"] == "New Zealand")
        & df["latitude"].notna()
        & df["longitude"].notna()
    )

    if not mask.any():
        return df

    new_zealand = df.loc[
        mask, ["postalCode", "latitude", "longitude"]
    ].copy()

    # Conversion des coordonnées GPS
    points = gpd.GeoDataFrame(
        new_zealand,
        geometry=gpd.points_from_xy(
            new_zealand["longitude"],
            new_zealand["latitude"]
        ),
        crs="EPSG:4326"
    )

    # Jointure spatiale
    joined = gpd.sjoin(
        points,
        nz,
        how="left",
        predicate="within"
    )

    # Exclusion des correspondances multiples
    joined = joined[
        ~joined.index.duplicated(keep=False)
    ].copy()

    joined["nz_urban_type"] = pd.to_numeric(
        joined["nz_urban_type"],
        errors="coerce"
    )

    # 1. Identification des zones urbaines
    valid_city = (
        joined["nz_city"].notna()
        & joined["nz_urban_type"].isin(
            [11, 12, 13, 14, 21]
        )
    )

    df.loc[joined.index[valid_city], "city"] = (
        joined.loc[valid_city, "nz_city"]
    )

    df.loc[joined.index[valid_city], "nz_city_source"] = (
        "Urban Area"
    )

    # 2. Cas particuliers des zones rurales ou maritimes
    # Correspondances vérifiées sur notre échantillon
    fallback_mapping = {
        "Greymouth": "Greymouth",
        "Inlets Dunedin City": "Dunedin"
    }

    fallback_city = joined["nz_sa3"].map(fallback_mapping)

    valid_fallback = (
        ~valid_city
        & fallback_city.notna()
    )

    df.loc[joined.index[valid_fallback], "city"] = (
        fallback_city.loc[valid_fallback]
    )

    df.loc[joined.index[valid_fallback], "nz_city_source"] = (
        "SA3 fallback"
    )

    # 3. Conservation des codes Stats NZ
    df.loc[joined.index, "nz_urban_code"] = (
        joined["nz_urban_code"]
    )

    df.loc[joined.index, "nz_urban_type"] = (
        joined["nz_urban_type"]
    )

    # 4. Identification des régions
    valid_region = joined["nz_region"].notna()

    df.loc[joined.index[valid_region], "region"] = (
        joined.loc[valid_region, "nz_region"]
        .str.replace(r" Region$", "", regex=True)
    )

    df.loc[joined.index[valid_region], "state_code"] = (
        joined.loc[valid_region, "nz_region_code"]
    )

    # 5. Identification des districts administratifs
    valid_province = joined["nz_province"].notna()

    df.loc[joined.index[valid_province], "province"] = (
        joined.loc[valid_province, "nz_province"]
    )

    return df

def _transformersMapOceania_EN(df):
    sua = gpd.read_file(
    BASE_DIR / "data" / "SUA_2021_AUST_GDA2020.shp"
    )

    # Conservation des colonnes utiles
    sua = sua[
        ["SUA_CODE21", "SUA_NAME21", "geometry"]
    ]

    # Harmonisation du système de coordonnées GPS
    sua = sua.to_crs("EPSG:4326")

    # Chargement du référentiel Stats NZ
    nz = gpd.read_file(
        BASE_DIR / "data" /
        "statistical-area-1-higher-geographies-2025.shp"
    )

    # Harmonisation du système de coordonnées GPS
    nz = nz.to_crs("EPSG:4326")

    #print(sua.columns)
    #print(sua["SUA_NAME21"].unique())

    df['age'] = pd.to_numeric(df['age'], errors='coerce')
    df['age'] = df['age'].fillna(0)

    df["groupAge"] = pd.cut(
        df["age"],
        bins=[-0.1, 4, 8, 12, 18, 100],
        labels=["<4 years", "4-8 years", "8-12 years", "12-17 years", ">18 years"],
        right = False
    )  

    # Normalisation des codes postaux
    df["postalCode"] = (
        df["postalCode"]
        .astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
        .str.replace(r"[\s-]", "", regex=True)
        .replace("", pd.NA)
        .str.zfill(4)
    )

    # Correspondance pays / code ISO
    country_mapping = {
        "Australia": "au",
        "New Zealand": "nz"
    }

    # Initialisation des colonnes géographiques
    df["city"] = None
    df["region"] = None
    df["province"] = None
    df["latitude"] = float("nan")
    df["longitude"] = float("nan")
    df["state_code"] = None

    # Traitement par pays
    for country, country_code in country_mapping.items():

        mask = df["country"] == country

        if not mask.any():
            continue

        nomi = pgeocode.Nominatim(country_code)

        geo = nomi.query_postal_code(
            df.loc[mask, "postalCode"].fillna("").tolist()
        )

        df.loc[mask, "city"] = geo["place_name"].to_numpy()
        df.loc[mask, "region"] = geo["state_name"].to_numpy()
        df.loc[mask, "province"] = geo["county_name"].to_numpy()
        df.loc[mask, "latitude"] = geo["latitude"].to_numpy()
        df.loc[mask, "longitude"] = geo["longitude"].to_numpy()
        df.loc[mask, "state_code"] = geo["state_code"].to_numpy()

    # NOUVEAU : rattachement aux agglomérations australiennes
    df = _enrichAustraliaCity(df, sua)

    # Rattachement géographique Stats NZ
    df = _enrichNewZealandCity(df, nz)


    # Vérification des résultats
    df["status"] = df["region"].notna().map(
        {True: "OK", False: "Not found"}
    )

    # Affichage des codes postaux non reconnus
    print(
        df.loc[
            df["status"] == "Not found",
            ["country", "postalCode"]
        ].drop_duplicates()
    )

    # Conservation des lignes reconnues
    df = df[df["status"] == "OK"].reset_index(drop=True)

    df.rename(columns={
        "id": "indexation",
        "status": "status1"
    }, inplace=True)     

    df.drop(
    columns=["locality", "sua_code", "region_pgeocode", "nz_urban_code", "nz_urban_type", "nz_city_source"],
    inplace=True
    )   
   
    return df

class T_MapOceania_EN(T_ReaderAbstract):

    def readData(self):
        self.df = _buildDataframeMapOceania_EN()
        self.df = _transformersMapOceania_EN(self.df)
        return self.df


if __name__ == "__main__": 
    ''''''
    reader = T_MapOceania_EN()
    df = reader.readData()

    print(df.head())
    print(df.shape)
    #df.to_excel("Angelman_Australia_New_Zealand2.xlsx")
    print("SRC_DIR :", SRC_DIR)

    