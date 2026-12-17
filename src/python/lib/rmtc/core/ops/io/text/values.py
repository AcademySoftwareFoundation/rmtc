# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project


import json
from pathlib import Path

import numpy as np

from rmtc.ops.io import IO
from rmtc.system import RMTCException, URI, Type
from rmtc.ops.artifacts import Asset, Dataset
from rmtc.ops.assets import Values
from rmtc.system.objects import IN


class ValuesJSONFile(IO):
    """Write out each individual values asset into it's own JSON file"""

    def __init__(
        self,
        index=0,
    ):
        super(ValuesJSONFile, self).__init__()
        self.add_property("index", int, index)

    def create_name(self, artifact):
        return str(Path(artifact.name + ".json"))

    def get_scheme(self):
        return "file"

    def get_artifact_types(self):
        return (Values,)

    def is_uri_supported(self, uri):
        return uri.scheme == "file"

    def read(self, uri, artifact, asset_manager):

        if not self.is_artifact_supported(artifact):
            raise RMTCException(
                f"Mismatched artifact {artifact} with reader writer {self}"
            )
        with open(uri.path, "r", encoding="utf8") as json_file:
            json_data = json.load(json_file)

        # sort the data first as JSON removes that information
        values = [json_data[key] for key in sorted(json_data, key=int)]

        # assign to the tensor
        artifact.tensors = (np.array(values, dtype="float32"),)

    def write(self, uri, artifact, asset_manager):

        if not self.is_artifact_supported(artifact):
            raise RMTCException(
                f"Mismatched artifact {artifact} with reader writer {self}"
            )
        json_data = {}
        values = artifact.tensors[0].tolist()
        for i, value in zip(range(len(values)), values):
            json_data[i] = value
        mode = "x" if asset_manager.is_immutable() else "w"
        with open(uri.path, mode, encoding="utf8") as json_file:
            json.dump(json_data, json_file, indent=4)


class AssetValuesJSONFile(IO):
    """IO class to read a list of assets with labels"""

    def __init__(
        self,
        asset_type=None,
        asset_io=None,
    ):
        super(AssetValuesJSONFile, self).__init__()
        self.add_property("asset_io", IO, asset_io, direction=IN)
        self.add_property(
            "asset_type",
            Type,
            asset_type,
            default=Type(type_class=Asset),
        )

    def get_scheme(self):
        return "file"

    def get_artifact_types(self):
        return (Dataset,)

    def is_uri_supported(self, uri):
        if uri.scheme == "file":
            return uri.path.suffix.lower() == ".json"
        return False

    def read(self, uri, artifact, asset_manager):

        # check
        dataset = artifact
        if not self.is_artifact_supported(dataset):
            raise RMTCException(
                f"Mismatched artifact {dataset} with reader writer {self}"
            )
        if dataset.uri.scheme == "file" and not dataset.uri.path.exists():
            raise RMTCException(f"Invalid JSON path '{uri}'")

        # load and iterate
        with open(uri.path, "r", encoding="utf8") as jsonfile:
            rows = json.load(jsonfile)
            for key, label in rows.items():

                # constuct our asset type
                uri = URI(string=key)
                asset = self.asset_type()
                asset.name = uri.path.stem
                asset.uri = uri
                asset.io = self.asset_io

                # constuct a values asset and set it
                values = Values()
                values.read = lambda *args, **kwargs: None  # Monkey patch read()
                tensor = np.zeros(len(label), dtype="float32")
                for i, element in enumerate(label):
                    tensor[i] = element
                values.tensors = (tensor,)

                # add the row to the dataset
                dataset.fill_row([asset, values])

    def write(self, uri, artifact, asset_manager):

        # check
        dataset = artifact
        if not self.is_artifact_supported(dataset):
            raise RMTCException(
                f"Mismatched artifact {dataset} with reader writer {self}"
            )

        # update
        json_data = {}
        for row in dataset:
            json_data[row[0]] = row[1].tensors[0].tolist()
        mode = "x" if asset_manager.is_immutable() else "w"
        with open(uri.path, mode, encoding="utf8") as json_file:
            json.dump(json_data, json_file, indent=4)
