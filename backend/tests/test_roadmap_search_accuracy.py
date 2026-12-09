from pathlib import Path

from backend.app.services.drive_roadmap_index import DriveRoadmapIndexService, IndexedDriveFile
from backend.app.services.roadmap_catalog import RoadmapCatalogService
from backend.app.api.routes.roadmaps import _contains_direct_materials


MANIFEST_PATH = Path(__file__).resolve().parents[1] / "app" / "data" / "roadmaps_manifest.json"


def _file(name: str, parent_path: str) -> IndexedDriveFile:
    return IndexedDriveFile(
        id="file-id",
        name=name,
        mime_type="application/pdf",
        path=f"{parent_path} / {name}",
        parent_path=parent_path,
        view_url="https://example.com/view",
        preview_url="https://example.com/preview",
        download_url="https://example.com/download",
        size_label="PDF",
    )


def test_catalog_does_not_reduce_python_dsa_to_python_only() -> None:
    service = RoadmapCatalogService(MANIFEST_PATH)

    assert service.match_scope("python DSA") is None
    assert service.match_scope("python roadmap").id == "python-roadmap"
    assert service.match_scope("DSA roadmap").id == "dsa-roadmap"


def test_catalog_recognizes_common_role_and_technology_typos() -> None:
    service = RoadmapCatalogService(MANIFEST_PATH)

    assert service.match_scope("forntend developer").id == "software-development-roadmap"
    assert service.match_scope("phyton roadmap").id == "python-roadmap"


def test_folder_only_manifest_result_is_not_available_material() -> None:
    service = RoadmapCatalogService(MANIFEST_PATH)

    python_result = service.search("python roadmap")
    assert python_result.matched is True
    assert _contains_direct_materials(python_result.result) is False


def test_data_analyst_manifest_exposes_verified_pdf_materials() -> None:
    service = RoadmapCatalogService(MANIFEST_PATH)

    result = service.search("data analyst roadmap")
    assert result.matched is True
    assert _contains_direct_materials(result.result) is True
    assert len(result.result.files) == 12
    assert all(file.id and file.preview_url and file.download_url for file in result.result.files)


def test_drive_match_requires_every_requested_topic() -> None:
    service = DriveRoadmapIndexService.__new__(DriveRoadmapIndexService)
    python_file = _file("Python basics.pdf", "Python Developer")
    python_dsa_file = _file("Python arrays.pdf", "DSA / Python")
    query_tokens = {"python", "dsa"}

    assert service._score_file(python_file, "python dsa", query_tokens) == 0
    assert service._score_file(python_dsa_file, "python dsa", query_tokens) > 0
