# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import rmtc.ops.assets as assets
from rmtc.core.ops.io.text.datasets import DatasetJSONFile
from rmtc.core.ops.io.text.datasets import DatasetCSVFile
from rmtc.core.ops.io.oiio.image import EXR
from rmtc.system import FileURI, Type
from rmtc.ops.artifacts import Dataset

from abstract_rmtc_test import AbstractRMTCTest

IMAGE_NAME="256x256_rainbow_checkers"

class TestAssetIO(AbstractRMTCTest):

    def test_image_io(self):
        pass

    def test_video_io(self):
        pass

    def test_usd_io(self):
        pass

def _make_text_dataset(json_uri, io, dataset_type):
    return Dataset(
        name="mixed",
        columns=["prompt", "image"],
        types=[
            Type(type_class=assets.Text), 
            Type(type_class=assets.Image)
        ],
        uri=json_uri,
        io=dataset_type(ios=[None, io]),
    )

class TestDatasetIO(AbstractRMTCTest):

    def test_json_io(self):
        """
        Write out a mapped text prompt to image dataset
        """

        image_uri=FileURI(path=f"{os.getenv('RMTC_RESOURCES')}/images/{IMAGE_NAME}.exr")
        prompts = ["a red fox", "a blue whale", "a green door"]
        manager = SimpleNamespace(is_immutable=lambda: False, log=self._log)
        exr = EXR()

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            json_uri = FileURI(path=tmp / "mixed.json")

            # write out the image dataset
            dataset = _make_text_dataset(json_uri, exr, DatasetJSONFile)
            images = []
            for i, prompt in enumerate(prompts):
                image = assets.Image(
                    name=f"checkers_{i}",
                    uri=image_uri,
                    io=exr,
                )
                images.append(image)
                dataset.add_row([assets.Text(string=prompt), image])
            dataset.io.write(json_uri, dataset, manager)

            # check the resulting dataset written out to disk
            with open(json_uri.path, "r", newline="", encoding="utf8") as json_file:
                rows = json.load(json_file)
            print(json.dumps(rows, indent=4))
            rows = rows[1:] # take off the header
            self.assertEqual(len(rows), len(prompts))
            for row, prompt, image in zip(rows, prompts, images):
                self.assertEqual(row[0], prompt)
                self.assertEqual(row[1], str(image.uri))

            # re-open the dataset and check it is the same
            loaded = _make_text_dataset(json_uri, exr, DatasetJSONFile)
            loaded.io.read(json_uri, loaded, manager)
            self.assertEqual(len(loaded), len(prompts))
            for row, prompt, image in zip(loaded, prompts, images):
                text, loaded_image = row
                self.assertIsInstance(text, assets.Text)
                self.assertEqual(text.get(), prompt)
                self.assertIsInstance(loaded_image, assets.Image)
                self.assertEqual(str(loaded_image.uri), str(image.uri))
                self.assertIs(loaded_image.io, exr)

    def test_csv_io(self):
        """
        Write out a mapped text prompt to image dataset
        """

        image_uri=FileURI(path=f"{os.getenv('RMTC_RESOURCES')}/images/{IMAGE_NAME}.exr")
        prompts = ["a red fox", "a blue whale", "a green door"]
        manager = SimpleNamespace(is_immutable=lambda: False, log=self._log)
        exr = EXR()

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            csv_uri = FileURI(path=tmp / "mixed.csv")

            # write out the image dataset
            dataset = _make_text_dataset(csv_uri, exr, DatasetCSVFile)
            images = []
            for i, prompt in enumerate(prompts):
                image = assets.Image(
                    name=f"checkers_{i}",
                    uri=image_uri,
                    io=exr,
                )
                images.append(image)
                dataset.add_row([assets.Text(string=prompt), image])
            dataset.io.write(csv_uri, dataset, manager)

            # re-open the dataset and check it is the same
            loaded = _make_text_dataset(csv_uri, exr, DatasetCSVFile)
            loaded.io.read(csv_uri, loaded, manager)
            self.assertEqual(len(loaded), len(prompts))
            for row, prompt, image in zip(loaded, prompts, images):
                text, loaded_image = row
                self.assertIsInstance(text, assets.Text)
                self.assertEqual(text.get(), prompt)
                self.assertIsInstance(loaded_image, assets.Image)
                self.assertEqual(str(loaded_image.uri), str(image.uri))
                self.assertIs(loaded_image.io, exr)

    def test_folder_io(self):
        pass


class TestModelIO(AbstractRMTCTest):

    def test_torchpackage_io(self):
        pass

    def test_onnx_io(self):
        pass

    def test_torchscript_io(self):
        pass

    def test_safetensors_io(self):
        pass

    def test_torchweights_io(self):
        pass