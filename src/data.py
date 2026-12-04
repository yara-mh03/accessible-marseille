"""
data.py — Person A (Aylin)
Reads acceslibre.csv in chunks, filters Marseille postcodes (13001–13016),
maps raw columns to the standard schema, and saves data/marseille_places.csv.
Run:  python src/data.py
"""

import pandas as pd
from pathlib import Path

RAW_CSV = Path("data/raw/acceslibre.csv")
OUT_CSV = Path("data/marseille_places.csv")

COLUMN_MAP = {
    "id":                       "id",
    "name":                     "name",
    "activite":                 "activity",
    "postal_code":              "postcode",
    "longitude":                "lon",
    "latitude":                 "lat",
    "entree_plain_pied":        "step_free_entrance",
    "sanitaires_adaptes":       "adapted_toilets",
    "stationnement_pmr":        "adapted_parking",
    "accueil_audiodescription": "staff_trained",
}

ADDRESS_COLS = ["numero", "voie", "lieu_dit", "commune"]
MARSEILLE_POSTCODES = {str(p) for p in range(13001, 13017)}
CHUNK_SIZE = 50_000


def _build_address(chunk):
    parts = []
    for col in ADDRESS_COLS:
        parts.append(chunk[col].fillna("") if col in chunk.columns else pd.Series([""] * len(chunk), index=chunk.index))
    numero, voie, lieu_dit, commune = parts
    street = (numero.str.strip() + " " + voie.str.strip()).str.strip()
    street = street.where(voie.str.strip() != "", lieu_dit.str.strip())
    return (street + ", " + commune.str.strip()).str.strip(", ")


def _to_bool(series):
    mapping = {
        True: True, "True": True, "true": True, "oui": True, "Oui": True, "1": True,
        False: False, "False": False, "false": False, "non": False, "Non": False, "0": False,
    }
    return series.map(lambda v: mapping.get(v, None) if pd.notna(v) else None)


def _normalise_activity(series):
    import unicodedata
    def _clean(s):
        if not isinstance(s, str):
            return ""
        s = s.lower().strip()
        return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return series.map(_clean)


def build_marseille_csv(raw_path=RAW_CSV, out_path=OUT_CSV, chunk_size=CHUNK_SIZE):
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw data not found at {raw_path}.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    chunks = []

    for chunk in pd.read_csv(raw_path, chunksize=chunk_size, low_memory=False, dtype=str):
        chunk = chunk[chunk["postal_code"].isin(MARSEILLE_POSTCODES)]
        if chunk.empty:
            continue

        chunk["address"] = _build_address(chunk)
        present_map = {k: v for k, v in COLUMN_MAP.items() if k in chunk.columns}
        chunk = chunk[list(present_map.keys()) + ["address"]].rename(columns=present_map)

        for col in ["id", "name", "activity", "address", "postcode",
                    "lat", "lon", "step_free_entrance", "adapted_toilets",
                    "adapted_parking", "staff_trained"]:
            if col not in chunk.columns:
                chunk[col] = None

        for col in ["lat", "lon"]:
            chunk[col] = pd.to_numeric(chunk[col], errors="coerce")

        for col in ["step_free_entrance", "adapted_toilets", "adapted_parking", "staff_trained"]:
            chunk[col] = _to_bool(chunk[col])

        chunk["activity"] = _normalise_activity(chunk["activity"])
        chunk = chunk.dropna(subset=["lat", "lon"])
        chunks.append(chunk[["id", "name", "activity", "address", "postcode",
                              "lat", "lon", "step_free_entrance", "adapted_toilets",
                              "adapted_parking", "staff_trained"]])

    if not chunks:
        raise ValueError("No Marseille places found.")

    df = pd.concat(chunks, ignore_index=True).drop_duplicates(subset=["id"])
    df.to_csv(out_path, index=False)
    print(f"[data.py] Saved {len(df):,} Marseille places → {out_path}")
    print(df[["name", "activity", "postcode", "step_free_entrance", "adapted_toilets"]].head(10).to_string())
    return df


if __name__ == "__main__":
    build_marseille_csv()