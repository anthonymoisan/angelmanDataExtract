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
  
def _buildDataframeMapPoland_EN():
    # Get working directory
    wkdir = os.path.dirname(__file__)
    config = ConfigParser()
    filePath = f"{wkdir}/../../angelman_viz_keys/Config4.ini"
    if config.read(filePath):
        spreadsheet_id = config['POLAND']['SHEET_ID_MAP_POLAND']
        api_key = config['APIGoogleSheets']['KEY']
        sheet_name = 'Input'
        sheet_data = get_google_sheet_data(spreadsheet_id,sheet_name, api_key)
        df = pd.DataFrame(sheet_data['values'])# Utiliser la première ligne comme en-têtes
        df.columns = df.iloc[0]      # La première ligne devient les noms de colonnes
        df = df[1:].reset_index(drop=True)  # Supprimer la première ligne devenue inutile
        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
        df.rename(columns={"Id" : "id", "Genotype" : "genotype", "Gender" : "gender", "Postal_Code" : "postalCode", "Age" : "age"},inplace=True)     
        return df

def _transformersMapPoland_EN(df):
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
    .str.replace(r"^([0-9]{2})([0-9]{3})$", r"\1-\2", regex=True)
    )


    nomi = pgeocode.Nominatim("pl")

    geo = nomi.query_postal_code(df["postalCode"].tolist())

    df["city"] = geo["place_name"].to_numpy()
    df["region"] = geo["state_name"].to_numpy()
    df["province"] = geo["county_name"].to_numpy()
    df["latitude"] = geo["latitude"].to_numpy()
    df["longitude"] = geo["longitude"].to_numpy()
    df["state_code"] = geo["state_code"].to_numpy()

    df["status"] = df["region"].notna().map(
        {True: "OK", False: "Not found"}
    )
    df = df[df["status"] == "OK"].reset_index(drop=True)

    df.rename(columns={
        "id": "indexation",
        "status": "status1"
    }, inplace=True)        
   
    return df

def _transformersMapPoland_PL(df):
    df["gender"] = df["gender"].replace("H", "Mężczyzna")
    df["gender"] = df["gender"].replace("F", "Kobieta")
    
    df["genotype"] = df["genotype"].replace("UPD","Disomia uniparentalna")
    df["genotype"] = df["genotype"].replace("Clinical","Diagnoza kliniczna")
    df["genotype"] = df["genotype"].replace("I don't know","Nie wiem")
    df["genotype"] = df["genotype"].replace("ICD","Defekt centrum imprintingu")
    df["genotype"] = df["genotype"].replace("Deletion","Delecja")
    df["genotype"] = df["genotype"].replace("Mutation","Mutacja")

    df["groupAge"] = df["groupAge"].replace("<4 years", "<4 lata")
    df["groupAge"] = df["groupAge"].replace("4-8 years", "4-8 lata")
    df["groupAge"] = df["groupAge"].replace("8-12 years", "8-12 lata")
    df["groupAge"] = df["groupAge"].replace("12-17 years", "12-17 lata")
    df["groupAge"] = df["groupAge"].replace(">18 years", ">18 lata")
    return df


class T_MapPoland_EN(T_ReaderAbstract):

    def readData(self):
        self.df = _buildDataframeMapPoland_EN()
        self.df = _transformersMapPoland_EN(self.df)
        return self.df


class T_MapPoland_PL():
    
    def readData(self):
        self.df = _buildDataframeMapPoland_EN()
        self.df = _transformersMapPoland_EN(self.df)
        self.df = _transformersMapPoland_PL(self.df)
        return self.df


if __name__ == "__main__": 
    reader = T_MapPoland_EN()
    df = reader.readData()

    reader = T_MapPoland_PL()
    df = reader.readData()

    print(df.head())
    print(df.shape)
    
    