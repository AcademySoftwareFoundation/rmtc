# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

import os
from rmtc.system import Secrets


class EnvironmentSecrets(Secrets):
    """
    Get secrets from environment
    """

    def get_secret(self, name):
        return os.getenv(name)

    def set_secret(self, name, value):
        os.environ[name] = value
