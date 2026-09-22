import json
from importlib.resources import files

from midna.names import normalize
from midna.resolve import KNOWN, SAME_NAME, STDLIB, Resolution, resolve


def test_stdlib() -> None:
    assert resolve("json") == Resolution("json", [], STDLIB)
    assert resolve("os.path") == Resolution("os", [], STDLIB)


def test_known_mismatch() -> None:
    assert resolve("sklearn") == Resolution("sklearn", ["scikit-learn"], KNOWN)
    assert resolve("PIL.Image").packages == ["pillow"]
    assert resolve("cv2").packages[0] == "opencv-python"


def test_unknown_module_assumes_same_name() -> None:
    assert resolve("requests") == Resolution(
        "requests", ["requests"], SAME_NAME
    )
    assert resolve("Flask_Cors").packages == ["flask-cors"]


def test_import_map_is_well_formed() -> None:
    data = files("midna").joinpath("data/import_names.json").read_text("utf-8")
    mapping = json.loads(data)
    assert list(mapping) == sorted(mapping)
    for module, packages in mapping.items():
        assert module.isidentifier(), module
        assert packages, module
        # An entry only belongs here if the names actually differ.
        assert normalize(module) not in map(normalize, packages), module
