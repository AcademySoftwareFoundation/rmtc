# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

import rmtc.ops.assets as assets
import rmtc.track.entities as entities
from rmtc.system import URI

from abstract_rmtc_test import AbstractRMTCTest


class TestIsTracked(AbstractRMTCTest):
    """Ensure is_tracked() correctly marks Ops assets as excluded from the store"""

    def test_entity_default_is_tracked(self):
        """Regular tracked entities (e.g. Dataset) should be tracked by default"""
        dataset = entities.Dataset(
            name="Some Dataset",
            uri=URI("file://localhost/dataset.csv"),
        )
        self.assertTrue(dataset.is_tracked())

