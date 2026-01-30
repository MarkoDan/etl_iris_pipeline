from __future__ import annotations

import os
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from src.security import encrypt_row, decrypt_row, ENC_COL_META, ENC_COL_BLOB

load_dotenv()

def _env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing env var: {name} (check your .env file)")
    return value

def ensure_output_dir(output_dir: str | Path = "Output_dir") -> Path:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    return out

def server_engine():
    """
    Connects to MySQL server WITHOUT selecting a database.
    We use this to CREATE DATABASE if missing.
    """

    host = _env("DB_HOST")
    port = _env("DB_PORT")
    user = _env("DB_USER")
    password = _env("DB_PASSWORD")

    url = f"mysql+mysqlconnector://{user}:{password}@{host}:{port}/"
    return create_engine(url, pool_pre_ping=True)


def ensure_database_exists() -> None:
    db_name = _env("DB_NAME")
    eng = server_engine()

    with eng.connect() as conn:
        conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{db_name}`"))
        conn.commit()

def db_engine():
    """
    Connects directly to the project database.
    """
    host = _env("DB_HOST")
    port = _env("DB_PORT")
    user = _env("DB_USER")
    password = _env("DB_PASSWORD")
    db_name = _env("DB_NAME")

    url = f"mysql+mysqlconnector://{user}:{password}@{host}:{port}/{db_name}"
    return create_engine(url, pool_pre_ping=True)


def test_db() -> None:
    ensure_database_exists()
    eng = db_engine()

    with eng.connect() as conn:
        v = conn.execute(text("SELECT 1")).scalar_one()
        print("DB ok:", v)


def save_transformed_csv(spark_df, original_csv_path: str | Path, output_dir: str | Path = "Output_dir") -> Path:
    """
    Part 2: Save encrypted transformed data to Output_dir/transformed_<original>.csv.
    The file remains a CSV, but the content is encrypted (meta_b64 + blob_b64).
    """
    out_dir = ensure_output_dir(output_dir)

    original_name = Path(original_csv_path).name              # iris.csv
    out_name = f"transformed_{original_name}"                 # transformed_iris.csv
    out_path = out_dir / out_name

    pdf = spark_df.toPandas()                                 # dataset is tiny, safe
    enc_df = encrypt_pandas_df(pdf)                     # overwrite file each run

    enc_df.to_csv(out_path, index=False)
    return out_path


def write_to_mysql(pdf: pd.DataFrame, table_name: str | None = None) -> None:
    """
    Store encrypted data in MySQL (overwrite each run).
    """
    ensure_database_exists()
    eng = db_engine()

    if table_name is None:
        table_name = _env("DB_TABLE")
    
    enc_df = encrypt_pandas_df(pdf)
    enc_df.to_sql(table_name, con=eng, if_exists="replace", index=False)



def read_from_mysql(table_name: str | None = None) -> pd.DataFrame:
    """
    Read encrypted rows from MySQL and decrypt them before plotting.
    """
    ensure_database_exists()
    eng = db_engine()

    if table_name is None:
        table_name = _env("DB_TABLE")

    query = f"SELECT `{ENC_COL_META}`, `{ENC_COL_BLOB}` FROM `{table_name}`"
    enc_df = pd.read_sql(query, con=eng)

    plain_rows = []
    for _, r in enc_df.iterrows():
        row_dict = decrypt_row(str(r[ENC_COL_META]), str(r[ENC_COL_BLOB]))
        plain_rows.append(row_dict)
    
    plain_df = pd.DataFrame(plain_rows)

    # Ensure numeric columns are numeric (safe for plotting)
    for c in ["sepal_length", "sepal_width", "petal_length", "petal_width"]:
        plain_df[c] = plain_df[c].astype(float)

    return plain_df 


def encrypt_pandas_df(pdf: pd.DataFrame) -> pd.DataFrame:
    """
    Takes normal iris dataframe and returns encrypted dataframe with two columns:
    meta_b64 and blob_b64.
    """

    encrypted_rows = []
    for _, r in pdf.iterrows():
        row_dict = r.to_dict()
        meta_b64, blob_b64 = encrypt_row(row_dict)
        encrypted_rows.append({ENC_COL_META: meta_b64, ENC_COL_BLOB: blob_b64})
    
    return pd.DataFrame(encrypted_rows)


if __name__ == "__main__":
    # Quick DB sanity
    test_db()

    # Local import here to avoid circular imports while developing
    from transform import transform

    spark_df = transform("Input_dir/iris.csv")

    out_path = save_transformed_csv(spark_df, "Input_dir/iris.csv")
    print("Saved transformed CSV to:", out_path)

    pdf = spark_df.toPandas()
    write_to_mysql(pdf)
    print("Wrote data to MySQL table:", _env("DB_TABLE"))

    back = read_from_mysql()
    print("Read back rows from MySQL:", len(back))
    print(back.head())


