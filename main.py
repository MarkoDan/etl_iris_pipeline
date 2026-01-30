from __future__ import annotations

from pathlib import Path

from src.extract import download_with_requests
from src.transform import transform, to_pandas
from src.load import save_transformed_csv, write_to_mysql, read_from_mysql
from src.visualize import plot_scatter, plot_histogram, plot_boxplots


def main() -> None:
    project_root = Path(__file__).resolve().parent

    input_dir = project_root / "Input_dir"
    output_dir = project_root / "Output_dir"
    plots_dir = project_root / "plots"

    # Pipeline choices (what we actually use in main.py)
    #
    # Download: requests
    # - Pure Python HTTP client, easy to control timeouts and stream in chunks.
    # - No shell involved, so no command injection risk.
    # Why not default to the others:
    # - python-wget is convenient, but its output-path behavior can be inconsistent across versions.
    # - curl via subprocess can be very robust, but it adds extra surface area if commands are built unsafely.
    #
    # Encryption: AES-GCM (set ENC_METHOD=AES_GCM)
    # - Gives confidentiality + integrity (tamper detection) in one step.
    # - AES-CBC does not provide integrity unless you add authentication (for example HMAC).
    # - Fernet is also authenticated and safe, but AES-GCM keeps the format explicit (nonce + ciphertext).

    csv_path = download_with_requests(input_dir=input_dir)

    #Transfort pyspark: filter to Iris-setosa
    spark_df = transform(csv_path)

    # Save transformed CSV (single file) to Output_dir, overwrite each run
    output_csv = save_transformed_csv(spark_df, csv_path, output_dir=output_dir)

    #Load to MySQL (overwrite table)
    pdf = to_pandas(spark_df)
    write_to_mysql(pdf)

    # Read back from MySQL for visualization
    df_db = read_from_mysql()

    p1 = plot_scatter(df_db, plot_dir=plots_dir)
    p2 = plot_histogram(df_db, plot_dir=plots_dir)
    p3 = plot_boxplots(df_db, plot_dir=plots_dir)

    print("Pipeline complete.")
    print("Download CSV: ", csv_path)
    print("Transformed CSV: ", output_csv)
    print("Plots saved:")
    print(" -", p1)
    print(" -", p2)
    print(" -", p3)

    # Stop spark to release resources
    try:
        spark_df.sparkSession.stop()
    except Exception:
        pass

if __name__ == "__main__":
    main()