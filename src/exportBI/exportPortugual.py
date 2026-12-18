import sys
import os
import pandas as pd
import time
import os
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
import pgeocode
# met le *parent* du script (souvent .../src) dans sys.path
SRC_DIR = Path(__file__).resolve().parents[1]  # .../src
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from exportBI.exportTools import get_google_sheet_data, T_ReaderAbstract, BuildDataframeFromRegistry
  
def _buildDataframeMapPortugual_EN():
    # Get working directory
    wkdir = os.path.dirname(__file__)
    config = ConfigParser()
    filePath = f"{wkdir}/../../angelman_viz_keys/Config4.ini"
    if config.read(filePath):
        spreadsheet_id = config['PORTUGUAL']['SHEET_ID_MAP_PORTUGUAL']
        api_key = config['APIGoogleSheets']['KEY']
        sheet_name = 'Input'
        sheet_data = get_google_sheet_data(spreadsheet_id,sheet_name, api_key)
        df = pd.DataFrame(sheet_data['values'])# Utiliser la première ligne comme en-têtes
        df.columns = df.iloc[0]      # La première ligne devient les noms de colonnes
        df = df[1:].reset_index(drop=True)  # Supprimer la première ligne devenue inutile
        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
        df.rename(columns={"Id" : "id", "Genotype" : "genotype", "Gender" : "gender", "Postal_Code" : "postalCode", "Age" : "age"},inplace=True)     
        return df

def _transformersMapPortugal_EN(df):

    df = df.copy().reset_index(drop=True)

    # Age
    df["age"] = pd.to_numeric(df["age"], errors="coerce")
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

    # Postal code normalization (XXXX-XXX)
    df["postalCode"] = (
        df["postalCode"]
        .astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
        .str.replace(r"[\s-]", "", regex=True)
        .str.replace(r"^(\d{4})(\d{3})$", r"\1-\2", regex=True)
    )

    # Portugal geolocation
    nomi = pgeocode.Nominatim("pt")

    # Exact postal code search
    geo = nomi.query_postal_code(
        df["postalCode"].fillna("").tolist()
    ).reset_index(drop=True)

    # Load postal code reference
    reference = nomi._data.copy()

    reference["prefix"] = (
        reference["postal_code"]
        .astype("string")
        .str[:4]
    )

    reference = reference.dropna(
        subset=["state_name", "latitude", "longitude"]
    )

    # Geographical accuracy
    df["geoAccuracy"] = "Exact"

    # Identify postal codes not found
    missing = geo["state_name"].isna()

    df.loc[missing, "geoAccuracy"] = "Not found"

    # Fallback using the first four digits
    for i in geo.index[missing]:

        postal_code = df.at[i, "postalCode"]

        if pd.isna(postal_code):
            continue

        prefix = str(postal_code)[:4]

        if len(prefix) != 4 or not prefix.isdigit():
            continue

        candidates = reference[
            reference["prefix"] == prefix
        ]

        if candidates.empty:
            continue

        # Check that the district is unambiguous
        if candidates["state_name"].nunique() != 1:
            continue

        geo.at[i, "state_name"] = (
            candidates.iloc[0]["state_name"]
        )

        geo.at[i, "state_code"] = (
            candidates.iloc[0]["state_code"]
        )

        # Municipality
        municipalities = candidates["county_name"].dropna().unique()

        if len(municipalities) == 1:

            geo.at[i, "county_name"] = municipalities[0]

        else:

            geo.at[i, "county_name"] = None

        # Postal locality
        cities = candidates["place_name"].dropna().unique()

        if len(cities) == 1:

            geo.at[i, "place_name"] = cities[0]

        elif len(municipalities) == 1:

            geo.at[i, "place_name"] = municipalities[0]

        else:

            geo.at[i, "place_name"] = None

        # Approximate geographical coordinates
        geo.at[i, "latitude"] = candidates["latitude"].median()
        geo.at[i, "longitude"] = candidates["longitude"].median()

        df.at[i, "geoAccuracy"] = "Prefix"

    # Geographic information
    df["city"] = geo["place_name"].to_numpy()
    df["region"] = geo["state_name"].to_numpy()
    df["province"] = geo["county_name"].to_numpy()
    df["latitude"] = geo["latitude"].to_numpy()
    df["longitude"] = geo["longitude"].to_numpy()
    df["state_code"] = geo["state_code"].to_numpy()

    # Status
    df["status"] = df["region"].notna().map(
        {True: "OK", False: "Not found"}
    )

    # Display geolocation statistics
    print("Geolocation accuracy:")
    print(df["geoAccuracy"].value_counts())

    # Display postal codes still not found
    print("Postal codes not found:")

    print(
        df.loc[
            df["status"] == "Not found",
            ["postalCode", "geoAccuracy"]
        ]
    )

    # Keep valid records
    df = df[df["status"] == "OK"].reset_index(drop=True)

    df.rename(columns={
        "id": "indexation",
        "status": "status1"
    }, inplace=True)

    return df

class T_MapPortugal_EN(T_ReaderAbstract):

    def readData(self):
        self.df = _buildDataframeMapPortugual_EN()
        self.df = _transformersMapPortugal_EN(self.df)
        return self.df


if __name__ == "__main__": 
    reader = T_MapPortugal_EN()
    df = reader.readData()


    print(df.head())
    print(df.shape)
    
    