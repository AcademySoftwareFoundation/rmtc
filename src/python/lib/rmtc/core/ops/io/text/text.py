# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

from pathlib import Path

from rmtc.ops.io import IO
from rmtc.ops.assets import Text


class TextFile(IO):
    """
    Simple text file storage
    """

    def create_name(self, artifact):
        return str(Path(artifact.name + ".txt"))

    def get_scheme(self):
        return "file"

    def get_artifact_types(self):
        return (Text,)

    def is_uri_supported(self, uri):
        """Check if URI points to a valid .pt file."""
        if uri.scheme == "file":
            return uri.path.suffix.lower() == ".txt"
        return False

    def read(self, uri, artifact, asset_manager):
        text = artifact
        # NOTE: whitespace converted to space
        if not text.is_valid():
            text.set(uri.path.read_text(encoding="utf8"))

    def write(self, uri, artifact, asset_manager):
        text = artifact
        if text.is_valid():
            mode = "x" if asset_manager.is_immutable() else "w"
            with open(uri.path, mode, encoding="utf8") as text_file:
                text_file.write(text.get())
