from __future__ import annotations

from pathlib import Path
import matplotlib.pyplot as plt
import pandas as pd


def ensure_plot_dir(plot_dir: str | Path = "plots") -> Path:
    """
    Creates a folder where we save generated plots.
    This is more reliable than plt.show() on WSL setups.
    """

    p = Path(plot_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p

def plot_scatter(df: pd.DataFrame, plot_dir: str | Path = "plots", show: bool = False) -> Path:
    """
    Scatter plot:
    x = sepal_length
    y = petal_length
    """
    out_dir = ensure_plot_dir(plot_dir)
    out_path = out_dir / "scatter_sepal_length_vs_petal_length.png"

    plt.figure()
    plt.scatter(df["sepal_length"], df["petal_length"])
    plt.xlabel("sepal_length")
    plt.ylabel("petal_length")
    plt.title("Sepal length vs Petal length (Iris-setosa)")
    plt.tight_layout()
    plt.savefig(out_path)

    if show:
        plt.show()
    
    plt.close()
    return out_path

def plot_histogram(df: pd.DataFrame, bins: int = 10, plot_dir: str | Path = "plots", show: bool = False) -> Path:
    """
    Histogram:
    column = petal_width
    around 10 bins (default)
    """
    out_dir = ensure_plot_dir(plot_dir)
    out_path = out_dir / "hist_petal_width.png"

    plt.figure()
    plt.hist(df["petal_width"], bins=bins)
    plt.xlabel("petal_width")
    plt.ylabel("count")
    plt.title("Distribution of petal_width (Iris-setosa)")
    plt.tight_layout()
    plt.savefig(out_path)

    if show:
        plt.show()

    plt.close()
    return out_path


def plot_boxplots(df: pd.DataFrame, plot_dir: str | Path = "plots", show: bool = False) -> Path:
    """
    Boxplots:
    2x2 layout for the four numeric columns.
    """
    out_dir = ensure_plot_dir(plot_dir)
    out_path = out_dir / "boxplots_4_features.png"

    cols = ["sepal_length", "sepal_width", "petal_length", "petal_width"]

    fig, axes = plt.subplots(2, 2, figsize=(10, 6))
    axes = axes.ravel()

    for ax, col in zip(axes, cols):
        ax.boxplot(df[col].dropna())
        ax.set_title(col)
        ax.set_ylabel(col)

    fig.suptitle("Boxplots of Iris-setosa features")
    fig.tight_layout()
    fig.savefig(out_path)

    if show:
        plt.show()

    plt.close(fig)
    return out_path


if __name__ == "__main__":
    # Test visualization using data FROM MySQL (important requirement)
    from load import read_from_mysql

    df = read_from_mysql()

    p1 = plot_scatter(df)
    p2 = plot_histogram(df)
    p3 = plot_boxplots(df)

    print("Saved plots:")
    print(" -", p1)
    print(" -", p2)
    print(" -", p3)