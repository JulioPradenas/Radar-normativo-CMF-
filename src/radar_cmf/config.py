from pathlib import Path

CMF_BASE_URL = "https://www.cmfchile.cl"
CMF_LISTING_URL = f"{CMF_BASE_URL}/institucional/legislacion_normativa/normativa2.php?tiponorma={{tipo}}&hidden_mercado=%25"

BROWSER_HEADERS: dict[str, str] = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-CL,es;q=0.9",
}

REQUEST_DELAY_SECONDS = 2.0
RANDOM_SEED = 42
CONTENT_FROM_YEAR = 2020

# idNorma de LeyChile: Ley 21.521 (Fintec) y Decreto Ley 3.538 (ley orgánica de la CMF).
LEYES_BASE: dict[str, int] = {"ley_21521": 1187323, "dl_3538": 7168}

DATA_DIR = Path("data")

GCP_PROJECT = "keen-bazaar-495322-k5"
BQ_LOCATION = "US"
BQ_DATASET_RAW = "radar_cmf_raw"
BQ_DATASET_MARTS = "radar_cmf"
BQ_TABLE_EXPIRATION_SECONDS = 60 * 24 * 3600

TESSDATA_DIR = DATA_DIR / "tessdata"
OCR_CACHE_DIR = DATA_DIR / "ocr"
OCR_DPI = 200
