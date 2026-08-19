# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "jump-portrait @ git+https://github.com/broadinstitute/monorepo.git@ff9f46bd2beb5ed6dd93ff4eae337cb465a53a20#subdirectory=libs/jump_portrait",
#     "marimo>=0.23.0,<0.24.0",
#     "matplotlib>=3.8.2,<4.0.0",
#     "numpy>=2.1.2",
#     "pyarrow>=15.0.0",
# ]
# ///

import marimo

__generated_with = "0.23.16"
app = marimo.App(width="medium")

with app.setup:
    import importlib
    import importlib.metadata as package_metadata
    import json
    import math
    import subprocess
    import sys
    from contextlib import chdir
    from pathlib import Path
    from tempfile import TemporaryDirectory

    JUMP_PORTRAIT_COMMIT = "ff9f46bd2beb5ed6dd93ff4eae337cb465a53a20"
    JUMP_PORTRAIT_DEPENDENCY = (
        "jump-portrait @ git+https://github.com/broadinstitute/monorepo.git@"
        f"{JUMP_PORTRAIT_COMMIT}#subdirectory=libs/jump_portrait"
    )

    def installed_jump_portrait_commit() -> str | None:
        """Return the installed VCS commit recorded by Python package metadata."""
        try:
            distribution = package_metadata.distribution("jump-portrait")
        except package_metadata.PackageNotFoundError:
            return None
        direct_url_text = distribution.read_text("direct_url.json")
        if direct_url_text is None:
            return None
        direct_url = json.loads(direct_url_text)
        commit = direct_url.get("vcs_info", {}).get("commit_id")
        return str(commit) if commit is not None else None

    if installed_jump_portrait_commit() != JUMP_PORTRAIT_COMMIT:
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--python",
                sys.executable,
                "--reinstall-package",
                "jump-portrait",
                JUMP_PORTRAIT_DEPENDENCY,
            ],
            check=True,
        )
        importlib.invalidate_caches()

    import jump_portrait
    import marimo as mo
    import matplotlib.colors as mpl
    import numpy as np
    import pyarrow as pa
    from jump_portrait.fetch import get_item_location_metadata
    from matplotlib import pyplot as plt

    JUMP_PORTRAIT_VERSION = package_metadata.version("jump-portrait")
    JUMP_PORTRAIT_FILE = str(jump_portrait.__file__)
    REQUIRED_JUMP_PORTRAIT_EXPORTS = (
        "CHANNELS",
        "RequestTrace",
        "UnsupportedTIFFLayoutError",
        "get_jump_image_site",
    )
    missing_jump_portrait_exports = tuple(
        name
        for name in REQUIRED_JUMP_PORTRAIT_EXPORTS
        if getattr(jump_portrait, name, None) is None
    )
    if missing_jump_portrait_exports:
        missing = ", ".join(missing_jump_portrait_exports)
        raise RuntimeError(f"jump-portrait is missing required exports: {missing}")

    CHANNEL_COLORS = {
        "AGP": "#FF7F00",
        "DNA": "#0000FF",
        "ER": "#00FF00",
        "Mito": "#FF0000",
        "RNA": "#FFFF00",
    }
    LOCATION_FIELDS = ("Source", "Batch", "Plate", "Well", "Site")


@app.function
def metadata_records(metadata: pa.Table) -> list[dict[str, object]]:
    """Return plain records while preserving the metadata table's row order."""
    return metadata.to_pylist()


@app.function
def location_label(row: dict[str, object]) -> str:
    """Build one readable, stable label for a site-level metadata row."""
    return " | ".join(str(row[f"Metadata_{field}"]) for field in LOCATION_FIELDS)


@app.function
def location_options(records: list[dict[str, object]]) -> dict[str, int]:
    """Map unique display labels to their row indices."""
    options: dict[str, int] = {}
    for index, row in enumerate(records):
        label = location_label(row)
        if label in options:
            label = f"{label} | row {index + 1}"
        options[label] = index
    return options


@app.function
def channel_urls(row: dict[str, object]) -> list[dict[str, str]]:
    """Return the original TIFF URL for each displayed channel."""
    return [
        {"channel": channel, "original TIFF": str(row[f"URL_Orig{channel}"])}
        for channel in CHANNEL_COLORS
    ]


@app.function
def open_virtual_site(
    row: dict[str, object],
    *,
    trace: object | None = None,
    loader: object | None = None,
    working_directory: str | Path | None = None,
) -> object:
    """Open one metadata row through jump_portrait's public lazy loader."""
    if loader is None:
        from jump_portrait import get_jump_image_site

        loader = get_jump_image_site

    source, batch, plate, well, site = (
        row[f"Metadata_{field}"] for field in LOCATION_FIELDS
    )
    arguments = (str(source), str(batch), str(plate), str(well))
    keywords = {"site": int(site), "trace": trace}
    if working_directory is None:
        return loader(*arguments, **keywords)
    with chdir(working_directory):
        return loader(*arguments, **keywords)


@app.function
def create_request_trace(factory: object | None = None) -> object:
    """Construct jump_portrait's public request trace without eager importing."""
    if factory is None:
        from jump_portrait import RequestTrace

        factory = RequestTrace
    return factory()


@app.function
def local_tiff_paths(directory: str | Path) -> tuple[str, ...]:
    """List TIFF paths in the controlled loader audit directory."""
    root = Path(directory)
    return tuple(
        sorted(
            str(path.relative_to(root))
            for path in root.rglob("*")
            if path.is_file() and path.suffix.lower() in {".tif", ".tiff"}
        )
    )


@app.function
def request_trace_snapshot(trace: object) -> dict[str, object]:
    """Snapshot public request-trace counters before the trace is cleared."""
    methods = tuple(str(request.method) for request in trace.requests)
    return {
        "requests": int(trace.total_requests),
        "requested_bytes": int(trace.total_bytes),
        "methods": methods,
        "full_gets": methods.count("get"),
    }


@app.function
def request_trace_value(snapshot: dict[str, object]) -> str:
    """Format a compact range-request summary without claiming wire bytes."""
    methods = tuple(str(method) for method in snapshot["methods"])
    method_summary = ", ".join(sorted(set(methods))) or "none"
    return (
        f"requests={int(snapshot['requests'])}, "
        f"requested={format_bytes(int(snapshot['requested_bytes']))}, "
        f"methods={method_summary}, full-object get={int(snapshot['full_gets'])}"
    )


@app.function
def virtual_site_error(row: dict[str, object], error: Exception) -> str:
    """Explain a loader failure while naming the selected source and cause."""
    source = row["Metadata_Source"]
    return (
        f"Could not open source `{source}` through the public VirtualiZarr "
        f"loader. {type(error).__name__}: {error}"
    )


@app.function
def format_bytes(value: int | None) -> str:
    """Format a byte count without implying unavailable evidence."""
    if value is None:
        return "Not reported by the loader"
    if value < 1024:
        return f"{value} B"
    units = ("KiB", "MiB", "GiB", "TiB")
    scaled = float(value)
    for unit in units:
        scaled /= 1024
        if scaled < 1024 or unit == units[-1]:
            return f"{scaled:.2f} {unit}"
    raise AssertionError("unreachable")


@app.function
def logical_nbytes(array: object) -> int:
    """Calculate logical array size from its public shape and dtype."""
    shape = tuple(int(length) for length in array.shape)
    return math.prod(shape) * np.dtype(array.dtype).itemsize


@app.function
def spatial_shape(array: object) -> tuple[int, int]:
    """Validate the loader's labeled array contract and return height and width."""
    dimensions = tuple(str(dimension) for dimension in array.dims)
    if dimensions != ("channel", "y", "x"):
        raise ValueError(
            "Expected virtual site dimensions ('channel', 'y', 'x'); "
            f"received {dimensions}"
        )
    return int(array.sizes["y"]), int(array.sizes["x"])


@app.function
def materialize_selection(
    array: object,
    y_bounds: tuple[int, int] | list[int],
    x_bounds: tuple[int, int] | list[int],
    *,
    working_directory: str | Path | None = None,
) -> object:
    """Compute only the requested spatial window across all five channels."""
    y_start, y_stop = (int(value) for value in y_bounds)
    x_start, x_stop = (int(value) for value in x_bounds)
    if y_start >= y_stop or x_start >= x_stop:
        raise ValueError("Pixel ranges must have positive width and height")
    selection = array.isel(
        y=slice(y_start, y_stop),
        x=slice(x_start, x_stop),
    )
    if working_directory is None:
        return selection.compute()
    with chdir(working_directory):
        return selection.compute()


@app.function
def evidence_rows(
    virtual_site: object,
    pixels: object,
    y_bounds: tuple[int, int] | list[int],
    x_bounds: tuple[int, int] | list[int],
    construction_trace: dict[str, object],
    trace: object,
    tiff_paths_before: tuple[str, ...],
    tiff_paths_after: tuple[str, ...],
) -> list[dict[str, str]]:
    """Summarize public loader evidence without inspecting its internals."""
    attributes = dict(getattr(virtual_site, "attrs", {}))
    selected_trace = request_trace_snapshot(trace)
    created_tiffs = tuple(sorted(set(tiff_paths_after) - set(tiff_paths_before)))
    return [
        {
            "evidence": "logical array",
            "value": (
                f"shape={tuple(virtual_site.shape)}, dtype={virtual_site.dtype}, "
                f"size={format_bytes(int(virtual_site.nbytes))}"
            ),
        },
        {
            "evidence": "virtual references",
            "value": (
                f"count={attributes.get('virtual_reference_count', 'Not reported')}, "
                f"size={format_bytes(attributes.get('virtual_reference_bytes'))}"
            ),
        },
        {
            "evidence": "selected read",
            "value": (
                f"channel=all, y={tuple(y_bounds)}, x={tuple(x_bounds)}, "
                f"shape={tuple(pixels.shape)}, "
                f"materialized={format_bytes(int(pixels.nbytes))}"
            ),
        },
        {
            "evidence": "virtual construction requests",
            "value": request_trace_value(construction_trace),
        },
        {
            "evidence": "selected pixel requests",
            "value": request_trace_value(selected_trace),
        },
        {
            "evidence": "local TIFF copies",
            "value": (
                f"before={len(tiff_paths_before)}, after={len(tiff_paths_after)}, "
                f"created={len(created_tiffs)}"
            ),
        },
    ]


@app.function
def render_channels(
    pixels: object,
    label: str,
    intensity_percentile: float = 99.5,
) -> object:
    """Render the five labeled channels using notebook 14's presentation."""
    channels = [str(value) for value in pixels.coords["channel"].values]
    missing = [channel for channel in CHANNEL_COLORS if channel not in channels]
    if missing:
        raise ValueError(f"Missing channel(s): {', '.join(missing)}")

    figure, axes = plt.subplots(2, 3, figsize=(7.8, 5.2))
    flat_axes = axes.ravel()
    for axis, (channel, color) in zip(flat_axes, CHANNEL_COLORS.items(), strict=False):
        image = np.asarray(pixels.sel(channel=channel))
        upper = float(np.percentile(image, intensity_percentile))
        if upper <= 0:
            upper = 1.0
        cmap = mpl.LinearSegmentedColormap.from_list(
            channel,
            ("#000000", color),
        )
        axis.imshow(image, vmin=0, vmax=upper, cmap=cmap)
        axis.axis("off")
        axis.text(
            0.05,
            0.95,
            channel,
            horizontalalignment="left",
            verticalalignment="top",
            fontsize=18,
            color="black",
            bbox={
                "facecolor": "white",
                "alpha": 0.8,
                "edgecolor": "none",
                "boxstyle": "round,pad=0.3",
            },
            transform=axis.transAxes,
        )

    flat_axes[-1].text(
        0.5,
        0.5,
        label,
        horizontalalignment="center",
        verticalalignment="center",
        fontsize=20,
        color="black",
        transform=flat_axes[-1].transAxes,
    )
    flat_axes[-1].axis("off")
    figure.tight_layout()
    return figure


@app.cell(hide_code=True)
def _():
    mo.md(r"""
    # Display perturbation images

    Find a gene or compound, choose one returned site, and inspect its five
    original Cell Painting channels.

    The image array is opened lazily through VirtualiZarr. The evidence panel
    reports what was virtualized and what pixel region was read; the workflow
    does not create local TIFF copies.

    [Run the interactive notebook in Molab](https://molab.marimo.io/github/broadinstitute/jump_hub/blob/main/scripts/14_display_perturbation_images.py).
    """)
    return


@app.cell(hide_code=True)
def _():
    query_form = (
        mo.md(
            """
            **Find a perturbation**

            Query type: {input_column}

            Identifier: {item_name}
            """
        )
        .batch(
            input_column=mo.ui.dropdown(
                options={
                    "Gene or InChIKey": "standard_key",
                    "JCP2022 ID": "JCP2022",
                },
                value="Gene or InChIKey",
                label="",
            ),
            item_name=mo.ui.text(
                value="RAB30",
                placeholder="RAB30 or JCP2022_011844",
                label="",
                full_width=True,
            ),
        )
        .form(submit_button_label="Find images")
    )
    mo.vstack(
        [
            query_form,
            mo.md(
                "To try the verified Source_8 path, choose **JCP2022 ID** and "
                "query `JCP2022_085227`."
            ),
        ]
    )
    return (query_form,)


@app.cell(hide_code=True)
def _(query_form):
    mo.stop(
        query_form.value is None,
        mo.callout(
            mo.md("Submit a gene, InChIKey, or JCP2022 ID to find image sites."),
            kind="info",
        ),
    )
    item_name = query_form.value["item_name"].strip()
    mo.stop(
        not item_name,
        mo.callout(mo.md("Enter an identifier before searching."), kind="warn"),
    )
    metadata = get_item_location_metadata(
        item_name,
        input_column=query_form.value["input_column"],
    )
    records = metadata_records(metadata)
    mo.stop(
        not records,
        mo.callout(
            mo.md(f"No image sites were returned for `{item_name}`."),
            kind="warn",
        ),
    )
    return item_name, metadata, records


@app.cell(hide_code=True)
def _(records):
    options = location_options(records)
    first_label = next(iter(options))
    location_form = (
        mo.md(
            """
            **Choose a source, batch, plate, well, and site**

            {location}
            """
        )
        .batch(
            location=mo.ui.dropdown(
                options=options,
                value=first_label,
                searchable=True,
                label="",
                full_width=True,
            )
        )
        .form(submit_button_label="Open virtual site")
    )
    mo.vstack(
        [
            mo.md(f"Found **{len(records):,}** site-level image records."),
            location_form,
        ]
    )
    return (location_form,)


@app.cell(hide_code=True)
def _(location_form, records):
    mo.stop(
        location_form.value is None,
        mo.callout(mo.md("Choose a site to continue."), kind="info"),
    )
    selected_row = records[int(location_form.value["location"])]
    mo.vstack(
        [
            mo.md("### Selected original images"),
            mo.ui.table(channel_urls(selected_row), pagination=False),
        ]
    )
    return (selected_row,)


@app.cell(hide_code=True)
def _(selected_row):
    audit_workspace = TemporaryDirectory(prefix="jump-portrait-audit-")
    audit_directory = audit_workspace.name
    tiff_paths_before = local_tiff_paths(audit_directory)
    trace = create_request_trace()
    virtual_site = None
    load_error = None
    try:
        virtual_site = open_virtual_site(
            selected_row,
            trace=trace,
            working_directory=audit_directory,
        )
    except Exception as error:  # noqa: BLE001 - display loader failures in the UI
        load_error = virtual_site_error(selected_row, error)

    mo.stop(
        load_error is not None,
        mo.callout(
            mo.md(
                f"{load_error}\n\n"
                "This vignette does not fall back to downloading complete TIFFs."
            ),
            kind="danger",
        ),
    )

    mo.callout(
        mo.md(
            "The five-channel site is open as a lazy labeled array. Pixel data "
            "for the selected window is materialized only in the next step. "
            "The lazy loader requires Python 3.11 or newer."
        ),
        kind="success",
    )
    construction_trace = request_trace_snapshot(trace)
    trace.clear()
    return (
        audit_directory,
        audit_workspace,
        construction_trace,
        tiff_paths_before,
        trace,
        virtual_site,
    )


@app.cell(hide_code=True)
def _(item_name, selected_row, virtual_site):
    source, batch, plate, well, site = [
        selected_row[f"Metadata_{field}"] for field in LOCATION_FIELDS
    ]
    display_label = f"{item_name}\n\nplate:\n{plate}\nwell: {well}\nsite: {site}"
    height, width = spatial_shape(virtual_site)
    y_range = mo.ui.range_slider(
        start=0,
        stop=height,
        step=1,
        value=[0, min(512, height)],
        label="Pixel rows",
        show_value=True,
        full_width=True,
    )
    x_range = mo.ui.range_slider(
        start=0,
        stop=width,
        step=1,
        value=[0, min(512, width)],
        label="Pixel columns",
        show_value=True,
        full_width=True,
    )
    intensity_percentile = mo.ui.slider(
        start=90.0,
        stop=100.0,
        step=0.1,
        value=99.5,
        label="Intensity percentile",
        show_value=True,
        full_width=True,
    )
    image_controls = mo.vstack(
        [
            y_range,
            x_range,
            intensity_percentile,
        ],
    )
    mo.vstack(
        [
            mo.md(f"### {source} / {batch} / {plate} / {well} / site {site}"),
            mo.md(
                "Choose the pixel window to materialize. The default reads a "
                "512 x 512 corner crop or the full axis when it is smaller."
            ),
            image_controls,
        ]
    )
    return display_label, intensity_percentile, x_range, y_range


@app.cell(hide_code=True)
def _(
    audit_directory,
    audit_workspace,
    display_label,
    intensity_percentile,
    trace,
    virtual_site,
    x_range,
    y_range,
):
    audit_workspace
    trace.clear()
    pixels = materialize_selection(
        virtual_site,
        y_range.value,
        x_range.value,
        working_directory=audit_directory,
    )
    tiff_paths_after = local_tiff_paths(audit_directory)
    figure = render_channels(
        pixels,
        display_label,
        intensity_percentile=intensity_percentile.value,
    )
    figure
    return pixels, tiff_paths_after


@app.cell(hide_code=True)
def _(
    construction_trace,
    pixels,
    selected_row,
    tiff_paths_after,
    tiff_paths_before,
    trace,
    virtual_site,
    x_range,
    y_range,
):
    evidence = evidence_rows(
        virtual_site,
        pixels,
        y_range.value,
        x_range.value,
        construction_trace,
        trace,
        tiff_paths_before,
        tiff_paths_after,
    )
    mo.vstack(
        [
            mo.md("## What was read"),
            mo.ui.table(evidence, pagination=False),
            mo.accordion(
                {
                    "Original TIFF URLs": mo.ui.table(
                        channel_urls(selected_row),
                        pagination=False,
                    )
                }
            ),
        ]
    )
    return


if __name__ == "__main__":
    app.run()
