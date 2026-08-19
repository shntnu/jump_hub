#!/usr/bin/env bash
# Script that converts python scripts into notebooks, runs and publishes them to a website using Quarto and
# generates Colab copies of the Jupytext tutorials with a '!pip install jump_deps' cell.
# Native marimo notebook 14 is run locally rather than copied to Colab.

set -euo pipefail

if [[ $# -gt 1 || ( $# -eq 1 && "$1" != "--export-only" ) ]]; then
	echo "usage: $0 [--export-only]" >&2
	exit 2
fi

marimo_notebook="scripts/14_display_perturbation_images.py"
marimo check "$marimo_notebook"
pytest -q tests

for script in scripts/*.py; do
	if [[ "$script" != "$marimo_notebook" ]]; then
		name=$(basename "${script%.py}")
		jupytext --to qmd "$script" -o "howto/notebooks/$name.qmd"
	fi
done

marimo export ipynb "$marimo_notebook" \
	-o howto/notebooks/14_display_perturbation_images.ipynb \
	--sort=top-down

jupytext --to qmd reference/00_gene_index.py

if [[ "${1:-}" == "--export-only" ]]; then
	exit 0
fi

git config --global user.email quarto-github-actions-publish@example.com
git config --global user.name Quarto_GHA_Runner
QUARTO_PYTHON=$(command -v python)
export QUARTO_PYTHON
quarto publish gh-pages
echo "Generating colab files"
git status
git restore --source gh-pages -- "howto/notebooks/*.ipynb"
ls howto
python tools/insert_colab_cell.py
ls colab
git add colab/*
git commit -m "add colab files"
git push --force origin main:colab
