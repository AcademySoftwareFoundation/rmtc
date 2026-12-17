# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

from abc import ABC, abstractmethod


class Classifier(ABC):
    def __init__(self, compliance_settings, log=None):
        self._compliance_settings = compliance_settings
        self._compliance_registry = compliance_settings.registry
        self.log = log

    @abstractmethod
    def classify(self, lineage, weights=None, approval=None):
        pass


class Classification(ABC):

    @abstractmethod
    def __str__(self):
        pass
