import sys
import os
import requests
import re
import pandas as pd
import time
import os
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
import pgeocode
# met le *parent* du script (souvent .../src) dans sys.path
SRC_DIR = Path(__file__).resolve().parents[1]  # .../src
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from exportBI.exportTools import get_google_sheet_data, T_ReaderAbstract, BuildDataframeFromRegistry

county_to_region = {
    "Greater London": "London",

    "Cumbria": "North West",
    "Greater Manchester": "North West",
    "Merseyside": "North West",
    "Lancashire": "North West",
    "Cheshire": "North West",

    "Durham": "North East",
    "Tyne and Wear": "North East",
    "Northumberland": "North East",

    "North Yorkshire": "Yorkshire and the Humber",
    "South Yorkshire": "Yorkshire and the Humber",
    "West Yorkshire": "Yorkshire and the Humber",
    "East Riding of Yorkshire": "Yorkshire and the Humber",

    "Leicestershire": "East Midlands",
    "Nottinghamshire": "East Midlands",
    "Derbyshire": "East Midlands",
    "Lincolnshire": "East Midlands",
    "Northamptonshire": "East Midlands",
    "Rutland": "East Midlands",

    "West Midlands": "West Midlands",
    "Staffordshire": "West Midlands",
    "Warwickshire": "West Midlands",
    "Worcestershire": "West Midlands",
    "Herefordshire": "West Midlands",
    "Shropshire": "West Midlands",

    "Cambridgeshire": "East of England",
    "Norfolk": "East of England",
    "Suffolk": "East of England",
    "Essex": "East of England",
    "Hertfordshire": "East of England",
    "Bedfordshire": "East of England",

    "Berkshire": "South East",
    "East Sussex": "South East",
    "West Sussex": "South East",
    "Hampshire": "South East",
    "Oxfordshire": "South East",
    "Kent": "South East",
    "Surrey": "South East",
    "Buckinghamshire": "South East",
    "Isle of Wight": "South East",

    "County of Bristol": "South West",
    "Bristol": "South West",
    "Devon": "South West",
    "Cornwall": "South West",
    "Dorset": "South West",
    "Somerset": "South West",
    "Wiltshire": "South West",
    "Gloucestershire": "South West"
}
  
def _buildDataframeMapUK_EN():
    # Get working directory
    wkdir = os.path.dirname(__file__)
    config = ConfigParser()
    filePath = f"{wkdir}/../../angelman_viz_keys/Config4.ini"
    if config.read(filePath):
        spreadsheet_id = config['UK']['SHEET_ID_MAP_UK']
        api_key = config['APIGoogleSheets']['KEY']
        sheet_name = 'Input'
        sheet_data = get_google_sheet_data(spreadsheet_id,sheet_name, api_key)
        df = pd.DataFrame(sheet_data['values'])# Utiliser la première ligne comme en-têtes
        df.columns = df.iloc[0]      # La première ligne devient les noms de colonnes
        df = df[1:].reset_index(drop=True)  # Supprimer la première ligne devenue inutile
        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
        df.rename(columns={"Id" : "id", "Genotype" : "genotype", "Gender" : "gender", "Postal_Code" : "postalCode", "Age" : "age"},inplace=True)     
        return df

def get_uk_geography(postal_code, session):

    result = {
        "city": None,
        "city_raw": None,
        "region": None,
        "province": None,
        "nation": None,
        "latitude": None,
        "longitude": None,
        "state_code": None,
        "geo_precision": None,
        "geo_source": None,
        "status": "Not found"
    }

    if pd.isna(postal_code) or not postal_code:
        return result

    postal_code = re.sub(
        r"\s+", "", str(postal_code).upper()
    )

    base_url = "https://api.postcodes.io"

    is_full = bool(
        re.fullmatch(
            r"[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}",
            postal_code
        )
    ) or postal_code == "GIR0AA"

    try:

        if is_full:

            response = session.get(
                f"{base_url}/postcodes/{postal_code}",
                timeout=15
            )

            if response.status_code == 404:
                return result

            response.raise_for_status()
            data = response.json()["result"]

            result["latitude"] = data.get("latitude")
            result["longitude"] = data.get("longitude")
            result["geo_precision"] = "Full postcode"

        else:

            # Recherche du secteur postal
            response = session.get(
                f"{base_url}/outcodes/{postal_code}",
                timeout=15
            )

            if response.status_code == 404:
                return result

            response.raise_for_status()
            outcode = response.json()["result"]

            lat = outcode.get("latitude")
            lon = outcode.get("longitude")

            result["latitude"] = lat
            result["longitude"] = lon
            result["geo_precision"] = "Outward code"
            result["geo_source"] = "Postcodes.io"

            # Informations directement disponibles
            countries = outcode.get("country") or []
            districts = outcode.get("admin_district") or []
            counties = outcode.get("admin_county") or []

            if len(countries) == 1:
                result["nation"] = countries[0]

            if len(districts) == 1:
                result["city_raw"] = districts[0]

            if len(counties) == 1:
                result["province"] = counties[0]

            # Cas de Scotland, Wales et Northern Ireland
            if result["nation"] in [
                "Scotland",
                "Wales",
                "Northern Ireland"
            ]:
                result["region"] = result["nation"]

            # Région anglaise via le county si possible
            if result["nation"] == "England":
                result["region"] = county_to_region.get(
                    result["province"]
                )

            if lat is None or lon is None:
                result["status"] = "Incomplete"
                return result

            # Recherche de plusieurs codes postaux proches
            response = session.get(
                f"{base_url}/postcodes",
                params={
                    "lat": lat,
                    "lon": lon,
                    "limit": 100,
                    "radius": 2000
                },
                timeout=15
            )

            response.raise_for_status()

            nearby = response.json().get("result") or []

            # Conservation du bon secteur postal
            matching = [
                item for item in nearby
                if item.get("outcode") == postal_code
            ]

            if not matching:

                result["city"] = result["city_raw"]

                result["status"] = (
                    "Estimated"
                    if result["region"]
                    else "Incomplete"
                )

                return result

            # Vérification des régions identifiées
            regions = {
                item.get("region")
                for item in matching
                if item.get("region")
            }

            # Vérification des districts identifiés
            matched_districts = {
                item.get("admin_district")
                for item in matching
                if item.get("admin_district")
            }

            # Vérification des nations identifiées
            matched_countries = {
                item.get("country")
                for item in matching
                if item.get("country")
            }

            if (
                len(regions) > 1
                or len(matched_countries) > 1
            ):
                result["region"] = None
                result["status"] = "Ambiguous"
                return result

            # Code postal correspondant le plus proche
            data = matching[0]

            if len(matched_districts) > 1:
                result["geo_precision"] = (
                    "Outward code - Multiple districts"
                )

        # Extraction des données administratives
        nation = data.get("country")
        district = data.get("admin_district")
        county = data.get("admin_county")

        result["nation"] = nation

        if nation == "England":
            result["region"] = (
                data.get("region") or result["region"]
            )
        else:
            result["region"] = nation

        result["city_raw"] = data.get("bua") or district
        result["city"] = result["city_raw"]

        result["province"] = county or district

        result["state_code"] = (
            data.get("codes") or {}
        ).get("admin_district")

        result["geo_source"] = "Postcodes.io"

        if result["region"]:
            result["status"] = (
                "OK" if is_full else "Estimated"
            )
        else:
            result["status"] = "Incomplete"

    except (requests.RequestException, ValueError):
        result["status"] = "API error"

    return result


nomi = pgeocode.Nominatim("gb")


def get_pgeocode_fallback(postal_code):

    if pd.isna(postal_code) or not postal_code:
        return {}

    postal_code = re.sub(
        r"\s+", "", str(postal_code).upper()
    )

    # Conversion en outward code
    outward_code = re.sub(
        r"^(.+)\d[A-Z]{2}$",
        r"\1",
        postal_code
    )

    geo = nomi.query_postal_code(outward_code)

    if pd.isna(geo["state_name"]):
        return {}

    nation = geo["state_name"]

    province = (
        geo["county_name"]
        if pd.notna(geo["county_name"])
        else None
    )

    city = (
        geo["place_name"]
        if pd.notna(geo["place_name"])
        else None
    )

    if nation == "England":
        region = county_to_region.get(province)
    else:
        region = nation

    return {
        "city": city,
        "city_raw": city,
        "nation": nation,
        "region": region,
        "province": province,
        "latitude": geo["latitude"],
        "longitude": geo["longitude"],
        "geo_source": "pgeocode",
        "geo_precision": "Outward code"
    }


def _transformersMapUK_EN(df):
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
        .str.upper()
        .str.replace(r"\s+", "", regex=True)
    )

    # Codes postaux distincts
    postal_codes = df["postalCode"].dropna().unique()

    geo_cache = {}

    # Configuration des nouvelles tentatives API
    retry = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504]
    )

    adapter = HTTPAdapter(max_retries=retry)

    with requests.Session() as session:

        session.mount("https://", adapter)

        for i, postal_code in enumerate(postal_codes, start=1):

            geo_cache[postal_code] = get_uk_geography(
                postal_code,
                session
            )

            print(
                f"{i}/{len(postal_codes)} - "
                f"{postal_code} - "
                f"{geo_cache[postal_code]['status']}"
            )

    # Construction du DataFrame géographique
    geo = pd.DataFrame([
        geo_cache.get(code, {"status": "Not found"})
        for code in df["postalCode"]
    ])

    # Colonnes à intégrer
    columns = [
        "city",
        "city_raw",
        "region",
        "province",
        "nation",
        "latitude",
        "longitude",
        "state_code",
        "geo_precision",
        "geo_source",
        "status"
    ]

    for col in columns:
        df[col] = (
            geo[col].to_numpy()
            if col in geo
            else None
        ) 

    city_mapping = {
    "Aberdeen City": "Aberdeen",
    "Glasgow City": "Glasgow",
    "City of Edinburgh": "Edinburgh",
    "Newcastle upon Tyne": "Newcastle",
    "Brighton and Hove": "Brighton",
    "Leeds (Leeds)": "Leeds",
    "Cambridge (Cambridge)": "Cambridge",
    "Derry City and Strabane": "Derry",
    "Bristol, City of": "Bristol"
    }

    df["city"] = df["city"].replace(city_mapping)

    df.loc[
        df["region"].str.strip().str.lower() == "london",
        "city"
    ] = "London"

    df["region"] = df["region"].replace({
        "Yorkshire and The Humber": "Yorkshire and the Humber"
    })
    
    df.rename(columns={
        "id": "indexation",
        "status": "status1"
    }, inplace=True)

    df.drop(
    columns=["city_raw", "geo_precision", "geo_source"],
    inplace=True
    )
   
    return df


class T_MapUK_EN(T_ReaderAbstract):

    def readData(self):
        self.df = _buildDataframeMapUK_EN()
        self.df = _transformersMapUK_EN(self.df)
        return self.df

if __name__ == "__main__": 
    reader = T_MapUK_EN()
    df = reader.readData()

    print(df.head())
    print(df.shape)

    print("\n--- Statuts ---")
    print(df["status1"].value_counts(dropna=False))

    print("\n--- Sources ---")
    print(df["geo_source"].value_counts(dropna=False))

    print("\n--- Régions ---")
    print(df["region"].value_counts(dropna=False))

    print("\n--- Villes ---")
    print(df["city"].value_counts(dropna=False))

    print("\n--- Codes postaux problématiques ---")

    print(
        df.loc[
            ~df["status1"].isin(["OK", "Estimated"]),
            [
                "postalCode",
                "city",
                "region",
                "province",
                "status1"
            ]
        ].to_string(index=False)
    )

    #df.to_excel("Angelman_UK_Postcodes4.xlsx")
    
    