# Iris ETL Pipeline (Part 1 + Part 2)

This project builds a small ETL pipeline on the Iris dataset:

- Extract: download `iris.csv`
- Transform: filter to `Iris-setosa` using PySpark
- Load: save output CSV and store the result in MySQL
- Visualize: create scatter, histogram, and boxplots

Part 2 extends the project by encrypting the transformed data at rest:
- The transformed CSV is saved encrypted
- The MySQL table stores encrypted rows
- Data is decrypted only when reading back for plotting

## Project structure

```text
etl_iris_pipeline/
├─ main.py
├─ .env                # not committed
├─ .env.example
├─ requirements.txt
├─ Input_dir/
├─ Output_dir/
├─ plots/
└─ src/
   ├─ __init__.py
   ├─ extract.py
   ├─ transform.py
   ├─ load.py
   ├─ visualize.py
   └─ security.py
