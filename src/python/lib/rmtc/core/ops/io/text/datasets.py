# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

import ast
import csv
import json

from pathlib import Path

from rmtc.ops.io import IO
from rmtc.ops.assets import Value, Values, Labels, Text, Pod
from rmtc.system import RMTCException, URI
from rmtc.ops.artifacts import Dataset


class DatasetCSVFile(IO):
    """
    A generic CSV storage system that prioritises referenced URIs
    If there is an IO then the asset is referenced through it's URI
    If not, then it's inlined into the CSV directly (danger)
    """

    def __init__(
        self,
        ios=None,
    ):
        super(DatasetCSVFile, self).__init__()
        self.add_property("ios", [IO], ios)

    def get_scheme(self):
        return "file"

    def get_artifact_types(self):
        return (Dataset,)

    def create_name(self, artifact):
        return str(Path(artifact.name + ".csv"))

    def is_uri_supported(self, uri):
        if uri.scheme == "file":
            return uri.path.suffix.lower() == ".csv"
        return False

    def is_artifact_supported(self, artifact):
        if not super(DatasetCSVFile, self).is_artifact_supported(artifact):
            return False
        if not isinstance(artifact, Dataset):
            return False
        dataset = artifact
        if len(dataset.types) != len(dataset.columns):
            return False
        return True

    def read(self, uri, artifact, asset_manager):

        dataset = artifact
        dataset.reset()
        with open(uri.path, "r", newline="", encoding="utf8") as csv_file:
            reader = csv.reader(csv_file)
            columns = next(reader)
            if dataset.columns != columns:
                raise RMTCException(
                    f"Dataset header mismatch {columns} vs {dataset.columns}"
                )
            for i, row in enumerate(reader):
                if not row:
                    continue  # blanks
                assets = []
                entries = zip(row, columns, self.ios, dataset.types)
                for entry, column, asset_io, asset_type in entries:
                    name = f"{column}_{i}_{asset_type.name}"
                    asset = None
                    if issubclass(asset_type.type_class, Pod):
                        asset = asset_type()
                        value = None
                        if issubclass(asset_type.type_class, Text):
                            value = entry
                        elif issubclass(asset_type.type_class, Value):
                            value = float(entry) if entry != "" else 0
                        elif issubclass(asset_type.type_class, (Values, Labels)):
                            value = ast.literal_eval(entry) if entry != "" else []
                        else:
                            value = entry
                        asset.name = name
                        asset.set(value)
                        asset_manager.log.info(f"Inlining {asset} into {dataset}")
                    else:

                        asset = asset_type(
                            name=name,
                            uri=URI(string=entry),
                            io=asset_io,
                        )
                    assets.append(asset)
                if len(assets) != len(dataset.columns):
                    asset_manager.log.warning(f"Rows {i} don't match Dataset {uri}")
                else:
                    dataset.add_row(assets)

    def write(self, uri, artifact, asset_manager):

        dataset = artifact
        header = dataset.columns
        rows = []
        for row in dataset:
            entries = []
            for asset in row:
                if not asset.uri.is_valid():
                    entry = asset.get()
                else:
                    entry = str(asset.uri)
                entries.append(entry)
            rows.append(entries)

        mode = "x" if asset_manager.is_immutable() else "w"
        with open(uri.path, mode, newline="", encoding="utf8") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(header)
            for row in rows:
                writer.writerow(row)


class DatasetJSONFile(IO):
    """
    A generic JSON storage system that prioritises referenced URIs
    If there is an IO then the asset is referenced through it's URI
    If not, then it's inlined into the JSON directly (danger)
    """

    def __init__(
        self,
        ios=None,
    ):
        super(DatasetJSONFile, self).__init__()
        self.add_property("ios", [IO], ios)

    def get_scheme(self):
        return "file"

    def get_artifact_types(self):
        return (Dataset,)

    def create_name(self, artifact):
        return str(Path(artifact.name + ".json"))

    def is_uri_supported(self, uri):
        if uri.scheme == "file":
            return uri.path.suffix.lower() == ".json"
        return False

    def is_artifact_supported(self, artifact):
        if not super(DatasetJSONFile, self).is_artifact_supported(artifact):
            return False
        if not isinstance(artifact, Dataset):
            return False
        dataset = artifact
        if len(dataset.types) != len(dataset.columns):
            return False
        return True

    def read(self, uri, artifact, asset_manager):

        dataset = artifact
        dataset.reset()
        with open(uri.path, "r", encoding="utf8") as jsonfile:
            rows = json.load(jsonfile)
            columns = rows[0]
            if dataset.columns != columns:
                raise RMTCException(
                    f"Dataset header mismatch {columns} vs {dataset.columns}"
                )
            for i, row in enumerate(rows[1:]):
                assets = []
                entries = zip(row, columns, self.ios, dataset.types)
                for entry, column, asset_io, asset_type in entries:
                    name = f"{column}_{i}_{asset_type.name}"
                    asset = None
                    if issubclass(asset_type.type_class, Pod):
                        asset = asset_type()
                        asset.name = name
                        asset.set(entry)
                        asset_manager.log.info(f"Inlining {asset} into {dataset}")
                    else:
                        asset = asset_type(
                            name=name,
                            uri=URI(string=entry),
                            io=asset_io,
                        )
                    assets.append(asset)
                if len(assets) != len(dataset.columns):
                    asset_manager.log.warning(f"Rows {i} don't match Dataset {uri}")
                else:
                    dataset.add_row(assets)

    def write(self, uri, artifact, asset_manager):

        dataset = artifact
        rows = [dataset.columns]
        for row in dataset:
            entries = []
            for asset in row:
                if not asset.uri.is_valid():
                    entry = asset.get()
                else:
                    entry = str(asset.uri)
                entries.append(entry)
            rows.append(entries)
        json_data = rows
        mode = "x" if asset_manager.is_immutable() else "w"
        with open(uri.path, mode, encoding="utf8") as json_file:
            json.dump(json_data, json_file, indent=4)
