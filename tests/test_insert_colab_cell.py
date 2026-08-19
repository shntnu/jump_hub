from pathlib import Path

from tools.insert_colab_cell import colab_notebooks


def test_colab_notebooks_excludes_native_marimo_notebook(tmp_path: Path) -> None:
    names = [
        "11_retrieve_profiles.ipynb",
        "14_display_perturbation_images.ipynb",
        "15_explore_distance_clusters.ipynb",
    ]
    for name in names:
        (tmp_path / name).touch()

    assert [path.name for path in colab_notebooks(tmp_path)] == [
        "11_retrieve_profiles.ipynb",
        "15_explore_distance_clusters.ipynb",
    ]
