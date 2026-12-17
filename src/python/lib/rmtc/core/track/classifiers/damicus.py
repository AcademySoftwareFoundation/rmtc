import enum

from rmtc.track.classifiers import Classifier, Classification
from rmtc.system import Infrastructure
from rmtc.track.entities import (
    Dataset,
    Model,
    Weights,
    Checkpoint,
    DeliveryLevel,
)


class DamicusCode(enum.IntEnum):
    """
    Damicus codes for each dimension, where each dimension is internally
    ordered by increasing exposure
    """

    UNDEFINED = 0

    # Data
    ND = 1
    PD = 2
    LD = 3
    WD = 4
    UD = 5
    UNKNOWN_D = 6

    # Model
    PM = 7
    OM = 8
    RM = 9
    CM = 10
    UNKNOWN_M = 11

    # Infrastructure
    EI = 12
    SI = 13
    DI = 14
    MI = 15
    UNKNOWN_I = 16

    # Code
    PC = 17
    OC = 18
    RC = 19
    CC = 20
    UC = 21
    UNKNOWN_C = 22

    # Use
    BU = 23
    PU = 24
    IU = 25
    DU = 26
    UNKNOWN_US = 27

    def __str__(self):
        return self.name.upper()


class DamicusClassification(Classification):
    def __init__(self, da=None, m=None, i=None, c=None, us=None):
        super(DamicusClassification, self).__init__()
        # Dimensions
        self._dimensions = {}
        self._dimensions["da"] = da if da is not None else []
        self._dimensions["m"] = m if m is not None else []
        self._dimensions["i"] = i if i is not None else []
        self._dimensions["c"] = c if c is not None else []
        self._dimensions["us"] = us if us is not None else []

    @property
    def da(self):
        return max(self._dimensions["da"]) if self._dimensions["da"] else None

    @property
    def m(self):
        return max(self._dimensions["m"]) if self._dimensions["m"] else None

    @property
    def i(self):
        return max(self._dimensions["i"]) if self._dimensions["i"] else None

    @property
    def c(self):
        return max(self._dimensions["c"]) if self._dimensions["c"] else None

    @property
    def us(self):
        return max(self._dimensions["us"]) if self._dimensions["us"] else None

    def append(self, dim, code):
        return self._dimensions[dim].append(code)

    def __str__(self):
        # Data
        result = "Da:"
        da_string = self._create_dim_string(
            self._dimensions["da"], DamicusCode.UNKNOWN_D
        )
        result += da_string + "-"

        # Model
        result += "M:"
        m_string = self._create_dim_string(self._dimensions["m"], DamicusCode.UNKNOWN_M)
        result += m_string + "-"

        # Infrastructure
        result += "I:"
        i_string = self._create_dim_string(self._dimensions["i"], DamicusCode.UNKNOWN_I)
        result += i_string + "-"

        # Code
        result += "C:"
        c_string = self._create_dim_string(self._dimensions["c"], DamicusCode.UNKNOWN_C)
        result += c_string

        # Use
        if self._dimensions["us"]:
            result += "-Us:"
            us_string = self._create_dim_string(
                self._dimensions["us"], DamicusCode.UNKNOWN_US
            )
            result += us_string

        return result

    def _create_dim_string(self, dim_list, unknown_code):
        dim_string = ""
        if not dim_list:
            dim_string += "?"
            return dim_string
        for dim_code in dim_list:
            if dim_string != "":  # Dimension already has elements
                dim_string += "+"
            if dim_code == unknown_code:
                dim_string += "?"
            else:
                dim_string += str(dim_code)
        if "+" in dim_string:  # Multiple codes
            parts = dim_string.split("+")
            if not all(part == "?" for part in parts):
                dim_parts = list(dict.fromkeys(parts))  # get ordered unique
                dim_string = "+".join(dim_parts)
        return dim_string


class DamicusClassifier(Classifier):

    REMOTE = {Infrastructure.REMOTE_SINGLE, Infrastructure.REMOTE_MULTI}

    def __init__(self, compliance_settings, log=None):
        super(DamicusClassifier, self).__init__(
            compliance_settings,
            log=log,
        )

    def classify(self, lineage, weights=None, approval=None):
        """
        Encodes a given lineage (tree) of artifacts stored as a list of tuples
        """
        classification = DamicusClassification()

        for entity in lineage:
            if isinstance(entity, (Weights, Checkpoint)):
                self._append_weights(classification, entity)
            if isinstance(entity, Dataset):
                self._append_dataset(classification, entity)
            if isinstance(entity, Model):
                # The concrete model for which the classification is defined
                deployed = True
                if weights is not None:
                    if entity != weights.model:
                        deployed = False
                self._append_model(classification, entity, deployed)

        if approval is not None:
            self._append_approval(classification, approval)

        return classification

    def _append_dataset(self, classification, dataset):
        if (
            dataset.origin
            and dataset.origin.name == self._compliance_settings.facility_name
        ):
            classification.append("da", DamicusCode.PD)
        else:
            candidates = {license.name for license in dataset.licenses}
            possible = {
                self._compliance_registry.get_license("no_data"),
                self._compliance_registry.get_license("unknown"),
                self._compliance_registry.get_license("uncleared_web"),
            }
            if len(candidates.intersection(possible)) >= 2:
                classification.append("da", DamicusCode.UNKNOWN_D)
            elif self._compliance_registry.get_license("no_data") in candidates:
                classification.append("da", DamicusCode.ND)
            elif self._compliance_registry.get_license("unknown") in candidates:
                classification.append("da", DamicusCode.UD)
            elif self._compliance_registry.get_license("uncleared_web") in candidates:
                classification.append("da", DamicusCode.WD)
            else:  # any other license
                classification.append("da", DamicusCode.LD)

    def _append_weights(self, classification, weights):
        if weights.model.infrastructure in {
            Infrastructure.REMOTE_SINGLE,
            Infrastructure.REMOTE_MULTI,
        }:
            classification.append("m", DamicusCode.CM)
        elif (
            weights.origin
            and weights.origin.name == self._compliance_settings.facility_name
        ):
            classification.append("m", DamicusCode.PM)
        elif not weights.licenses:
            classification.append("m", DamicusCode.UNKNOWN_M)
        elif any(
            lic.excludes or lic.requires or lic.explicit for lic in weights.licenses
        ):
            classification.append("m", DamicusCode.RM)
        else:  # licenses only grant
            classification.append("m", DamicusCode.OM)

    def _append_model(self, classification, model, deployed):
        if deployed:
            self._append_infrastructure(classification, model)
            if model.infrastructure in self.REMOTE:
                classification.append("c", DamicusCode.CC)
                return
        self._append_code_license(classification, model)

    def _append_infrastructure(self, classification, model):
        codes = {
            Infrastructure.LOCAL: DamicusCode.EI,
            Infrastructure.ONPREM: DamicusCode.SI,
            Infrastructure.REMOTE_SINGLE: DamicusCode.DI,
            Infrastructure.REMOTE_MULTI: DamicusCode.MI,
        }
        classification.append(
            "i", codes.get(model.infrastructure, DamicusCode.UNKNOWN_I)
        )

    def _append_code_license(self, classification, model):
        # Code (model licenses are inference/architecture code licenses)
        if (
            model.origin
            and model.origin.name == self._compliance_settings.facility_name
        ):
            classification.append("c", DamicusCode.PC)
        else:
            missing_invalid_lic = {
                self._compliance_registry.get_license("unknown"),
                self._compliance_registry.get_license("no_license"),
            }
            lic_names = set(l.name for l in model.licenses)
            if not model.licenses:
                classification.append("c", DamicusCode.UNKNOWN_C)
            elif len(set(lic_names).intersection(missing_invalid_lic)) >= 2:
                self.log.warning(
                    f"Model {model.name} has invalid licenses: '{model.licenses}'"
                    f"Cannot have both {self._compliance_registry.get_license('no_license')} and "
                    f"{self._compliance_registry.get_license('unknown')}"
                )
                classification.append("c", DamicusCode.UNKNOWN_C)
            else:
                modification = self._compliance_registry.get_right("modification")
                if self._compliance_registry.get_license("unknown") in lic_names:
                    classification.append("c", DamicusCode.UNKNOWN_C)
                elif self._compliance_registry.get_license("no_license") in lic_names:
                    classification.append("c", DamicusCode.UC)
                elif any(self._denies(lic, modification) for lic in model.licenses):
                    classification.append("c", DamicusCode.CC)
                elif any(
                    lic.excludes or lic.requires or lic.explicit
                    for lic in model.licenses
                ):
                    # TODO: Almost any license excludes and/or requires. Consider
                    # excluding some rights (eg. attribution, share-alike)
                    classification.append("c", DamicusCode.RC)
                else:
                    # licenses only grant
                    classification.append("c", DamicusCode.OC)

    def _denies(self, lic, right_name):
        if right_name in {r.name for r in lic.excludes}:
            return True
        return lic.explicit and right_name not in {r.name for r in lic.grants}

    def _append_approval(self, classification, approval):
        level = approval.delivery
        excluded = {u.name for u in approval.excluded_uses}
        permitted = {u.name for u in approval.permitted_uses} - excluded

        if level is None or level == DeliveryLevel.INVALID:
            classification.append("us", DamicusCode.UNKNOWN_US)
        elif level == DeliveryLevel.NONE:  # Not in production
            classification.append("us", DamicusCode.BU)
        elif level == DeliveryLevel.FINAL:
            classification.append("us", DamicusCode.DU)
        elif level <= DeliveryLevel.INTERNAL:
            classification.append("us", DamicusCode.IU)
        elif level == DeliveryLevel.ASSISTIVE:
            classification.append("us", DamicusCode.PU)
        else:
            # NOTE: Future: notify about invalid approval
            self.log.warning(
                f"Approval '{approval.name}' with delivery level '{level}' permits "
                f"no valid persistence uses: {sorted(permitted)}"
            )
            classification.append("us", DamicusCode.UNKNOWN_US)

    def _permits_any(self, permitted, keys):
        for key in keys:
            if self._compliance_registry.get_use(key) in permitted:
                return True

        return False
