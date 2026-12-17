# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

import rmtc.core.track.entities.licenses.community as community_licenses
import rmtc.core.track.entities.licenses.commercial as commercial_licenses
import rmtc.track
from rmtc.system import URI, Datetime
from rmtc.ops.scheduling import Status
from rmtc.track.entities import (
    Party, 
    Jurisdiction, 
    Infrastructure,
    DeliveryLevel,
)
from rmtc.core.ops.artifacts.torch.models import TorchModel
from rmtc.core.track.classifiers.damicus import DamicusClassifier

from abstract_rmtc_test import AbstractRMTCTest


class TestGuardrails(AbstractRMTCTest):
    """Ensure RMTC guardrails work"""

    def test_is_approved_is_compliant(self):
        """
        Test compliance and approval check for models and datasets.
        """
        rmtc_sys = self.get_system()
        rmtc_sys.delete_all()

        compliance_registry = rmtc_sys._track._compliance_settings.registry

        # Create rights, licenses, and models
        apache_rights = [
            rmtc_sys.create_rights(
                name=compliance_registry.get_right("commercial"),
            ),
            # intentionally omit modification rights
        ]

        modification_right = rmtc_sys.create_rights(
            name=compliance_registry.get_right("modification"),
        )

        apache_license = rmtc_sys.create_license(
            name="Apache-2.0",
            uri=URI("https://apache.org/licenses/LICENSE-2.0.html"),
            parties=[rmtc_sys.get_create(Party, name="Mozilla Foundation")], 
            grants=apache_rights,
        )

        foundation_model = rmtc_sys.create_model(
            name="Foundation Segmentation Model",
            uri=URI("https://github.com/foundation_model"),
            author="Big Tech",
            licenses=[apache_license],
        )

        # Create approval on use case and context
        masking_use = rmtc_sys.create_use(name="Masking")
        commercial_right = rmtc_sys.create_rights(name=compliance_registry.get_right("commercial"))
        test_context = rmtc_sys.create_context(name="test_show", string="/test_show")

        approval = rmtc_sys.create_approval(
            name="Test Approval",
            artifacts=[foundation_model],
            permitted_uses=[masking_use],
            excluded_rights=[modification_right],
            contexts=[test_context],
            delivery=DeliveryLevel.NONE,
            infrastructures=[Infrastructure.LOCAL],
        )   

        rmtc_sys.push([
            approval, 
            foundation_model, 
            apache_license,
            masking_use,
            commercial_right,
            test_context,
            modification_right,
            *apache_rights,
        ])

        # Check approvals
        self.assertTrue(
            rmtc_sys.is_approved(
                artifacts=[foundation_model],
                uses=[masking_use],
                context=test_context,
                infrastructure=Infrastructure.LOCAL,
                delivery=DeliveryLevel.NONE,
            )
        )

        self.assertFalse(
            rmtc_sys.is_approved(
                artifacts=[foundation_model],
                uses=[masking_use],
                rights=[modification_right], # No modification
                context=test_context,
                infrastructure=Infrastructure.LOCAL,
                delivery=DeliveryLevel.NONE,
            )
        )

        self.assertFalse(
            rmtc_sys.is_approved(
                artifacts=[foundation_model],
                uses=[rmtc_sys.create_use(name="Face Replacement")],
                context=test_context,
                infrastructure=Infrastructure.LOCAL,
                delivery=DeliveryLevel.NONE,
            )
        )

        # Check Rights
        self.assertTrue(
            rmtc_sys.is_compliant(
                artifacts=[foundation_model],
                rights=[apache_rights[0]],
            )
        )

    def test_approved_child_uses(self):

        # construct
        rmtc_sys = self.get_system()
        rmtc_sys.delete_all()

        # build
        reference = rmtc_sys.create_use(name="Reference")
        feel = rmtc_sys.create_use(name="Feel")
        moodboard = rmtc_sys.create_use(
            name="Moodboard", 
            specializations=[reference, feel]
        )
        show = rmtc_sys.create_context(name="TST", string="/tst")
        model_a = rmtc_sys.create_model(name="ModelA")
        model_b = rmtc_sys.create_model(name="ModelB")
        rmtc_sys.create_approval(
            name="Approve A",
            artifacts = [model_a],
            permitted_uses = [moodboard],
            contexts = [show],
            delivery=DeliveryLevel.FINAL,
        )
        rmtc_sys.create_approval(
            name="Approve B",
            artifacts = [model_b],
            permitted_uses = [reference],
            contexts = [show],
            delivery=DeliveryLevel.FINAL,
        )
        rmtc_sys.push()

        # check
        self.assertTrue(
            rmtc_sys.is_approved(
                artifacts=[model_a],
                uses=[moodboard],
                context=show,
                delivery=DeliveryLevel.FINAL,
            )
        )
        self.assertTrue(
            rmtc_sys.is_approved(
                artifacts=[model_b], 
                uses=[moodboard], 
                context=show,
                delivery=DeliveryLevel.FINAL,
            )
        )
        self.assertTrue(
            rmtc_sys.is_approved(
                artifacts=[model_a, model_b], 
                uses=[moodboard], 
                context=show,
                delivery=DeliveryLevel.FINAL,
            )
        )
        self.assertFalse(
            rmtc_sys.is_approved(
                artifacts=[model_a], 
                uses=[reference, feel], 
                context=show,
                delivery=DeliveryLevel.FINAL,
            )
        )
        self.assertFalse(
            rmtc_sys.is_approved(
                artifacts=[model_a, model_b], 
                uses=[reference], 
                context=show,
                delivery=DeliveryLevel.FINAL,
            )
        )
        self.assertFalse(
            rmtc_sys.is_approved(
                artifacts=[model_b], 
                uses=[feel], 
                context=show,
                delivery=DeliveryLevel.FINAL,
            )
        )
