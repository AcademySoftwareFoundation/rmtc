# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

from time import time, sleep
import itertools
from rmtc.ops.infer import Inferer
from rmtc.ops.artifacts import Dataset
from rmtc.system import RMTCException, RMTCSoftException, Infrastructure


class RemoteInferer(Inferer):
    """
    Remote inference - this is unverified and exists to
    test the design of the system rather than for use
    """

    def __init__(
        self,
        name=None,
        timeout=1000,
        retries=1,
        max_batch=1,
        back_off=1,
    ):
        super(RemoteInferer, self).__init__(
            name=name,
            infrastructure=Infrastructure.REMOTE,
        )
        self.add_property("timeout", int, timeout)
        self.add_property("retries", int, retries)
        self.add_property("back_off", int, back_off)
        self.add_property("max_batch", int, max_batch)

    def run(
        self,
        inference,
        input_range,
        rmtc_system,
    ) -> (float, (Dataset)):
        """
        Execute inference on the provided datasets
        """

        asset_manager = rmtc_system.ops.asset_manager
        secrets = rmtc_system.secrets

        # validate
        if inference is None:
            raise RMTCException("Invalid inference on infer")
        if inference.inputs is None:
            raise RMTCException("Invalid input dataset on infer")
        if inference.outputs is None:
            raise RMTCException("Invalid output dataset on infer")

        # get model
        model = inference.model

        # remote models require a custom runner as RMTC is on-prem by nature
        if model.runner is None:
            raise RMTCException("Invalid runner on model")

        # check credentials
        credentials = secrets.get_secret(model.credentials_id)
        if credentials is None:
            raise RMTCException(f"Invalid credentials {model.credentials_id}")

        # concurrency safety duplicate
        inputs = inference.inputs.duplicate()
        outputs = inference.outputs.duplicate()

        # read the datasets - this doesn't load any asset tensors, just builds up the datasets
        # e.g. loads the CSV file list of other assets etc. puts the dataset into a state where
        # we can iterate
        asset_manager.read([inputs])
        if not inputs.is_valid():
            raise RMTCException(f"Invalid input {inputs}")

        # iterate through the dataset in batches
        batch = []
        generator = Dataset.generate_rows([inputs])
        if input_range[1] > input_range[0]:
            generator = itertools.islice(generator, input_range[0], input_range[1])
        for row in generator:

            # accumulate
            batch.append(row)

            # run when accumulated batch size
            if len(batch) >= self.max_batch:
                self._run_batch(
                    batch,
                    model,
                    outputs,
                    asset_manager,
                    credentials,
                )
                batch = []

        # run remainder batches
        if batch:
            self._run_batch(batch, model, outputs, asset_manager, credentials)

        # setup metric either from the model
        metric = inference.model.metric

        return (metric, [outputs])

    def _run_batch(
        self,
        batch,
        model,
        outputs,
        asset_manager,
        credentials,
    ):
        try:
            # load inputs and process
            for row in batch:
                asset_manager.read(row)
                if self.pre_process:
                    for asset, process in zip(row, self.pre_process):
                        asset.process(process)

            # run
            results = []
            attempts = 0
            start_time = time()
            errors = []
            back_off = self.back_off
            while True:
                try:
                    results = model.runner.run(
                        model,
                        batch,
                        credentials,
                        timeout=self.timeout,
                    )
                    break
                except RMTCSoftException as e:
                    errors.append(e)
                attempts += 1
                if attempts > self.retries:
                    raise RMTCException(f"Attempts failed {errors}")
                if (time() - start_time) > self.timeout:
                    raise RMTCException(f"Timeout {errors}")
                sleep(back_off)
                back_off *= 2

            # validate
            if len(results) != len(batch):
                raise RMTCException("Invalid return")
            for result_row in results:
                if not model.valid_outputs(result_row):
                    raise RMTCException("Invalid return")

            # add to the outputs
            for row in results:
                if self.post_process:
                    for asset, process in zip(row, self.post_process):
                        asset.process(process)
                row = outputs.fill_row(row)

        finally:

            # reset
            for row in batch:
                asset_manager.reset(row)
