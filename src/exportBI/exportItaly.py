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
from exportBI.exportPoland import T_MapPoland_PL
from exportBI.exportTools import get_google_sheet_data, T_ReaderAbstract, BuildDataframeFromRegistry
  
def _buildDataframeMapItaly_EN():
    # Get working directory
    wkdir = os.path.dirname(__file__)
    config = ConfigParser()
    filePath = f"{wkdir}/../../angelman_viz_keys/Config4.ini"
    if config.read(filePath):
        spreadsheet_id = config['ITALY']['SHEET_ID_MAP_ITALY']
        api_key = config['APIGoogleSheets']['KEY']
        sheet_name = 'Input'
        sheet_data = get_google_sheet_data(spreadsheet_id,sheet_name, api_key)
        df = pd.DataFrame(sheet_data['values'])# Utiliser la première ligne comme en-têtes
        df.columns = df.iloc[0]      # La première ligne devient les noms de colonnes
        df = df[1:].reset_index(drop=True)  # Supprimer la première ligne devenue inutile
        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
        df.rename(columns={"Id" : "id", "Genotype" : "genotype", "Gender" : "gender", "Postal_Code" : "postalCode", "Age" : "age"},inplace=True)     
        return df

def _transformersMapItaly_EN(df):
    df['age'] = pd.to_numeric(df['age'], errors='coerce')
    df['age'] = df['age'].fillna(0)

    df["groupAge"] = pd.cut(
        df["age"],
        bins=[-0.1, 4, 8, 12, 18, 100],
        labels=["<4 years", "4-8 years", "8-12 years", "12-17 years", ">18 years"],
        right = False
    )  

    df["postalCode"] = (
    df["postalCode"]
    .astype("string")
    .str.strip()
    .str.replace(r"\.0$", "", regex=True)
    .str.replace(r"[\s-]", "", regex=True)
    .str.zfill(5)
    )

    nomi = pgeocode.Nominatim("it")

    geo = nomi.query_postal_code(
        df["postalCode"].fillna("").tolist()
    )

    df["city"] = geo["place_name"].to_numpy()
    df["region"] = geo["state_name"].to_numpy()
    df["province"] = geo["county_name"].to_numpy()
    df["latitude"] = geo["latitude"].to_numpy()
    df["longitude"] = geo["longitude"].to_numpy()
    df["state_code"] = geo["state_code"].to_numpy()

    df["status"] = df["region"].notna().map(
        {True: "OK", False: "Not found"}
    )

    # Conserver uniquement les lignes reconnues
    df = df[df["status"] == "OK"].reset_index(drop=True)

    df.rename(columns={
        "id": "indexation",
        "status": "status1"
    }, inplace=True)        
   
    return df

def _transformersMapItaly_IT(df):
    df["gender"] = df["gender"].replace("H", "Maschio")
    df["gender"] = df["gender"].replace("F", "Femmina")
 

    df["genotype"] = df["genotype"].replace("UPD","Disomia uniparentale")
    df["genotype"] = df["genotype"].replace("Clinical","Clinico")
    df["genotype"] = df["genotype"].replace("I don't know","Non lo so")
    df["genotype"] = df["genotype"].replace("ICD","Difetto del centro di imprinting")
    df["genotype"] = df["genotype"].replace("Deletion","Delezione")
    df["genotype"] = df["genotype"].replace("Mutation","Mutazione")

    df["groupAge"] = df["groupAge"].cat.rename_categories({
    "<4 years": "<4 anni",
    "4-8 years": "4-8 anni",
    "8-12 years": "8-12 anni",
    "12-17 years": "12-17 anni",
    ">18 years": ">18 anni"
    })
    return df


class T_MapItaly_EN(T_ReaderAbstract):

    def readData(self):
        self.df = _buildDataframeMapItaly_EN()
        self.df = _transformersMapItaly_EN(self.df)
        return self.df


class T_MapItaly():
    
    def readData(self):
        self.df = _buildDataframeMapItaly_EN()
        self.df = _transformersMapItaly_EN(self.df)
        self.df = _transformersMapItaly_IT(self.df)
        return self.df


if __name__ == "__main__": 
    reader = T_MapItaly_EN()
    df = reader.readData()
    reader = T_MapItaly()
    df = reader.readData()

    print(df.head())
    print(df.shape)
    
    