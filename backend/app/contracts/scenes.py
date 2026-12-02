"""
Purpose: Contracts for the consolidated scene manifest.
Input: JSON read from assets/scenes/scenes.json by the asset checker and the scene host.
Output: Frozen SceneEntry and SceneManifest models.
Called by: scripts/check_assets.py, C12, C16.
Calls: _base (ContractModel, Label, Locator), vocab (SceneId, PaletteId), pydantic.
If it breaks check: docs/build_guide.md section 1.11 and design Open Item 3 (the per-scene
    manifests do not yet match this shape).
"""

from typing import Self

from pydantic import Field, model_validator

from ._base import ContractModel, Label, Locator
from .vocab import PaletteId, SceneId

CAPTIONS_PER_SCENE = 6


class SceneEntry(ContractModel):
    """One scene: its palettes, its six captions, and its asset paths.

    IN: id, palettes, captions, assets. OUT: frozen SceneEntry.
    FAILS-WITH: ValidationError unless there is at least one palette and exactly 6 captions.
    """

    id: SceneId
    palettes: list[PaletteId] = Field(min_length=1)
    captions: list[Label] = Field(min_length=CAPTIONS_PER_SCENE, max_length=CAPTIONS_PER_SCENE)
    assets: list[Locator]


class SceneManifest(ContractModel):
    """Every scene exactly once.

    IN: scenes. OUT: frozen SceneManifest.
    FAILS-WITH: ValidationError when scene ids repeat or differ from the set of SceneId members.
    """

    scenes: list[SceneEntry]

    @model_validator(mode="after")
    def _covers_every_scene_once(self) -> Self:
        ids = [entry.id for entry in self.scenes]
        if len(set(ids)) != len(ids):
            raise ValueError("scene ids must be unique")
        if set(ids) != set(SceneId):
            raise ValueError("scene ids must equal the set of SceneId members")
        return self
