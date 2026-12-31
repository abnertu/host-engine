"""Verify what an operator prepares before a group converges."""

from __future__ import annotations

import os
from pathlib import Path

from host_engine import Conflict
from host_engine.resources.schema import Assets, Resources, StampedFile
from host_engine.resources.units import Units


def fingerprint(path: Path) -> str:
    """The identity of a file, which changes when its content does."""
    info = path.stat()

    return ":".join(
        str(value)
        for value in (
            info.st_dev,
            info.st_ino,
            info.st_size,
            int(info.st_mtime),
            int(info.st_ctime),
        )
    )


class AssetChecks[R: Resources](Units[R]):
    """The checks of the assets that an operator prepares."""

    def selected(self, assets: Assets) -> bool:
        """Return whether the selector link exists, which means that the
        preparation completed.

        Raise `Conflict` if the path holds anything other than the declared
        link.
        """
        name = assets["selector"]["path"]
        selector = self.files.path(name, symlink_leaf=True)
        if not os.path.lexists(selector):
            return False

        target = assets["selector"]["target"]
        if not selector.is_symlink() or os.readlink(selector) != target:
            raise Conflict(f"prepared selector {name} does not match the declaration")

        return True

    def check_assets(self, assets: Assets) -> None:
        """Raise `Conflict` unless each prepared file exists and matches the
        declaration.
        """
        for file in assets["files"]:
            self.require_asset(file["path"])
            if (
                file["text"] is not None
                and self.files.read(file["path"]) != (file["text"])
            ):
                raise Conflict(
                    f"prepared {file['path']} does not match the declaration"
                )

        for file in assets["stamped"]:
            self.check_stamp(file)

    def require_asset(self, name: str) -> None:
        """Raise `Conflict` unless the host path `name` is a regular file."""
        # The selector exists here, so the assets were prepared once.
        if not self.files.path(name).is_file():
            raise Conflict(f"prepared assets are incomplete: {name} is missing")

    def check_stamp(self, file: StampedFile) -> None:
        """Raise `Conflict` unless the receipt of a prepared file matches it.

        The receipt holds the declared lines, then the fingerprint of the file.
        It has the owner of `files` and mode 0644.
        """
        self.require_asset(file["path"])
        stamp = [*file["lines"], fingerprint(self.files.path(file["path"]))]
        expected = "".join(f"{line}\n" for line in stamp)
        if (
            not self.files.metadata_matches(file["receipt"])
            or self.files.read(file["receipt"]) != expected
        ):
            raise Conflict(
                f"the receipt of prepared {file['path']} does not match the declaration"
            )
