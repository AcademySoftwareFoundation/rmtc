# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project


import json
from pathlib import Path

from rmtc.ops.io import IO
from rmtc.ops.artifacts import Asset
from rmtc.ops.tensor import Tensor


class TensorJSONFile(IO):
    """
    Read and write RAW numpy tensors to JSON
    """

    def create_name(self, artifact):
        return str(Path(artifact.name + ".json"))

    def get_scheme(self):
        return "file"

    def get_artifact_types(self):
        return (Asset,)

    def is_uri_supported(self, uri):
        return uri.scheme == "file"

    def read(self, uri, artifact, asset_manager):
        asset = artifact
        if not artifact.is_valid():
            with open(uri.path, "r", encoding="utf8") as jsonfile:
                json_data = json.load(jsonfile)
                tensors = []
                structure = asset.structure()
                tensor_count = len(structure)
                for i in range(tensor_count):
                    shape = structure[i][0]
                    data_type = structure[i][1]
                    tensor = Tensor.create_array(
                        values=json_data[i],
                        shape=shape,
                        data_type=data_type,
                    )
                    tensors.append(tensor)
                asset.tensors = tuple(tensors)

    def write(self, uri, artifact, asset_manager):
        asset = artifact
        if asset.is_valid():
            tensors = []
            for tensor in asset.tensors:
                tensors.append(tensor.tolist())
            # exclusive create when immutable - the write claims the path
            mode = "x" if asset_manager.is_immutable() else "w"
            with open(uri.path, mode, encoding="utf8") as json_file:
                json.dump(tensors, json_file, indent=4)
