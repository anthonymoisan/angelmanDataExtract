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
  
def _buildDataframeMapUSA_EN():
    # Get working directory
    wkdir = os.path.dirname(__file__)
    config = ConfigParser()
    filePath = f"{wkdir}/../../angelman_viz_keys/Config4.ini"
    if config.read(filePath):
        spreadsheet_id = config['USA']['SHEET_ID_MAP_USA']
        api_key = config['APIGoogleSheets']['KEY']
        sheet_name = 'Data'
        sheet_data = get_google_sheet_data(spreadsheet_id,sheet_name, api_key)
        df = pd.DataFrame(sheet_data['values'])# Utiliser la première ligne comme en-têtes
        df.columns = df.iloc[0]      # La première ligne devient les noms de colonnes
        df = df[1:].reset_index(drop=True)  # Supprimer la première ligne devenue inutile
        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
        return df

def _transformersMapUSA_EN(df):
    df['age'] = pd.to_numeric(df['age'], errors='coerce')
    df['age'] = df['age'].fillna(0)

    df["groupAge"] = pd.cut(
        df["age"],
        bins=[-0.1, 4, 8, 12, 18, 100],
        labels=["<4 years", "4-8 years", "8-12 years", "12-17 years", ">18 years"],
        right = False
    )  

    df["zipcode"] = (
    df["zipcode"]
    .str.strip()
    .str.split("-").str[0]
    .str.zfill(5)
    )

    # Chargement du référentiel américain
    nomi = pgeocode.Nominatim("us")

    # Recherche des informations géographiques
    geo = nomi.query_postal_code(df["zipcode"].tolist())

    # Enrichissement des données
    df["city"] = geo["place_name"].to_numpy()
    df["state"] = geo["state_name"].to_numpy()
    df["state_code"] = geo["state_code"].to_numpy()
    df["latitude"] = geo["latitude"].to_numpy()
    df["longitude"] = geo["longitude"].to_numpy()

    # Contrôle qualité
    df["status"] = df["state_code"].notna().map(
        {True: "OK", False: "Not found"}
    )

    df.rename(columns={"sex" : "gender", "state" : "state1", "status" : "status1", "CITY" : "city", "STATE" : "states", "GENOTYPE" : "genotype"},inplace=True)
      

    return df
    
class T_MapUSA_EN(T_ReaderAbstract):

    def readData(self):
        self.df = _buildDataframeMapUSA_EN()
        self.df = _transformersMapUSA_EN(self.df)
        return self.df
 
if __name__ == "__main__": 
    reader = T_MapUSA_EN()
    df = reader.readData()
    print(df.head())
    print(df.shape)