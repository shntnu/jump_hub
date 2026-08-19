from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import matplotlib
import numpy as np
import pyarrow as pa
import pytest

matplotlib.use("Agg")

NOTEBOOK_PATH = (
    Path(__file__).resolve().parents[1] / "scripts/14_display_perturbation_images.py"
)
PROJECT_PATH = Path(__file__).resolve().parents[1] / "pyproject.toml"
JUMP_PORTRAIT_PIN = (
    "jump-portrait @ git+https://github.com/broadinstitute/monorepo.git@"
    "7427e1db9ac77e3eb89232c7ba7063bc6a6a23af"
    "#subdirectory=libs/jump_portrait"
)


def load_notebook():
    spec = importlib.util.spec_from_file_location(
        "display_perturbation_images", NOTEBOOK_PATH
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def notebook():
    return load_notebook()


@pytest.fixture
def metadata_rows() -> list[dict[str, object]]:
    base = {
        "Metadata_Source": "source_8",
        "Metadata_Batch": "J4",
        "Metadata_Plate": "A1166132",
        "Metadata_Well": "B21",
        "Metadata_Site": 1,
    }
    rows = []
    for index in range(2):
        row = dict(base)
        row.update(
            {
                f"URL_Orig{channel}": f"s3://bucket/{index}/{channel}.tif"
                for channel in ("AGP", "DNA", "ER", "Mito", "RNA")
            }
        )
        rows.append(row)
    return rows


class FakePixels:
    def __init__(self, values: np.ndarray, channels: tuple[str, ...]) -> None:
        self.values = values
        self.coords = {"channel": SimpleNamespace(values=np.asarray(channels))}

    def sel(self, *, channel: str) -> np.ndarray:
        channels = tuple(str(value) for value in self.coords["channel"].values)
        return self.values[channels.index(channel)]


class FakeLazySite:
    dims = ("channel", "y", "x")

    def __init__(self, values: np.ndarray) -> None:
        self.values = values
        self.shape = values.shape
        self.dtype = values.dtype
        self.nbytes = values.nbytes
        self.sizes = {
            "channel": values.shape[0],
            "y": values.shape[1],
            "x": values.shape[2],
        }
        self.selection: dict[str, slice] | None = None
        self.computed = False
        self.attrs: dict[str, object] = {}

    def isel(self, **selection: slice):
        selected = FakeLazySite(self.values[:, selection["y"], selection["x"]])
        selected.selection = selection
        return selected

    def compute(self):
        self.computed = True
        return self


def test_jump_portrait_uses_same_exact_public_pin_in_project_and_notebook() -> None:
    project_source = PROJECT_PATH.read_text()
    notebook_source = NOTEBOOK_PATH.read_text()

    assert f'    "{JUMP_PORTRAIT_PIN}",' in project_source
    assert f'#     "{JUMP_PORTRAIT_PIN}",' in notebook_source
    assert "file://" not in JUMP_PORTRAIT_PIN


def test_metadata_records_preserve_order(notebook, metadata_rows) -> None:
    table = pa.Table.from_pylist(metadata_rows)
    assert notebook.metadata_records(table) == metadata_rows


def test_location_options_are_deterministic_and_unique(notebook, metadata_rows) -> None:
    options = notebook.location_options(metadata_rows)
    labels = list(options)

    assert options[labels[0]] == 0
    assert options[labels[1]] == 1
    assert labels[0] == "source_8 | J4 | A1166132 | B21 | 1"
    assert labels[1].endswith("| row 2")


def test_channel_urls_preserve_notebook_order(notebook, metadata_rows) -> None:
    urls = notebook.channel_urls(metadata_rows[0])

    assert [row["channel"] for row in urls] == ["AGP", "DNA", "ER", "Mito", "RNA"]
    assert urls[0]["original TIFF"] == "s3://bucket/0/AGP.tif"


def test_index_identity_rows_identify_mirror_and_checksum_boundary(notebook) -> None:
    identity = {row["property"]: row["value"] for row in notebook.index_identity_rows()}

    assert identity["immutable mirror"] == (
        "https://d3dw4c1b79pj57.cloudfront.net/19373370/jump_index.parquet/content"
    )
    assert identity["source record"] == "Zenodo 19373370"
    assert identity["expected object"] == "145,197,890 bytes"
    assert identity["content identity"] == (
        "sha256:f45ea1a5de091e43caf35358370abf843bd2be47b2810283fd76db472b5acc6a"
    )
    assert "do not verify the full-object SHA-256" in identity["checksum boundary"]


def test_open_virtual_site_uses_public_lazy_loader(notebook, metadata_rows) -> None:
    calls = []
    expected = object()

    def fake_loader(source, batch, plate, well, *, site, trace):
        calls.append((source, batch, plate, well, site, trace))
        return expected

    trace = object()
    actual = notebook.open_virtual_site(
        metadata_rows[0],
        trace=trace,
        loader=fake_loader,
    )

    assert actual is expected
    assert calls == [("source_8", "J4", "A1166132", "B21", 1, trace)]


def test_create_request_trace_uses_injected_public_factory(notebook) -> None:
    expected = object()

    assert notebook.create_request_trace(lambda: expected) is expected


def test_local_tiff_paths_audits_only_tiff_files(notebook, tmp_path) -> None:
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "one.tif").touch()
    (tmp_path / "two.TIFF").touch()
    (tmp_path / "ignored.txt").touch()

    assert notebook.local_tiff_paths(tmp_path) == ("nested/one.tif", "two.TIFF")


def test_request_trace_snapshot_reports_requested_ranges(notebook) -> None:
    trace = SimpleNamespace(
        requests=[
            SimpleNamespace(method="get_range"),
            SimpleNamespace(method="get_ranges"),
        ],
        total_requests=2,
        total_bytes=81920,
    )

    snapshot = notebook.request_trace_snapshot(trace)

    assert snapshot == {
        "requests": 2,
        "requested_bytes": 81920,
        "methods": ("get_range", "get_ranges"),
        "full_gets": 0,
    }
    assert notebook.request_trace_value(snapshot) == (
        "requests=2, requested=80.00 KiB, methods=get_range, get_ranges, "
        "full-object get=0"
    )


def test_virtual_site_failure_names_source_and_cause(notebook, metadata_rows) -> None:
    def unsupported_loader(*args, **kwargs):
        raise ValueError("unsupported TIFF layout: planar configuration 2")

    with pytest.raises(ValueError, match="unsupported TIFF layout"):
        notebook.open_virtual_site(metadata_rows[0], loader=unsupported_loader)

    message = notebook.virtual_site_error(
        metadata_rows[0],
        ValueError("unsupported TIFF layout: planar configuration 2"),
    )
    assert "source_8" in message
    assert "ValueError: unsupported TIFF layout: planar configuration 2" in message


def test_byte_evidence_is_explicit(notebook) -> None:
    array = SimpleNamespace(shape=(5, 1080, 1080), dtype=np.dtype("uint16"))

    assert notebook.logical_nbytes(array) == 11_664_000
    assert notebook.format_bytes(None) == "Not reported by the loader"
    assert notebook.format_bytes(1024) == "1.00 KiB"


def test_materialize_selection_computes_only_requested_window(notebook) -> None:
    site = FakeLazySite(np.arange(5 * 10 * 12).reshape(5, 10, 12))

    selected = notebook.materialize_selection(site, (2, 7), (3, 11))

    assert selected.shape == (5, 5, 8)
    assert selected.selection == {"y": slice(2, 7), "x": slice(3, 11)}
    assert selected.computed
    assert not site.computed


def test_spatial_shape_rejects_unsupported_dimensions(notebook) -> None:
    supported = FakeLazySite(np.ones((5, 8, 9), dtype=np.uint16))
    unsupported = SimpleNamespace(dims=("y", "x"), sizes={"y": 8, "x": 9})

    assert notebook.spatial_shape(supported) == (8, 9)
    with pytest.raises(ValueError, match="Expected virtual site dimensions"):
        notebook.spatial_shape(unsupported)


def test_evidence_rows_use_public_loader_attributes(notebook) -> None:
    site = FakeLazySite(np.ones((5, 10, 12), dtype=np.uint16))
    site.attrs = {
        "virtual_reference_count": 5,
        "virtual_reference_bytes": 2048,
    }
    trace = SimpleNamespace(
        requests=[
            SimpleNamespace(method="get_range"),
            SimpleNamespace(method="get_ranges"),
        ],
        total_requests=2,
        total_bytes=1024,
    )
    pixels = notebook.materialize_selection(site, (2, 7), (3, 11))

    evidence = {
        row["evidence"]: row["value"]
        for row in notebook.evidence_rows(
            site,
            pixels,
            (2, 7),
            (3, 11),
            {
                "requests": 3,
                "requested_bytes": 4096,
                "methods": ("get_range",),
                "full_gets": 0,
            },
            trace,
            (),
            (),
        )
    }

    assert evidence["logical array"].endswith("size=1.17 KiB")
    assert evidence["virtual references"] == "count=5, size=2.00 KiB"
    assert "y=(2, 7), x=(3, 11), shape=(5, 5, 8)" in evidence["selected read"]
    assert evidence["virtual construction requests"] == (
        "requests=3, requested=4.00 KiB, methods=get_range, full-object get=0"
    )
    assert evidence["selected pixel requests"] == (
        "requests=2, requested=1.00 KiB, methods=get_range, get_ranges, "
        "full-object get=0"
    )
    assert evidence["local TIFF copies"] == "before=0, after=0, created=0"


def test_render_channels_preserves_colors_scaling_and_label(notebook) -> None:
    channels = ("AGP", "DNA", "ER", "Mito", "RNA")
    values = np.arange(5 * 4 * 4, dtype=np.uint16).reshape(5, 4, 4)
    pixels = FakePixels(values, channels)

    figure = notebook.render_channels(pixels, "RAB30", 99.5)
    axes = figure.axes

    assert len(axes) == 6
    assert [axis.texts[0].get_text() for axis in axes[:5]] == list(channels)
    assert axes[-1].texts[0].get_text() == "RAB30"
    for index, axis in enumerate(axes[:5]):
        assert axis.images[0].get_clim() == pytest.approx(
            (0.0, float(np.percentile(values[index], 99.5)))
        )

    matplotlib.pyplot.close(figure)


def test_render_channels_rejects_missing_channel(notebook) -> None:
    pixels = FakePixels(
        np.ones((4, 2, 2), dtype=np.uint16),
        ("AGP", "DNA", "ER", "Mito"),
    )

    with pytest.raises(ValueError, match="Missing channel.*RNA"):
        notebook.render_channels(pixels, "incomplete")
