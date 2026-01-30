# src/transform.py
from __future__ import annotations

from pathlib import Path

from pyspark.sql import SparkSession, DataFrame
from pyspark.sql import functions as F


def get_spark(app_name: str = "IrisETL") -> SparkSession:
    """
    SparkSession = entry point to Spark.
    local[*] = run locally using all CPU cores.
    """
    spark = (
        SparkSession.builder
        .appName(app_name)
        .master("local[*]")
        .getOrCreate()
    )
    return spark


def read_iris_csv(spark: SparkSession, csv_path: str | Path) -> DataFrame:
    """
    Read the iris CSV into a Spark DataFrame.

    header=True because we add the header in extract.py.
    inferSchema=True so numeric columns become doubles, not strings.
    """
    csv_path_str = str(Path(csv_path))  # convert Path -> str safely
    return (
        spark.read
        .option("header", True)
        .option("inferSchema", True)
        .csv(csv_path_str)
    )


def filter_setosa(df: DataFrame) -> DataFrame:
    """
    Keep only Iris-setosa rows.
    """
    return df.filter(F.col("species") == "Iris-setosa")


def transform(csv_path: str | Path) -> DataFrame:
    """
    Orchestrate transform step:
    read -> filter -> return filtered Spark DataFrame
    """
    spark = get_spark()
    df = read_iris_csv(spark, csv_path)
    return filter_setosa(df)


def to_pandas(df: DataFrame):
    """
    Convert Spark DataFrame to pandas DataFrame.
    Safe here because iris dataset is tiny.
    """
    return df.toPandas()


if __name__ == "__main__":
    df_setosa = transform("Input_dir/iris.csv")

    print("Schema:")
    df_setosa.printSchema()

    print("Row count:", df_setosa.count())
    print("Distinct species:")
    df_setosa.select("species").distinct().show()

    print("Sample rows:")
    df_setosa.show(5, truncate=False)
