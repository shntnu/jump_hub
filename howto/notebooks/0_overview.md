# Overview of Notebooks

Use the sidebar to find tutorials demonstrating the most common analyses, or open the Jupyter tutorials in Google Colab from the links below.
The image-display vignette is a native marimo notebook.
Run it from a local JUMP Hub checkout so its embedded dependencies are installed in a sandbox:

```bash
uv run marimo edit --sandbox scripts/14_display_perturbation_images.py
```

- [Retrieve JUMP profiles](https://colab.research.google.com/github/broadinstitute/jump_hub/blob/colab/colab/11_retrieve_profiles.ipynb)
- [Add metadata to profiles](https://colab.research.google.com/github/broadinstitute/jump_hub/blob/colab/colab/12_add_metadata.ipynb)
- [Calculate phenotypic activity](https://colab.research.google.com/github/broadinstitute/jump_hub/blob/colab/colab/13_calculate_activity.ipynb)
- [Display perturbation images](https://github.com/broadinstitute/jump_hub/blob/main/scripts/14_display_perturbation_images.py)
- [Explore perturbation clusters](https://colab.research.google.com/github/broadinstitute/jump_hub/blob/colab/colab/15_explore_distance_clusters.ipynb)
- [Query genes for more info](https://colab.research.google.com/github/broadinstitute/jump_hub/blob/colab/colab/16_query_genes_externally.ipynb)

You can also run these tutorials on [Terra](../../misc/terra_workspace.md), a cloud platform for biomedical research.

If you are running the analyses on your computer, we have published a package containing all dependencies, you need only install in your environment using `pip install jump_deps` (Python 3.10 or 3.11).
