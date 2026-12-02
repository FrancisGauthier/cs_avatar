import json
from pathlib import Path

from pydantic import ValidationError

from cs_avatar.rooms.schemas import PresetCatalog

CATALOG_PATH = Path(__file__).resolve().parent / "data" / "room_avatar_presets.json"
PUBLIC_ASSET_ROOT = Path(__file__).resolve().parents[1] / "frontend" / "public"


class PresetCatalogError(Exception):
    pass


def _validate_asset_files(catalog: PresetCatalog, asset_root: Path) -> None:
    resolved_root = asset_root.resolve()
    for preset in catalog.presets:
        for role in preset.roles:
            relative_path = role.image.removeprefix("/")
            try:
                asset_directory = (
                    resolved_root / "room-avatar-presets" / "assets"
                ).resolve(strict=True)
                asset_directory.relative_to(resolved_root)
                asset_path = (resolved_root / relative_path).resolve(strict=True)
                asset_path.relative_to(asset_directory)
            except (OSError, ValueError):
                raise PresetCatalogError(
                    f"Preset asset is missing or outside the preset asset directory: "
                    f"{role.image}"
                ) from None
            if not asset_path.is_file():
                raise PresetCatalogError(
                    f"Preset asset is not a file: {role.image}"
                )


def load_preset_catalog(
    catalog_path: Path = CATALOG_PATH,
    asset_root: Path = PUBLIC_ASSET_ROOT,
) -> PresetCatalog:
    try:
        catalog_data = json.loads(catalog_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PresetCatalogError("Preset catalog could not be read") from exc
    except UnicodeDecodeError as exc:
        raise PresetCatalogError("Preset catalog must be UTF-8 encoded") from exc
    except json.JSONDecodeError as exc:
        raise PresetCatalogError("Preset catalog contains malformed JSON") from exc

    try:
        catalog = PresetCatalog.model_validate(catalog_data)
    except ValidationError as exc:
        raise PresetCatalogError("Preset catalog failed schema validation") from exc

    _validate_asset_files(catalog, asset_root)
    return catalog
