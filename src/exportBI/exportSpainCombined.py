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
from exportBI.exportTools import T_ReaderAbstract
from tools.utilsTools import readTable 
from tools.crypto_utils import decrypt_dataframe_auto
import exportBI.agregator.agregator as agregator

def aggregate_Spain():
    """
    Method to aggregate Spain and ASA Spain dataframes
    """
    df_spain = readTable("T_MapSpain_English")
    decrypt_dataframe_auto(df_spain, inplace=True)
    df_asaspain = readTable("T_MapASASpain_English")
    decrypt_dataframe_auto(df_asaspain, inplace=True)
    
    df_combined = agregator.aggregate_dataframes(
        dataframes=[df_spain, df_asaspain],
        key="technicalKey",
        strategy="first_non_null",
        drop_missing_keys=True,
        normalize_key=True
    )
    return df_combined

class T_MapSpainCombined_EN(T_ReaderAbstract):

    def readData(self):
        self.df = aggregate_Spain()
        return self.df

if __name__ == "__main__": 
    reader = T_MapSpainCombined_EN()
    df = reader.readData()
    print(df.head())
    print(df.shape)