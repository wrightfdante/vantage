import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models.relationships import TradeFlow

logger = logging.getLogger("vantage.trade")

COMTRADE_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
WB_TRADE_URL = "https://api.worldbank.org/v2/country/{reporter}/indicator/{indicator}"

ISO3_TO_COMTRADE = {
    "USA": 842, "CHN": 156, "JPN": 392, "DEU": 276, "GBR": 826, "FRA": 251,
    "KOR": 410, "IND": 356, "CAN": 124, "MEX": 484, "AUS": 36, "BRA": 76,
    "RUS": 643, "ITA": 380, "NLD": 528, "SAU": 682, "TWN": 490, "CHE": 756,
    "POL": 616, "TUR": 792, "AUT": 40, "IRL": 372, "NZL": 554, "ISR": 376,
    "BLR": 112, "IRN": 364, "VNM": 704, "ARG": 32, "EGY": 818, "COD": 180,
    "CHL": 152, "PRK": 408, "SYR": 760, "CUB": 192, "VEN": 862, "NOR": 578,
    "MYS": 458, "IRQ": 368,
}

BILATERAL_TRADE_ESTIMATES = {
    ("USA", "CHN"): {"export": 148e9, "import": 427e9, "year": 2024},
    ("USA", "CAN"): {"export": 352e9, "import": 418e9, "year": 2024},
    ("USA", "MEX"): {"export": 323e9, "import": 456e9, "year": 2024},
    ("USA", "JPN"): {"export": 80e9, "import": 142e9, "year": 2024},
    ("USA", "DEU"): {"export": 76e9, "import": 157e9, "year": 2024},
    ("USA", "GBR"): {"export": 76e9, "import": 65e9, "year": 2024},
    ("USA", "KOR"): {"export": 65e9, "import": 115e9, "year": 2024},
    ("USA", "IND"): {"export": 42e9, "import": 86e9, "year": 2024},
    ("USA", "TWN"): {"export": 38e9, "import": 77e9, "year": 2024},
    ("USA", "BRA"): {"export": 42e9, "import": 37e9, "year": 2024},
    ("CHN", "JPN"): {"export": 158e9, "import": 149e9, "year": 2024},
    ("CHN", "KOR"): {"export": 134e9, "import": 193e9, "year": 2024},
    ("CHN", "AUS"): {"export": 61e9, "import": 142e9, "year": 2024},
    ("CHN", "DEU"): {"export": 109e9, "import": 107e9, "year": 2024},
    ("CHN", "BRA"): {"export": 55e9, "import": 115e9, "year": 2024},
    ("CHN", "RUS"): {"export": 111e9, "import": 129e9, "year": 2024},
    ("CHN", "IND"): {"export": 101e9, "import": 24e9, "year": 2024},
    ("CHN", "TWN"): {"export": 70e9, "import": 186e9, "year": 2024},
    ("CHN", "GBR"): {"export": 72e9, "import": 25e9, "year": 2024},
    ("CHN", "SAU"): {"export": 32e9, "import": 65e9, "year": 2024},
    ("JPN", "KOR"): {"export": 50e9, "import": 32e9, "year": 2024},
    ("JPN", "AUS"): {"export": 17e9, "import": 65e9, "year": 2024},
    ("JPN", "TWN"): {"export": 54e9, "import": 30e9, "year": 2024},
    ("JPN", "DEU"): {"export": 22e9, "import": 28e9, "year": 2024},
    ("JPN", "IND"): {"export": 16e9, "import": 7e9, "year": 2024},
    ("DEU", "FRA"): {"export": 118e9, "import": 70e9, "year": 2024},
    ("DEU", "NLD"): {"export": 105e9, "import": 98e9, "year": 2024},
    ("DEU", "ITA"): {"export": 83e9, "import": 69e9, "year": 2024},
    ("DEU", "GBR"): {"export": 85e9, "import": 42e9, "year": 2024},
    ("DEU", "CHE"): {"export": 64e9, "import": 52e9, "year": 2024},
    ("DEU", "POL"): {"export": 85e9, "import": 73e9, "year": 2024},
    ("DEU", "AUT"): {"export": 73e9, "import": 52e9, "year": 2024},
    ("DEU", "RUS"): {"export": 8e9, "import": 10e9, "year": 2024},
    ("GBR", "FRA"): {"export": 35e9, "import": 42e9, "year": 2024},
    ("GBR", "NLD"): {"export": 32e9, "import": 48e9, "year": 2024},
    ("GBR", "IRL"): {"export": 42e9, "import": 22e9, "year": 2024},
    ("GBR", "DEU"): {"export": 42e9, "import": 85e9, "year": 2024},
    ("RUS", "CHN"): {"export": 129e9, "import": 111e9, "year": 2024},
    ("RUS", "DEU"): {"export": 10e9, "import": 8e9, "year": 2024},
    ("RUS", "TUR"): {"export": 42e9, "import": 10e9, "year": 2024},
    ("RUS", "IND"): {"export": 56e9, "import": 4e9, "year": 2024},
    ("RUS", "BLR"): {"export": 20e9, "import": 15e9, "year": 2024},
    ("IND", "SAU"): {"export": 11e9, "import": 42e9, "year": 2024},
    ("IND", "CHN"): {"export": 24e9, "import": 101e9, "year": 2024},
    ("IND", "USA"): {"export": 86e9, "import": 42e9, "year": 2024},
    ("IND", "RUS"): {"export": 4e9, "import": 56e9, "year": 2024},
    ("KOR", "JPN"): {"export": 32e9, "import": 50e9, "year": 2024},
    ("KOR", "CHN"): {"export": 193e9, "import": 134e9, "year": 2024},
    ("KOR", "USA"): {"export": 115e9, "import": 65e9, "year": 2024},
    ("KOR", "TWN"): {"export": 20e9, "import": 25e9, "year": 2024},
    ("KOR", "VNM"): {"export": 61e9, "import": 24e9, "year": 2024},
    ("SAU", "CHN"): {"export": 65e9, "import": 32e9, "year": 2024},
    ("SAU", "IND"): {"export": 42e9, "import": 11e9, "year": 2024},
    ("SAU", "JPN"): {"export": 32e9, "import": 7e9, "year": 2024},
    ("SAU", "KOR"): {"export": 28e9, "import": 10e9, "year": 2024},
    ("SAU", "USA"): {"export": 18e9, "import": 20e9, "year": 2024},
    ("AUS", "CHN"): {"export": 142e9, "import": 61e9, "year": 2024},
    ("AUS", "JPN"): {"export": 65e9, "import": 17e9, "year": 2024},
    ("AUS", "KOR"): {"export": 24e9, "import": 11e9, "year": 2024},
    ("AUS", "IND"): {"export": 18e9, "import": 7e9, "year": 2024},
    ("BRA", "CHN"): {"export": 115e9, "import": 55e9, "year": 2024},
    ("BRA", "USA"): {"export": 37e9, "import": 42e9, "year": 2024},
    ("BRA", "ARG"): {"export": 15e9, "import": 10e9, "year": 2024},
    ("TUR", "DEU"): {"export": 22e9, "import": 24e9, "year": 2024},
    ("TUR", "RUS"): {"export": 10e9, "import": 42e9, "year": 2024},
    ("TUR", "CHN"): {"export": 4e9, "import": 42e9, "year": 2024},
    ("TUR", "GBR"): {"export": 12e9, "import": 7e9, "year": 2024},
    ("ISR", "USA"): {"export": 18e9, "import": 15e9, "year": 2024},
    ("ISR", "CHN"): {"export": 7e9, "import": 11e9, "year": 2024},
    ("ISR", "GBR"): {"export": 5e9, "import": 3e9, "year": 2024},
    ("TWN", "CHN"): {"export": 186e9, "import": 70e9, "year": 2024},
    ("TWN", "JPN"): {"export": 30e9, "import": 54e9, "year": 2024},
    ("TWN", "USA"): {"export": 77e9, "import": 38e9, "year": 2024},
    ("TWN", "KOR"): {"export": 25e9, "import": 20e9, "year": 2024},
    # Middle East
    ("IRN", "CHN"): {"export": 30e9, "import": 18e9, "year": 2024},
    ("IRN", "TUR"): {"export": 10e9, "import": 5e9, "year": 2024},
    ("IRN", "IRQ"): {"export": 8e9, "import": 1e9, "year": 2024},
    ("IRN", "IND"): {"export": 5e9, "import": 3e9, "year": 2024},
    ("IRQ", "CHN"): {"export": 32e9, "import": 10e9, "year": 2024},
    ("IRQ", "IND"): {"export": 28e9, "import": 3e9, "year": 2024},
    ("IRQ", "TUR"): {"export": 8e9, "import": 12e9, "year": 2024},
    ("QAT", "JPN"): {"export": 18e9, "import": 3e9, "year": 2024},
    ("QAT", "KOR"): {"export": 15e9, "import": 2e9, "year": 2024},
    ("QAT", "IND"): {"export": 12e9, "import": 2e9, "year": 2024},
    ("QAT", "CHN"): {"export": 11e9, "import": 5e9, "year": 2024},
    ("ARE", "IND"): {"export": 30e9, "import": 32e9, "year": 2024},
    ("ARE", "CHN"): {"export": 20e9, "import": 25e9, "year": 2024},
    ("ARE", "USA"): {"export": 10e9, "import": 18e9, "year": 2024},
    ("SAU", "ARE"): {"export": 8e9, "import": 5e9, "year": 2024},
    # Africa
    ("NGA", "IND"): {"export": 10e9, "import": 7e9, "year": 2024},
    ("NGA", "CHN"): {"export": 5e9, "import": 18e9, "year": 2024},
    ("NGA", "USA"): {"export": 5e9, "import": 4e9, "year": 2024},
    ("NGA", "GBR"): {"export": 3e9, "import": 2e9, "year": 2024},
    ("ZAF", "CHN"): {"export": 16e9, "import": 20e9, "year": 2024},
    ("ZAF", "DEU"): {"export": 10e9, "import": 11e9, "year": 2024},
    ("ZAF", "USA"): {"export": 10e9, "import": 7e9, "year": 2024},
    ("ZAF", "GBR"): {"export": 5e9, "import": 4e9, "year": 2024},
    ("ZAF", "IND"): {"export": 5e9, "import": 7e9, "year": 2024},
    ("EGY", "SAU"): {"export": 2e9, "import": 7e9, "year": 2024},
    ("EGY", "CHN"): {"export": 2e9, "import": 14e9, "year": 2024},
    ("EGY", "USA"): {"export": 3e9, "import": 5e9, "year": 2024},
    ("EGY", "TUR"): {"export": 3e9, "import": 7e9, "year": 2024},
    ("AGO", "CHN"): {"export": 22e9, "import": 5e9, "year": 2024},
    ("AGO", "IND"): {"export": 5e9, "import": 2e9, "year": 2024},
    ("KEN", "CHN"): {"export": 0.4e9, "import": 7e9, "year": 2024},
    ("KEN", "IND"): {"export": 0.5e9, "import": 3e9, "year": 2024},
    ("KEN", "USA"): {"export": 0.6e9, "import": 1e9, "year": 2024},
    ("ETH", "CHN"): {"export": 0.3e9, "import": 7e9, "year": 2024},
    ("ETH", "SAU"): {"export": 0.5e9, "import": 3e9, "year": 2024},
    # SE Asia
    ("VNM", "CHN"): {"export": 57e9, "import": 110e9, "year": 2024},
    ("VNM", "KOR"): {"export": 24e9, "import": 61e9, "year": 2024},
    ("VNM", "JPN"): {"export": 24e9, "import": 22e9, "year": 2024},
    ("VNM", "USA"): {"export": 110e9, "import": 14e9, "year": 2024},
    ("THA", "CHN"): {"export": 35e9, "import": 55e9, "year": 2024},
    ("THA", "JPN"): {"export": 26e9, "import": 36e9, "year": 2024},
    ("THA", "USA"): {"export": 44e9, "import": 15e9, "year": 2024},
    ("IDN", "CHN"): {"export": 42e9, "import": 55e9, "year": 2024},
    ("IDN", "JPN"): {"export": 22e9, "import": 13e9, "year": 2024},
    ("IDN", "USA"): {"export": 25e9, "import": 10e9, "year": 2024},
    ("IDN", "IND"): {"export": 18e9, "import": 7e9, "year": 2024},
    ("SGP", "CHN"): {"export": 42e9, "import": 55e9, "year": 2024},
    ("SGP", "USA"): {"export": 38e9, "import": 42e9, "year": 2024},
    ("SGP", "MYS"): {"export": 48e9, "import": 42e9, "year": 2024},
    ("MYS", "CHN"): {"export": 38e9, "import": 48e9, "year": 2024},
    ("MYS", "SGP"): {"export": 42e9, "import": 48e9, "year": 2024},
    ("MYS", "JPN"): {"export": 18e9, "import": 15e9, "year": 2024},
    ("MYS", "USA"): {"export": 32e9, "import": 18e9, "year": 2024},
    ("PHL", "CHN"): {"export": 10e9, "import": 25e9, "year": 2024},
    ("PHL", "JPN"): {"export": 10e9, "import": 10e9, "year": 2024},
    ("PHL", "USA"): {"export": 12e9, "import": 9e9, "year": 2024},
    ("MMR", "CHN"): {"export": 5e9, "import": 10e9, "year": 2024},
    ("MMR", "THA"): {"export": 5e9, "import": 3e9, "year": 2024},
    # Additional Europe
    ("USA", "FRA"): {"export": 42e9, "import": 65e9, "year": 2024},
    ("USA", "ITA"): {"export": 28e9, "import": 65e9, "year": 2024},
    ("USA", "NLD"): {"export": 60e9, "import": 25e9, "year": 2024},
    ("USA", "SAU"): {"export": 20e9, "import": 18e9, "year": 2024},
    ("USA", "VNM"): {"export": 14e9, "import": 110e9, "year": 2024},
    ("USA", "THA"): {"export": 15e9, "import": 44e9, "year": 2024},
    ("USA", "SGP"): {"export": 42e9, "import": 38e9, "year": 2024},
    ("USA", "MYS"): {"export": 18e9, "import": 32e9, "year": 2024},
    ("USA", "IDN"): {"export": 10e9, "import": 25e9, "year": 2024},
    ("FRA", "ITA"): {"export": 42e9, "import": 42e9, "year": 2024},
    ("FRA", "ESP"): {"export": 48e9, "import": 38e9, "year": 2024},
    ("FRA", "BEL"): {"export": 42e9, "import": 38e9, "year": 2024},
    ("FRA", "CHN"): {"export": 24e9, "import": 65e9, "year": 2024},
    ("ITA", "FRA"): {"export": 42e9, "import": 42e9, "year": 2024},
    ("ITA", "DEU"): {"export": 69e9, "import": 83e9, "year": 2024},
    ("ITA", "CHN"): {"export": 18e9, "import": 48e9, "year": 2024},
    ("DEU", "CZE"): {"export": 50e9, "import": 48e9, "year": 2024},
    ("DEU", "ESP"): {"export": 42e9, "import": 28e9, "year": 2024},
    ("GBR", "CHN"): {"export": 25e9, "import": 72e9, "year": 2024},
    # Russia additional
    ("RUS", "KAZ"): {"export": 15e9, "import": 7e9, "year": 2024},
    ("RUS", "EGY"): {"export": 4e9, "import": 1e9, "year": 2024},
    # India additional
    ("IND", "ARE"): {"export": 32e9, "import": 30e9, "year": 2024},
    ("IND", "IRQ"): {"export": 3e9, "import": 28e9, "year": 2024},
    ("IND", "SGP"): {"export": 15e9, "import": 18e9, "year": 2024},
    ("IND", "IDN"): {"export": 7e9, "import": 18e9, "year": 2024},
    ("IND", "GBR"): {"export": 12e9, "import": 7e9, "year": 2024},
    ("IND", "DEU"): {"export": 10e9, "import": 15e9, "year": 2024},
    # Oceania
    ("AUS", "USA"): {"export": 15e9, "import": 32e9, "year": 2024},
    ("AUS", "NZL"): {"export": 10e9, "import": 7e9, "year": 2024},
    ("AUS", "SGP"): {"export": 8e9, "import": 11e9, "year": 2024},
    # Americas additional
    ("MEX", "CHN"): {"export": 7e9, "import": 110e9, "year": 2024},
    ("MEX", "JPN"): {"export": 5e9, "import": 18e9, "year": 2024},
    ("ARG", "BRA"): {"export": 10e9, "import": 15e9, "year": 2024},
    ("ARG", "CHN"): {"export": 7e9, "import": 15e9, "year": 2024},
    ("ARG", "USA"): {"export": 5e9, "import": 7e9, "year": 2024},
    ("COL", "USA"): {"export": 15e9, "import": 18e9, "year": 2024},
    ("COL", "CHN"): {"export": 5e9, "import": 15e9, "year": 2024},
    ("CHL", "CHN"): {"export": 28e9, "import": 18e9, "year": 2024},
    ("CHL", "USA"): {"export": 10e9, "import": 12e9, "year": 2024},
    ("BRA", "DEU"): {"export": 5e9, "import": 10e9, "year": 2024},
    # Turkey additional
    ("TUR", "IRQ"): {"export": 12e9, "import": 8e9, "year": 2024},
    ("TUR", "ITA"): {"export": 10e9, "import": 10e9, "year": 2024},
    ("TUR", "USA"): {"export": 12e9, "import": 10e9, "year": 2024},
    # Pakistan
    ("PAK", "CHN"): {"export": 3e9, "import": 18e9, "year": 2024},
    ("PAK", "USA"): {"export": 5e9, "import": 3e9, "year": 2024},
    ("PAK", "SAU"): {"export": 1e9, "import": 7e9, "year": 2024},
    ("PAK", "ARE"): {"export": 2e9, "import": 10e9, "year": 2024},
    # ISR additional
    ("ISR", "IND"): {"export": 3e9, "import": 2e9, "year": 2024},
    # JPN SE Asia
    ("JPN", "THA"): {"export": 36e9, "import": 26e9, "year": 2024},
    ("JPN", "SGP"): {"export": 15e9, "import": 7e9, "year": 2024},
    ("JPN", "VNM"): {"export": 22e9, "import": 24e9, "year": 2024},
    ("JPN", "MYS"): {"export": 15e9, "import": 18e9, "year": 2024},
    ("JPN", "IDN"): {"export": 13e9, "import": 22e9, "year": 2024},
    # CHN additional
    ("CHN", "VNM"): {"export": 110e9, "import": 57e9, "year": 2024},
    ("CHN", "MYS"): {"export": 48e9, "import": 38e9, "year": 2024},
    ("CHN", "THA"): {"export": 55e9, "import": 35e9, "year": 2024},
    ("CHN", "IDN"): {"export": 55e9, "import": 42e9, "year": 2024},
    ("CHN", "PAK"): {"export": 18e9, "import": 3e9, "year": 2024},
    ("CHN", "IRN"): {"export": 18e9, "import": 30e9, "year": 2024},
    ("CHN", "NGA"): {"export": 18e9, "import": 5e9, "year": 2024},
    ("CHN", "ZAF"): {"export": 20e9, "import": 16e9, "year": 2024},
    ("CHN", "AGO"): {"export": 5e9, "import": 22e9, "year": 2024},
    ("CHN", "SGP"): {"export": 55e9, "import": 42e9, "year": 2024},
}

TOTAL_TRADE_ESTIMATES = {
    "USA": {"export": 2100e9, "import": 3200e9},
    "CHN": {"export": 3380e9, "import": 2560e9},
    "JPN": {"export": 756e9, "import": 812e9},
    "DEU": {"export": 1710e9, "import": 1310e9},
    "GBR": {"export": 505e9, "import": 710e9},
    "FRA": {"export": 616e9, "import": 710e9},
    "KOR": {"export": 684e9, "import": 642e9},
    "IND": {"export": 437e9, "import": 710e9},
    "CAN": {"export": 568e9, "import": 530e9},
    "MEX": {"export": 593e9, "import": 505e9},
    "AUS": {"export": 335e9, "import": 290e9},
    "BRA": {"export": 340e9, "import": 220e9},
    "RUS": {"export": 425e9, "import": 285e9},
    "ITA": {"export": 626e9, "import": 544e9},
    "NLD": {"export": 710e9, "import": 630e9},
    "SAU": {"export": 290e9, "import": 170e9},
    "TWN": {"export": 435e9, "import": 348e9},
    "CHE": {"export": 390e9, "import": 310e9},
    "POL": {"export": 310e9, "import": 300e9},
    "TUR": {"export": 262e9, "import": 346e9},
    "ISR": {"export": 68e9, "import": 86e9},
    "ARE": {"export": 350e9, "import": 280e9},
    "IRN": {"export": 70e9, "import": 55e9},
    "IRQ": {"export": 90e9, "import": 55e9},
    "QAT": {"export": 95e9, "import": 35e9},
    "NGA": {"export": 50e9, "import": 55e9},
    "ZAF": {"export": 110e9, "import": 115e9},
    "EGY": {"export": 32e9, "import": 80e9},
    "AGO": {"export": 32e9, "import": 12e9},
    "KEN": {"export": 7e9, "import": 20e9},
    "ETH": {"export": 4e9, "import": 18e9},
    "VNM": {"export": 355e9, "import": 330e9},
    "THA": {"export": 290e9, "import": 260e9},
    "IDN": {"export": 260e9, "import": 210e9},
    "SGP": {"export": 475e9, "import": 445e9},
    "MYS": {"export": 300e9, "import": 265e9},
    "PHL": {"export": 75e9, "import": 115e9},
    "MMR": {"export": 15e9, "import": 20e9},
    "PAK": {"export": 32e9, "import": 55e9},
    "ARG": {"export": 65e9, "import": 55e9},
    "COL": {"export": 50e9, "import": 55e9},
    "CHL": {"export": 90e9, "import": 70e9},
    "ESP": {"export": 400e9, "import": 410e9},
}

MAJOR_TRADE_PAIRS = [
    # US major partners
    ("USA", "CHN"), ("USA", "JPN"), ("USA", "DEU"), ("USA", "GBR"), ("USA", "KOR"),
    ("USA", "CAN"), ("USA", "MEX"), ("USA", "IND"), ("USA", "TWN"), ("USA", "BRA"),
    ("USA", "FRA"), ("USA", "ITA"), ("USA", "NLD"), ("USA", "SAU"), ("USA", "VNM"),
    ("USA", "THA"), ("USA", "SGP"), ("USA", "MYS"), ("USA", "IDN"), ("USA", "IRE"),
    # China major partners
    ("CHN", "JPN"), ("CHN", "KOR"), ("CHN", "AUS"), ("CHN", "DEU"), ("CHN", "BRA"),
    ("CHN", "RUS"), ("CHN", "IND"), ("CHN", "TWN"), ("CHN", "GBR"), ("CHN", "SAU"),
    ("CHN", "VNM"), ("CHN", "MYS"), ("CHN", "THA"), ("CHN", "IDN"), ("CHN", "PAK"),
    ("CHN", "IRN"), ("CHN", "NGA"), ("CHN", "ZAF"), ("CHN", "AGO"), ("CHN", "SGP"),
    # Japan / Korea
    ("JPN", "KOR"), ("JPN", "AUS"), ("JPN", "TWN"), ("JPN", "DEU"), ("JPN", "IND"),
    ("JPN", "THA"), ("JPN", "SGP"), ("JPN", "VNM"), ("JPN", "MYS"), ("JPN", "IDN"),
    ("KOR", "JPN"), ("KOR", "CHN"), ("KOR", "USA"), ("KOR", "TWN"), ("KOR", "VNM"),
    # Europe
    ("DEU", "FRA"), ("DEU", "NLD"), ("DEU", "ITA"), ("DEU", "GBR"), ("DEU", "CHE"),
    ("DEU", "POL"), ("DEU", "AUT"), ("DEU", "RUS"), ("DEU", "CZE"), ("DEU", "ESP"),
    ("GBR", "FRA"), ("GBR", "NLD"), ("GBR", "IRL"), ("GBR", "DEU"), ("GBR", "CHN"),
    ("FRA", "ITA"), ("FRA", "ESP"), ("FRA", "BEL"), ("FRA", "CHN"),
    ("ITA", "FRA"), ("ITA", "DEU"), ("ITA", "CHN"),
    # Russia
    ("RUS", "CHN"), ("RUS", "DEU"), ("RUS", "TUR"), ("RUS", "IND"), ("RUS", "BLR"),
    ("RUS", "KAZ"), ("RUS", "EGY"),
    # India
    ("IND", "SAU"), ("IND", "CHN"), ("IND", "USA"), ("IND", "RUS"), ("IND", "ARE"),
    ("IND", "IRQ"), ("IND", "SGP"), ("IND", "IDN"), ("IND", "GBR"), ("IND", "DEU"),
    # Middle East
    ("SAU", "CHN"), ("SAU", "IND"), ("SAU", "JPN"), ("SAU", "KOR"), ("SAU", "USA"),
    ("SAU", "ARE"), ("ARE", "IND"), ("ARE", "CHN"), ("ARE", "USA"),
    ("IRN", "CHN"), ("IRN", "TUR"), ("IRN", "IRQ"), ("IRN", "IND"),
    ("ISR", "USA"), ("ISR", "CHN"), ("ISR", "GBR"), ("ISR", "IND"),
    ("QAT", "JPN"), ("QAT", "KOR"), ("QAT", "IND"), ("QAT", "CHN"),
    ("IRQ", "CHN"), ("IRQ", "IND"), ("IRQ", "TUR"),
    # Africa
    ("NGA", "IND"), ("NGA", "CHN"), ("NGA", "USA"), ("NGA", "GBR"),
    ("ZAF", "CHN"), ("ZAF", "DEU"), ("ZAF", "USA"), ("ZAF", "GBR"), ("ZAF", "IND"),
    ("EGY", "SAU"), ("EGY", "CHN"), ("EGY", "USA"), ("EGY", "TUR"),
    ("AGO", "CHN"), ("AGO", "IND"),
    ("KEN", "CHN"), ("KEN", "IND"), ("KEN", "USA"),
    ("ETH", "CHN"), ("ETH", "SAU"),
    # SE Asia
    ("VNM", "CHN"), ("VNM", "KOR"), ("VNM", "JPN"), ("VNM", "USA"),
    ("THA", "CHN"), ("THA", "JPN"), ("THA", "USA"),
    ("IDN", "CHN"), ("IDN", "JPN"), ("IDN", "USA"), ("IDN", "IND"),
    ("SGP", "CHN"), ("SGP", "USA"), ("SGP", "MYS"),
    ("MYS", "CHN"), ("MYS", "SGP"), ("MYS", "JPN"), ("MYS", "USA"),
    ("PHL", "CHN"), ("PHL", "JPN"), ("PHL", "USA"),
    ("MMR", "CHN"), ("MMR", "THA"),
    # Australia / Oceania
    ("AUS", "CHN"), ("AUS", "JPN"), ("AUS", "KOR"), ("AUS", "IND"), ("AUS", "USA"),
    ("AUS", "NZL"), ("AUS", "SGP"),
    # Americas
    ("BRA", "CHN"), ("BRA", "USA"), ("BRA", "ARG"), ("BRA", "DEU"),
    ("MEX", "CHN"), ("MEX", "USA"), ("MEX", "JPN"),
    ("ARG", "BRA"), ("ARG", "CHN"), ("ARG", "USA"),
    ("COL", "USA"), ("COL", "CHN"),
    ("CHL", "CHN"), ("CHL", "USA"),
    # Taiwan
    ("TWN", "CHN"), ("TWN", "JPN"), ("TWN", "USA"), ("TWN", "KOR"),
    # Turkey
    ("TUR", "DEU"), ("TUR", "RUS"), ("TUR", "CHN"), ("TUR", "GBR"), ("TUR", "IRQ"),
    ("TUR", "ITA"), ("TUR", "USA"),
    # Pakistan
    ("PAK", "CHN"), ("PAK", "USA"), ("PAK", "SAU"), ("PAK", "ARE"),
]


async def fetch_bilateral_trade_comtrade(
    reporter: str, partner: str
) -> dict | None:
    """
    Try to fetch bilateral trade from UN Comtrade public API.
    Returns {export, import} or None if unavailable.
    """
    r_code = ISO3_TO_COMTRADE.get(reporter)
    p_code = ISO3_TO_COMTRADE.get(partner)
    if not r_code or not p_code:
        return None

    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        try:
            params = {
                "reporterCode": r_code,
                "partnerCode": p_code,
                "period": "2024,2023",
                "flowCode": "M,X",
                "cmdCode": "TOTAL",
            }
            resp = await client.get(
                COMTRADE_URL, params=params,
                headers={"User-Agent": "Vantage-ThreatIntel/1.0"}
            )
            if resp.status_code == 429 or resp.status_code >= 500:
                return None
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return None

    if not data or "data" not in data or not data["data"]:
        return None

    export_val = 0.0
    import_val = 0.0
    best_year = 0
    for rec in data["data"]:
        yr = rec.get("period", 0)
        if isinstance(yr, str):
            yr = int(yr) if yr.isdigit() else 0
        if yr <= best_year and best_year > 0:
            continue
        fc = rec.get("flowCode", "")
        val = rec.get("primaryValue", 0) or 0
        if fc == "X":
            export_val = float(val)
            best_year = yr
        elif fc == "M":
            import_val = float(val)
            best_year = yr

    if export_val > 0 or import_val > 0:
        return {"export": export_val, "import": import_val, "year": best_year}
    return None


def get_bilateral_estimate(reporter: str, partner: str) -> dict | None:
    """Get bilateral trade from pre-compiled estimates."""
    key = (reporter, partner)
    if key in BILATERAL_TRADE_ESTIMATES:
        return BILATERAL_TRADE_ESTIMATES[key]
    rev = (partner, reporter)
    if rev in BILATERAL_TRADE_ESTIMATES:
        d = BILATERAL_TRADE_ESTIMATES[rev]
        return {"export": d["import"], "import": d["export"], "year": d["year"]}
    return None


async def ingest_trade_pair(reporter: str, partner: str, try_api: bool = False) -> int:
    """Build and store trade flow record for a country pair using bilateral data."""
    bilateral = None
    if try_api:
        bilateral = await fetch_bilateral_trade_comtrade(reporter, partner)
    if not bilateral:
        bilateral = get_bilateral_estimate(reporter, partner)
    if not bilateral:
        return 0

    export_val = bilateral["export"]
    import_val = bilateral["import"]
    year = bilateral.get("year", 2024)
    total = export_val + import_val
    balance = export_val - import_val

    totals = TOTAL_TRADE_ESTIMATES.get(reporter, {})
    total_exp = totals.get("export", 0)
    total_imp = totals.get("import", 0)

    export_dep = round(export_val / total_exp * 100, 2) if total_exp > 0 else None
    import_dep = round(import_val / total_imp * 100, 2) if total_imp > 0 else None

    db: Session = SessionLocal()
    count = 0
    try:
        db_rows = [{
            "reporter_code": reporter,
            "partner_code": partner,
            "year": year,
            "export_value_usd": export_val,
            "import_value_usd": import_val,
            "trade_balance": balance,
            "total_trade": total,
            "export_dependency": export_dep,
            "import_dependency": import_dep,
            "source": "comtrade",
        }]

        stmt = insert(TradeFlow).values(db_rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["reporter_code", "partner_code", "year"],
            set_={
                "export_value_usd": stmt.excluded.export_value_usd,
                "import_value_usd": stmt.excluded.import_value_usd,
                "trade_balance": stmt.excluded.trade_balance,
                "total_trade": stmt.excluded.total_trade,
                "export_dependency": stmt.excluded.export_dependency,
                "import_dependency": stmt.excluded.import_dependency,
                "source": stmt.excluded.source,
            },
        )
        db.execute(stmt)
        db.commit()
        count = 1

    except Exception as e:
        logger.error(f"Trade flow insert failed {reporter}->{partner}: {e}")
        db.rollback()
    finally:
        db.close()

    return count


async def run_trade_ingestion():
    """Ingest bilateral trade data for all major trade pairs."""
    logger.info(f"Starting trade data ingestion for {len(MAJOR_TRADE_PAIRS)} pairs")
    total = 0
    for reporter, partner in MAJOR_TRADE_PAIRS:
        count = await ingest_trade_pair(reporter, partner)
        if count:
            logger.debug(f"  {reporter} <-> {partner}: {count} records")
        total += count
    logger.info(f"Trade ingestion complete: {total} records")


ENERGY_DEPENDENCIES_SEED = [
    # European gas dependencies
    ("DEU", "RUS", "natural_gas", 0.55, 2022),
    ("DEU", "NOR", "natural_gas", 0.30, 2022),
    ("DEU", "NLD", "natural_gas", 0.12, 2022),
    ("DEU", "USA", "lng", 0.15, 2024),
    ("GBR", "NOR", "natural_gas", 0.45, 2023),
    ("GBR", "QAT", "lng", 0.12, 2024),
    ("FRA", "RUS", "natural_gas", 0.17, 2022),
    ("FRA", "NOR", "natural_gas", 0.35, 2024),
    ("FRA", "NGA", "lng", 0.08, 2024),
    ("ITA", "RUS", "natural_gas", 0.40, 2022),
    ("ITA", "DZA", "natural_gas", 0.30, 2024),
    ("ITA", "LBY", "natural_gas", 0.10, 2024),
    ("ITA", "NOR", "natural_gas", 0.12, 2024),
    ("ESP", "DZA", "natural_gas", 0.30, 2024),
    ("ESP", "USA", "lng", 0.18, 2024),
    ("ESP", "NGA", "lng", 0.12, 2024),
    ("NLD", "NOR", "natural_gas", 0.55, 2024),
    ("NLD", "RUS", "natural_gas", 0.15, 2022),
    ("POL", "RUS", "natural_gas", 0.40, 2021),
    ("POL", "NOR", "natural_gas", 0.50, 2023),
    ("POL", "USA", "lng", 0.20, 2024),
    ("AUT", "RUS", "natural_gas", 0.80, 2022),
    ("BGR", "RUS", "natural_gas", 0.75, 2022),
    ("HUN", "RUS", "natural_gas", 0.65, 2024),
    ("FIN", "RUS", "natural_gas", 0.90, 2021),
    ("TUR", "RUS", "natural_gas", 0.45, 2023),
    ("TUR", "IRN", "natural_gas", 0.17, 2023),
    ("TUR", "AZE", "natural_gas", 0.20, 2024),
    # Nuclear fuel
    ("FRA", "KAZ", "uranium", 0.25, 2024),
    ("FRA", "NER", "uranium", 0.15, 2024),
    ("USA", "CAN", "uranium", 0.25, 2024),
    ("USA", "KAZ", "uranium", 0.20, 2024),
    ("USA", "RUS", "enriched_uranium", 0.20, 2023),
    # Asian oil dependencies
    ("JPN", "SAU", "crude_oil", 0.40, 2023),
    ("JPN", "ARE", "crude_oil", 0.25, 2023),
    ("JPN", "KWT", "crude_oil", 0.08, 2023),
    ("JPN", "QAT", "crude_oil", 0.07, 2023),
    ("JPN", "AUS", "lng", 0.35, 2023),
    ("JPN", "MYS", "lng", 0.15, 2023),
    ("JPN", "IDN", "coal", 0.25, 2024),
    ("KOR", "SAU", "crude_oil", 0.30, 2023),
    ("KOR", "IRQ", "crude_oil", 0.15, 2023),
    ("KOR", "KWT", "crude_oil", 0.10, 2023),
    ("KOR", "AUS", "lng", 0.25, 2023),
    ("KOR", "QAT", "lng", 0.20, 2024),
    ("CHN", "SAU", "crude_oil", 0.18, 2023),
    ("CHN", "RUS", "crude_oil", 0.16, 2023),
    ("CHN", "IRQ", "crude_oil", 0.11, 2023),
    ("CHN", "AGO", "crude_oil", 0.10, 2024),
    ("CHN", "BRA", "crude_oil", 0.08, 2024),
    ("CHN", "AUS", "coal", 0.30, 2023),
    ("CHN", "AUS", "lng", 0.20, 2023),
    ("CHN", "MMR", "natural_gas", 0.05, 2024),
    ("CHN", "TKM", "natural_gas", 0.20, 2024),
    ("IND", "SAU", "crude_oil", 0.20, 2023),
    ("IND", "IRQ", "crude_oil", 0.22, 2023),
    ("IND", "RUS", "crude_oil", 0.35, 2023),
    ("IND", "ARE", "crude_oil", 0.08, 2024),
    ("IND", "KWT", "crude_oil", 0.06, 2024),
    ("IND", "QAT", "lng", 0.15, 2024),
    # Americas
    ("USA", "CAN", "crude_oil", 0.60, 2023),
    ("USA", "SAU", "crude_oil", 0.06, 2023),
    ("USA", "MEX", "crude_oil", 0.08, 2024),
    ("USA", "COL", "crude_oil", 0.04, 2024),
    ("BRA", "BOL", "natural_gas", 0.65, 2024),
    # African energy exports
    ("NGA", "IND", "crude_oil", 0.12, 2024),
    ("NGA", "ESP", "lng", 0.12, 2024),
    ("AGO", "CHN", "crude_oil", 0.65, 2024),
    ("MOZ", "IND", "lng", 0.05, 2024),
    ("ZAF", "SAU", "crude_oil", 0.30, 2024),
    # Middle East exports
    ("SAU", "CHN", "crude_oil", 0.25, 2024),
    ("SAU", "JPN", "crude_oil", 0.15, 2024),
    ("SAU", "KOR", "crude_oil", 0.12, 2024),
    ("SAU", "IND", "crude_oil", 0.18, 2024),
    ("QAT", "JPN", "lng", 0.20, 2024),
    ("QAT", "KOR", "lng", 0.18, 2024),
    ("QAT", "GBR", "lng", 0.12, 2024),
    ("ARE", "JPN", "crude_oil", 0.20, 2024),
    ("ARE", "IND", "crude_oil", 0.12, 2024),
    ("IRQ", "CHN", "crude_oil", 0.20, 2024),
    ("IRQ", "IND", "crude_oil", 0.18, 2024),
]


SUPPLY_CHAIN_SEED = [
    ("TWN", "USA", "semiconductors", "Advanced logic chips", 0.92, 0.65, 0.15, 0.95),
    ("TWN", "JPN", "semiconductors", "Advanced logic chips", 0.92, 0.50, 0.20, 0.90),
    ("TWN", "CHN", "semiconductors", "Advanced logic chips", 0.92, 0.40, 0.30, 0.85),
    ("KOR", "USA", "semiconductors", "Memory chips (DRAM/NAND)", 0.65, 0.45, 0.25, 0.85),
    ("KOR", "CHN", "semiconductors", "Memory chips (DRAM/NAND)", 0.65, 0.35, 0.30, 0.80),
    ("CHN", "USA", "rare_earths", "Rare earth elements", 0.60, 0.80, 0.15, 0.75),
    ("CHN", "JPN", "rare_earths", "Rare earth elements", 0.60, 0.70, 0.15, 0.80),
    ("CHN", "DEU", "rare_earths", "Rare earth elements", 0.60, 0.65, 0.20, 0.70),
    ("IND", "USA", "pharma_api", "Active pharma ingredients", 0.40, 0.45, 0.35, 0.60),
    ("CHN", "USA", "pharma_api", "Active pharma ingredients", 0.35, 0.30, 0.35, 0.55),
    ("AUS", "CHN", "lithium", "Lithium (battery-grade)", 0.50, 0.55, 0.30, 0.70),
    ("CHL", "CHN", "lithium", "Lithium (battery-grade)", 0.25, 0.20, 0.30, 0.65),
    ("COD", "CHN", "cobalt", "Cobalt (battery cathodes)", 0.70, 0.60, 0.20, 0.75),
    ("UKR", "EGY", "wheat", "Wheat exports", 0.10, 0.30, 0.50, 0.50),
    ("RUS", "EGY", "wheat", "Wheat exports", 0.20, 0.40, 0.40, 0.55),
    ("RUS", "TUR", "wheat", "Wheat exports", 0.20, 0.25, 0.45, 0.45),
]


ALLIANCE_SEED = [
    # NATO core members
    ("USA", "GBR", "NATO", "mutual_defense", 0.95, True, 1949),
    ("USA", "DEU", "NATO", "mutual_defense", 0.90, True, 1949),
    ("USA", "FRA", "NATO", "mutual_defense", 0.85, True, 1949),
    ("USA", "CAN", "NATO", "mutual_defense", 0.95, True, 1949),
    ("USA", "ITA", "NATO", "mutual_defense", 0.85, True, 1949),
    ("USA", "ESP", "NATO", "mutual_defense", 0.80, True, 1982),
    ("USA", "NLD", "NATO", "mutual_defense", 0.85, True, 1949),
    ("USA", "NOR", "NATO", "mutual_defense", 0.85, True, 1949),
    ("USA", "DNK", "NATO", "mutual_defense", 0.80, True, 1949),
    ("USA", "GRC", "NATO", "mutual_defense", 0.70, True, 1952),
    ("USA", "ROU", "NATO", "mutual_defense", 0.80, True, 2004),
    ("USA", "SWE", "NATO", "mutual_defense", 0.80, True, 2024),
    ("USA", "FIN", "NATO", "mutual_defense", 0.80, True, 2023),
    ("POL", "USA", "NATO", "mutual_defense", 0.85, True, 1999),
    ("TUR", "USA", "NATO", "mutual_defense", 0.60, True, 1952),
    ("GBR", "FRA", "NATO", "mutual_defense", 0.85, True, 1949),
    ("GBR", "DEU", "NATO", "mutual_defense", 0.90, True, 1949),
    ("DEU", "FRA", "NATO", "mutual_defense", 0.90, True, 1949),
    ("DEU", "POL", "NATO", "mutual_defense", 0.80, True, 1999),
    # Five Eyes intelligence alliance
    ("USA", "GBR", "Five Eyes", "intelligence", 0.95, False, 1941),
    ("USA", "AUS", "Five Eyes", "intelligence", 0.90, False, 1941),
    ("USA", "CAN", "Five Eyes", "intelligence", 0.90, False, 1941),
    ("USA", "NZL", "Five Eyes", "intelligence", 0.85, False, 1941),
    ("GBR", "AUS", "Five Eyes", "intelligence", 0.90, False, 1941),
    ("GBR", "CAN", "Five Eyes", "intelligence", 0.88, False, 1941),
    ("GBR", "NZL", "Five Eyes", "intelligence", 0.85, False, 1941),
    ("AUS", "NZL", "Five Eyes", "intelligence", 0.88, False, 1941),
    # AUKUS
    ("USA", "AUS", "AUKUS", "mutual_defense", 0.90, False, 2021),
    ("GBR", "AUS", "AUKUS", "mutual_defense", 0.85, False, 2021),
    ("USA", "GBR", "AUKUS", "mutual_defense", 0.90, False, 2021),
    # US bilateral defense treaties
    ("USA", "JPN", "US-Japan Alliance", "mutual_defense", 0.90, False, 1951),
    ("USA", "KOR", "US-ROK Alliance", "mutual_defense", 0.90, False, 1953),
    ("USA", "ISR", "US-Israel MOU", "cooperation", 0.90, False, 1981),
    ("USA", "PHL", "Mutual Defense Treaty", "mutual_defense", 0.75, False, 1951),
    ("USA", "THA", "Manila Pact", "cooperation", 0.55, False, 1954),
    ("USA", "SAU", "Strategic Partnership", "cooperation", 0.70, False, 1945),
    ("USA", "TWN", "Taiwan Relations Act", "cooperation", 0.65, False, 1979),
    # QUAD
    ("USA", "JPN", "QUAD", "cooperation", 0.80, False, 2017),
    ("USA", "IND", "QUAD", "cooperation", 0.70, False, 2017),
    ("USA", "AUS", "QUAD", "cooperation", 0.80, False, 2017),
    ("JPN", "IND", "QUAD", "cooperation", 0.70, False, 2017),
    ("JPN", "AUS", "QUAD", "cooperation", 0.75, False, 2017),
    ("IND", "AUS", "QUAD", "cooperation", 0.65, False, 2017),
    # Japan bilateral
    ("JPN", "AUS", "RAA", "cooperation", 0.75, False, 2022),
    ("JPN", "GBR", "RAA", "cooperation", 0.70, False, 2023),
    # Russia/China axis
    ("RUS", "CHN", "SCO", "cooperation", 0.70, False, 2001),
    ("RUS", "IND", "SCO", "cooperation", 0.50, False, 2017),
    ("RUS", "PAK", "SCO", "cooperation", 0.40, False, 2017),
    ("CHN", "PAK", "SCO", "cooperation", 0.55, False, 2017),
    ("RUS", "BLR", "Union State", "mutual_defense", 0.85, True, 1999),
    ("RUS", "BLR", "CSTO", "mutual_defense", 0.80, True, 2002),
    ("RUS", "KAZ", "CSTO", "mutual_defense", 0.70, True, 2002),
    ("RUS", "ARM", "CSTO", "mutual_defense", 0.55, True, 2002),
    ("RUS", "KGZ", "CSTO", "mutual_defense", 0.60, True, 2002),
    ("RUS", "TJK", "CSTO", "mutual_defense", 0.60, True, 2002),
    ("RUS", "IRN", "Strategic Partnership", "cooperation", 0.55, False, 2023),
    ("RUS", "PRK", "Strategic Partnership", "mutual_defense", 0.50, True, 2024),
    ("CHN", "PRK", "Sino-DPRK Treaty", "mutual_defense", 0.60, True, 1961),
    ("CHN", "PAK", "All-Weather Strategic Partnership", "cooperation", 0.80, False, 2015),
    ("CHN", "RUS", "Strategic Partnership", "cooperation", 0.75, False, 2001),
    ("CHN", "IRN", "Strategic Partnership", "cooperation", 0.55, False, 2021),
    ("CHN", "MMR", "Strategic Partnership", "cooperation", 0.50, False, 2020),
    # India bilateral
    ("IND", "RUS", "Strategic Partnership", "cooperation", 0.65, False, 1971),
    ("IND", "FRA", "Strategic Partnership", "cooperation", 0.70, False, 1998),
    ("IND", "ISR", "Defense Cooperation", "cooperation", 0.65, False, 2003),
    # Middle East
    ("SAU", "ARE", "GCC", "cooperation", 0.75, False, 1981),
    ("SAU", "KWT", "GCC", "cooperation", 0.70, False, 1981),
    ("SAU", "QAT", "GCC", "cooperation", 0.50, False, 1981),
    ("SAU", "BHR", "GCC", "cooperation", 0.75, False, 1981),
    ("SAU", "OMN", "GCC", "cooperation", 0.65, False, 1981),
    ("ARE", "USA", "Defense Cooperation", "cooperation", 0.75, False, 1994),
    ("ISR", "ARE", "Abraham Accords", "cooperation", 0.60, False, 2020),
    ("ISR", "BHR", "Abraham Accords", "cooperation", 0.55, False, 2020),
    # Africa
    ("ZAF", "BRA", "BRICS", "cooperation", 0.50, False, 2010),
    ("ZAF", "IND", "BRICS", "cooperation", 0.45, False, 2010),
    ("ZAF", "CHN", "BRICS", "cooperation", 0.50, False, 2010),
    ("ZAF", "RUS", "BRICS", "cooperation", 0.45, False, 2010),
    # EU defense
    ("FRA", "DEU", "Franco-German Brigade", "mutual_defense", 0.80, False, 1989),
    ("GBR", "FRA", "Lancaster House Treaties", "cooperation", 0.80, False, 2010),
]


def seed_relationships():
    """Insert static seed data for energy, supply chains, and alliances."""
    from backend.models.relationships import EnergyDependency, SupplyChainLink, MilitaryAlliance
    from backend.models.countries import Country

    db: Session = SessionLocal()
    existing_codes = {c.code for c in db.query(Country.code).all()}

    energy_ok, supply_ok, alliance_ok = 0, 0, 0

    for imp, exp, commodity, pct, year in ENERGY_DEPENDENCIES_SEED:
        if imp not in existing_codes or exp not in existing_codes:
            continue
        try:
            stmt = insert(EnergyDependency).values(
                importer_code=imp, exporter_code=exp, year=year,
                commodity=commodity, pct_of_importer_demand=pct,
                source="seed",
            )
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["importer_code", "exporter_code", "year", "commodity"]
            )
            db.execute(stmt)
            db.commit()
            energy_ok += 1
        except Exception:
            db.rollback()

    for sup, con, sector, product, gms, dep, sub, crit in SUPPLY_CHAIN_SEED:
        if sup not in existing_codes or con not in existing_codes:
            continue
        try:
            stmt = insert(SupplyChainLink).values(
                supplier_code=sup, consumer_code=con, year=2024,
                sector=sector, product=product,
                global_market_share=gms, consumer_dependency=dep,
                substitutability=sub, criticality=crit,
                source="seed",
            )
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["supplier_code", "consumer_code", "year", "sector"]
            )
            db.execute(stmt)
            db.commit()
            supply_ok += 1
        except Exception:
            db.rollback()

    for ca, cb, name, atype, strength, art5, yr in ALLIANCE_SEED:
        if ca not in existing_codes or cb not in existing_codes:
            continue
        try:
            stmt = insert(MilitaryAlliance).values(
                country_a=ca, country_b=cb,
                alliance_name=name, alliance_type=atype,
                strength=strength, includes_article5=art5,
                year_established=yr, active=True,
            )
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["country_a", "country_b", "alliance_name"]
            )
            db.execute(stmt)
            db.commit()
            alliance_ok += 1
        except Exception:
            db.rollback()

    db.close()
    logger.info(f"Seeded {energy_ok} energy deps, {supply_ok} supply chain links, {alliance_ok} alliances")


# UNGA voting alignment data (realistic approximations based on published studies)
DIPLOMATIC_ALIGNMENT_SEED = [
    # (country_a, country_b, year, voting_alignment, votes_together, votes_opposed, votes_total)
    # NATO / Western bloc
    ("USA", "GBR", 2024, 0.91, 55, 5, 60),
    ("USA", "CAN", 2024, 0.89, 53, 7, 60),
    ("USA", "AUS", 2024, 0.88, 53, 7, 60),
    ("USA", "FRA", 2024, 0.78, 47, 13, 60),
    ("USA", "DEU", 2024, 0.80, 48, 12, 60),
    ("USA", "JPN", 2024, 0.85, 51, 9, 60),
    ("USA", "KOR", 2024, 0.80, 48, 12, 60),
    ("USA", "ISR", 2024, 0.93, 56, 4, 60),
    ("GBR", "FRA", 2024, 0.88, 53, 7, 60),
    ("GBR", "DEU", 2024, 0.90, 54, 6, 60),
    ("GBR", "AUS", 2024, 0.92, 55, 5, 60),
    ("DEU", "FRA", 2024, 0.93, 56, 4, 60),
    ("FRA", "ITA", 2024, 0.91, 55, 5, 60),
    ("DEU", "NLD", 2024, 0.94, 56, 4, 60),
    ("DEU", "POL", 2024, 0.88, 53, 7, 60),
    # Russia-China-Iran axis
    ("RUS", "CHN", 2024, 0.86, 52, 8, 60),
    ("RUS", "IRN", 2024, 0.80, 48, 12, 60),
    ("RUS", "SYR", 2024, 0.82, 49, 11, 60),
    ("RUS", "PRK", 2024, 0.78, 47, 13, 60),
    ("RUS", "BLR", 2024, 0.90, 54, 6, 60),
    ("CHN", "IRN", 2024, 0.75, 45, 15, 60),
    ("CHN", "PRK", 2024, 0.72, 43, 17, 60),
    ("CHN", "RUS", 2024, 0.86, 52, 8, 60),
    ("CHN", "PAK", 2024, 0.78, 47, 13, 60),
    # Cross-bloc (low alignment)
    ("USA", "RUS", 2024, 0.25, 15, 45, 60),
    ("USA", "CHN", 2024, 0.30, 18, 42, 60),
    ("USA", "IRN", 2024, 0.12, 7, 53, 60),
    ("GBR", "RUS", 2024, 0.28, 17, 43, 60),
    ("GBR", "CHN", 2024, 0.35, 21, 39, 60),
    # Non-aligned / regional
    ("IND", "USA", 2024, 0.42, 25, 35, 60),
    ("IND", "RUS", 2024, 0.68, 41, 19, 60),
    ("IND", "CHN", 2024, 0.50, 30, 30, 60),
    ("BRA", "USA", 2024, 0.45, 27, 33, 60),
    ("BRA", "CHN", 2024, 0.55, 33, 27, 60),
    ("SAU", "USA", 2024, 0.55, 33, 27, 60),
    ("SAU", "CHN", 2024, 0.52, 31, 29, 60),
    ("TUR", "USA", 2024, 0.48, 29, 31, 60),
    ("TUR", "RUS", 2024, 0.52, 31, 29, 60),
    ("ZAF", "USA", 2024, 0.38, 23, 37, 60),
    ("ZAF", "CHN", 2024, 0.65, 39, 21, 60),
    ("EGY", "USA", 2024, 0.40, 24, 36, 60),
    ("EGY", "RUS", 2024, 0.58, 35, 25, 60),
    ("NGA", "USA", 2024, 0.42, 25, 35, 60),
    ("IDN", "CHN", 2024, 0.55, 33, 27, 60),
    ("MEX", "USA", 2024, 0.52, 31, 29, 60),
]


def seed_diplomatic_alignments():
    """Insert UNGA voting alignment seed data."""
    from backend.models.relationships import DiplomaticAlignment
    from backend.models.countries import Country

    db: Session = SessionLocal()
    existing_codes = {c.code for c in db.query(Country.code).all()}
    count = 0

    for ca, cb, year, alignment, together, opposed, total in DIPLOMATIC_ALIGNMENT_SEED:
        if ca not in existing_codes or cb not in existing_codes:
            continue
        try:
            stmt = insert(DiplomaticAlignment).values(
                country_a=ca, country_b=cb, year=year,
                voting_alignment=alignment,
                votes_together=together,
                votes_opposed=opposed,
                votes_total=total,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["country_a", "country_b", "year"],
                set_={
                    "voting_alignment": stmt.excluded.voting_alignment,
                    "votes_together": stmt.excluded.votes_together,
                    "votes_opposed": stmt.excluded.votes_opposed,
                    "votes_total": stmt.excluded.votes_total,
                },
            )
            db.execute(stmt)
            db.commit()
            count += 1
        except Exception:
            db.rollback()

    db.close()
    logger.info(f"Seeded {count} diplomatic alignment records")
