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
from functools import lru_cache

BASE_DIR = Path(__file__).resolve().parents[2]

# met le *parent* du script (souvent .../src) dans sys.path
SRC_DIR = Path(__file__).resolve().parents[1]  # .../src
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from exportBI.exportTools import get_google_sheet_data, T_ReaderAbstract, BuildDataframeFromRegistry
  
def _buildDataframeMapCanada_EN():
    # Get working directory
    wkdir = os.path.dirname(__file__)
    config = ConfigParser()
    filePath = f"{wkdir}/../../angelman_viz_keys/Config4.ini"
    if config.read(filePath):
        spreadsheet_id = config['CANADA']['SHEET_ID_MAP_CANADA']
        api_key = config['APIGoogleSheets']['KEY']
        sheet_name = 'Input'
        sheet_data = get_google_sheet_data(spreadsheet_id,sheet_name, api_key)
        df = pd.DataFrame(sheet_data['values'])# Utiliser la première ligne comme en-têtes
        df.columns = df.iloc[0]      # La première ligne devient les noms de colonnes
        df = df[1:].reset_index(drop=True)  # Supprimer la première ligne devenue inutile
        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
        df.rename(columns={"Id" : "id", "Genotype" : "genotype", "Gender" : "gender", "Postal_Code" : "postalCode", "Age" : "age"},inplace=True)     
        return df

@lru_cache(maxsize=1)
def _loadCanadaMunicipalities():

    shapefile = Path(
       BASE_DIR / "data" /"lcsd000b21a_e.shp"
    )

    municipalities = gpd.read_file(shapefile)

    municipalities = municipalities[
        ["CSDUID", "CSDNAME", "geometry"]
    ].copy()

    # Convert to latitude / longitude
    municipalities = municipalities.to_crs("EPSG:4326")

    return municipalities

def _transformersMapCanada_EN(df):

    df = df.copy().reset_index(drop=True)

    # Age
    df["age"] = pd.to_numeric(
        df["age"], errors="coerce"
    )

    df["age"] = df["age"].fillna(0)

    df["groupAge"] = pd.cut(
        df["age"],
        bins=[-0.1, 4, 8, 12, 18, 100],
        labels=[
            "<4 years",
            "4-8 years",
            "8-12 years",
            "12-17 years",
            ">18 years"
        ],
        right=False
    )

    # Postal code normalization
    df["postalCode"] = (
        df["postalCode"]
        .astype("string")
        .str.strip()
        .str.upper()
        .str.replace(r"\.0$", "", regex=True)
        .str.replace(r"[\s-]", "", regex=True)
        .str.replace(
            r"^([A-Z][0-9][A-Z])([0-9][A-Z][0-9])$",
            r"\1 \2",
            regex=True
        )
    )

    df["FSA"] = df["postalCode"].str[:3]

    # Geolocation with pgeocode
    nomi = pgeocode.Nominatim("ca")

    geo = nomi.query_postal_code(
        df["FSA"].fillna("").tolist()
    )

    df["postalArea"] = geo["place_name"].to_numpy()
    df["region"] = geo["state_name"].to_numpy()
    df["province"] = geo["county_name"].to_numpy()
    df["latitude"] = geo["latitude"].to_numpy()
    df["longitude"] = geo["longitude"].to_numpy()
    df["state_code"] = geo["state_code"].to_numpy()

    # Load official Canadian municipalities
    municipalities = _loadCanadaMunicipalities()

    # Select valid coordinates
    valid = df[
        df["latitude"].notna()
        & df["longitude"].notna()
    ].copy()

    # Convert coordinates into geographic points
    points = gpd.GeoDataFrame(
        valid,
        geometry=gpd.points_from_xy(
            valid["longitude"],
            valid["latitude"]
        ),
        crs="EPSG:4326"
    )

    # Spatial join
    joined = gpd.sjoin(
        points,
        municipalities,
        how="left",
        predicate="within"
    )

    # Keep only unambiguous spatial matches
    matched = joined[joined["CSDUID"].notna()]

    matched = matched[
        ~matched.index.duplicated(keep=False)
    ]

    # Retrieve official municipality
    df["city"] = matched["CSDNAME"].reindex(df.index)
    df["city_code"] = matched["CSDUID"].reindex(df.index)

    # Geographic status
    df["status"] = df["region"].notna().map(
        {True: "OK", False: "Not found"}
    )

    df["cityStatus"] = df["city"].notna().map(
        {True: "Matched", False: "Not matched"}
    )

    # Display unmatched municipalities
    print(
        df.loc[
            df["cityStatus"] == "Not matched",
            ["postalCode", "postalArea", "region"]
        ]
    )

    # Keep valid regions
    df = df[df["status"] == "OK"].reset_index(drop=True)

    df.rename(columns={
        "id": "indexation",
        "status": "status1"
    }, inplace=True)

    return df

class T_MapCanada_EN(T_ReaderAbstract):

    def readData(self):
        self.df = _buildDataframeMapCanada_EN()
        self.df = _transformersMapCanada_EN(self.df)
        return self.df

if __name__ == "__main__": 
    reader = T_MapCanada_EN()
    df = reader.readData()

    print(df.head())
    print(df.shape)
    #df.to_excel("Netherland.xlsx")
    
    