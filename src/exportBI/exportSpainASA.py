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
  
def _buildDataframeMapASASpain_EN():
    # Get working directory
    wkdir = os.path.dirname(__file__)
    config = ConfigParser()
    filePath = f"{wkdir}/../../angelman_viz_keys/Config4.ini"
    if config.read(filePath):
        spreadsheet_id = config['ASASPAIN']['SHEET_ID_MAP_ASASPAIN']
        api_key = config['APIGoogleSheets']['KEY']
        sheet_name = 'Input'
        sheet_data = get_google_sheet_data(spreadsheet_id,sheet_name, api_key)
        df = pd.DataFrame(sheet_data['values'])# Utiliser la première ligne comme en-têtes
        df.columns = df.iloc[0]      # La première ligne devient les noms de colonnes
        df = df[1:].reset_index(drop=True)  # Supprimer la première ligne devenue inutile
        df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
        df = df[['Id', 'Genotype', 'Gender', 'Postal_Code', 'Age', 'TechnicalKey' ]]
        df.rename(columns={"Id" : "id", "Genotype" : "genotype", "Gender" : "gender", "Postal_Code" : "postalCode", "Age" : "age", "TechnicalKey": "technicalKey"},inplace=True)
            
        return df

def _transformersMapASASpain_EN(df):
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
    .str.strip()
    .str.split("-").str[0]
    .str.zfill(5)
    )


    nomi = pgeocode.Nominatim("es")

    geo = nomi.query_postal_code(df["postalCode"].tolist())
    df["city"] = geo["place_name"].to_numpy()
    df["region"] = geo["state_name"].to_numpy()
    df["province"] = geo["county_name"].to_numpy()
    df["latitude"] = geo["latitude"].to_numpy()
    df["longitude"] = geo["longitude"].to_numpy()
    df["state_code"] = geo["state_code"].to_numpy()
    df["status"] = df["state_code"].notna().map(
            {True: "OK", False: "Not found"}
        )

    df.rename(columns={"id": "indexation","status" : "status1"},inplace=True)
            
   
    return df

def _transformersMapASASpain_SP(df):
    df.rename(columns={"gender" : "sexo", "city" : "ciudad", "province" : "provincia", "genotype" : "genotipo", "age": "edad", "groupAge": "groupEdad"},inplace=True)
    
    df["genotipo"] = df["genotipo"].replace("Deletion", "Deleción")
    df["genotipo"] = df["genotipo"].replace("Mutation", "Mutación UBE3A")
    df["genotipo"] = df["genotipo"].replace("Clinical","Diagnóstico Clínico")
    df["genotipo"] = df["genotipo"].replace("I don't know", "Lo perdio")
    df["genotipo"] = df["genotipo"].replace("ICD", "Defecto en centro de impronta ICD")
    df["genotipo"] = df["genotipo"].replace("UPD", "Disomía uniparental UPD")
    df["sexo"] = df["sexo"].replace("H", "Hombre")
    df["sexo"] = df["sexo"].replace("F", "Mujer")
    df["groupEdad"] = df["groupEdad"].replace("<4 years", "<4 años")
    df["groupEdad"] = df["groupEdad"].replace("4-8 years", "4-8 años")
    df["groupEdad"] = df["groupEdad"].replace("8-12 years", "8-12 años")
    df["groupEdad"] = df["groupEdad"].replace("12-17 years", "12-17 años")
    df["groupEdad"] = df["groupEdad"].replace(">18 years", ">18 años")
    return df
    
class T_MapASASpain_EN(T_ReaderAbstract):

    def readData(self):
        self.df = _buildDataframeMapASASpain_EN()
        self.df = _transformersMapASASpain_EN(self.df)
        return self.df

class T_MapASASpain_SP():
    
    def readData(self):
        self.df = _buildDataframeMapASASpain_EN()
        self.df = _transformersMapASASpain_EN(self.df)
        self.df = _transformersMapASASpain_SP(self.df)
        return self.df
 
if __name__ == "__main__": 
    reader = T_MapASASpain_EN()
    df = reader.readData()

    reader = T_MapASASpain_SP()
    df = reader.readData()
    print(df.head())
    print(df.shape)