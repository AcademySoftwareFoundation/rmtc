# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

"""
Tracking storage interface - contains all the core
entity types that we expect to store and their properties.
"""


import enum
from pathlib import Path

from abc import ABC, abstractmethod
from rmtc.system.containers import PaddedTableIterator, RowMajorIterator
from rmtc.system import (
    Datetime,
    URI,
    Package,
    Type,
    Version,
    RMTCException,
    Infrastructure,
)
from rmtc.system.objects import IN, OUT
from rmtc.track.store import Entity


class Environment(Entity):
    """
    A collection of packages and meta info
    Allows for a named environment to be invoked rather than explict packages
    """

    def __init__(
        self,
        name=None,
        packages=None,
        identifier=None,
        timestamp=None,
    ):
        super(Environment, self).__init__(name=name)
        self.add_property("packages", [Package], packages)
        self.add_property("identifier", str, identifier, identifier)
        self.add_property("timestamp", Datetime, timestamp)

    @classmethod
    def category(cls):
        return "Environment"


class Session(Entity):
    """
    A DCC or tooling session that produces inferences.

    Permits a link back to the tool and batch up inferences for publishing.

    Session may hold multiple models & weight inferences from differing locations.

    Imagine a workflow chaining 10 models and ran 30 times, the inferences are collected
    under this session - possibly batched and written on close of the session, periodically
    or after each inference.  A realtime
    system ran 1000s of times a minute may only record the final inference on save/publish.

    The motive is to allow full context and reproducibility for inferences,
    not just prompt information, this may also require environment information
    to contextualise the tool.

    You may want to subclass Session to your own particular needs
    e.g. a periodic collection Session or a Comfy session with workflow so you can open
    it directly from within your tooling.
    """

    def __init__(
        self,
        name=None,
        artifacts=None,
        uri=None,
        identifier=None,
        timestamp=None,
    ):
        super(Session, self).__init__(name=name)

        # Bundled artifacts that the session is interested in
        self.add_property(
            "artifacts", [Artifact], artifacts, member=False, direction=OUT
        )

        # The session URI
        self.add_property("uri", URI, uri, direction=OUT)

        # Some form of unique identifier and timestamp for this session
        self.add_property("identifier", str, identifier, direction=IN)
        self.add_property("timestamp", Datetime, timestamp, direction=IN)

    @classmethod
    def category(cls):
        return "Session"


class Jurisdiction(Entity):
    """
    Representation of a jurisdiction location that is shared
    They are unique
    These would be pre-populated into the DB
    """

    def __init__(
        self,
        name=None,
        regions=None,
    ):
        super(Jurisdiction, self).__init__(name=name)
        self.add_property("regions", [Jurisdiction], regions, direction=OUT)

    @classmethod
    def category(cls):
        return "Jurisdiction"


class Party(Entity):
    """
    Representation of a person or legal entity.  They are unique.
    """

    def __init__(
        self,
        name=None,
        aliases=None,
    ):
        super(Party, self).__init__(name=name, aliases=aliases)

    @classmethod
    def category(cls):
        return "Party"


class Tag(Entity):
    """
    Entity representing a label or category marker. They are unique.
    """

    def __init__(
        self,
        name=None,
    ):
        """Initialize the Tag with optional name."""
        super(Tag, self).__init__(name=name)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Tag"


class Right(Entity):
    def __init__(
        self,
        name=None,
        role=None,
    ):
        super(Right, self).__init__(name=name)

    @classmethod
    def category(cls):
        return "Right"


class Filter(Entity):
    def __init__(
        self,
        name=None,
    ):
        super(Filter, self).__init__(name=name)

    @abstractmethod
    def __call__(self, entities):
        return False

    @classmethod
    def category(cls):
        return "Filter"


class Solution(Entity):
    """
    Entity representing a complete machine learning solution.

    A Solution encapsulates a complete ML workflow including models, training
    runs, input/output specifications, and metadata. It provides methods for
    finding the best performing run and managing solution components.

    It is possible to refer to a solution and have a system dynmically find
    an execute a run. The solution also holds the input/output type signature
    to provide additional semantics when marshalling data from an inferable.

    Imagine a Maya plugin using the types to setup the translation nodes, then
    on startup, pulling all runs from the solution and using the best rated.

    Solutions are fundamental entities, owned by the store.
    """

    def __init__(
        self,
        name=None,
        version=None,
        uri=None,
        input_names=None,
        input_types=None,
        output_names=None,
        output_types=None,
        description=None,
        externals=None,
        filters=None,
        location=None,
        origin=None,
        last_audit=None,
    ):
        """Initialize the Solution with metadata and type specifications."""
        super(Solution, self).__init__(name=name, externals=externals)

        # Filters to check if artifacts can be used in this solution
        self.add_property(
            "filters",
            [Filter],
            filters,
            member=False,
            direction=IN,
        )

        # Where this solution came from
        self.add_property(
            "location",
            Jurisdiction,
            location,
            direction=IN,
            member=False,
        )
        self.add_property(
            "origin",
            Party,
            origin,
            direction=IN,
            member=False,
        )
        self.add_property(
            "version",
            Version,
            version,
            direction=IN,
        )

        # Location to store artifacts
        self.add_property(
            "uri",
            URI,
            uri,
            direction=IN,
        )

        # Brief description
        self.add_property(
            "description",
            str,
            description,
            direction=IN,
        )

        # Model and data signature
        self.add_property(
            "input_names",
            [str],
            input_names,
            direction=IN,
        )
        self.add_property(
            "input_types",
            [Type],
            input_types,
            default=[Type(type_class=Asset)],
            direction=IN,
        )
        self.add_property(
            "output_names",
            [str],
            output_names,
            direction=IN,
        )
        self.add_property(
            "output_types",
            [Type],
            output_types,
            default=[Type(type_class=Asset)],
            direction=IN,
        )

        # Has this solution been audited for compliance
        self.add_property("last_audit", Datetime, last_audit, direction=OUT)

    def is_compliant(self, artifacts):
        """Check against the filter rules"""
        artifacts = [artifact for artifact in artifacts if artifact is not None]
        for rule in self.filters or []:
            if not rule(artifacts):
                return False
        return True

    def create_run(self, object_type=None, **kwargs):
        """Construct weights, add it to the run and return"""
        if object_type is None:
            object_type = Run
        run = object_type(**kwargs)
        run.parent = self
        run.solution = self
        return run

    def create_inference(self, object_type=None, **kwargs):
        """Construct weights, add it to the run and return"""
        if object_type is None:
            object_type = Inference
        inference = object_type(**kwargs)
        inference.parent = self
        inference.solution = self
        return inference

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Solution"


class Run(Entity):
    """
    Entity representing a machine learning training run.

    A Run encapsulates a complete training execution including inputs (models,
    datasets, checkpoints), configuration (trainer), execution state, and
    outputs (result model, weights, checkpoints). It manages the training
    lifecycle from initialization through completion and tracks metrics.

    They are owned by Solutions and own the result_weights and result_checkpoints.

    Note: input models and datasets should likely become a map of values.
    """

    def __init__(
        self,
        name=None,
        model=None,
        dataset=None,
        validation=None,
        test=None,
        checkpoint=None,
        result_model=None,
        result_weights=None,
        result_checkpoints=None,
        solution=None,
        externals=None,
        metric=1.0,
        epochs=0,
        uri=None,
        author=None,
        version=None,
        infrastructure=None,
    ):
        """Initialize the Run with training components and configuration."""
        super(Run, self).__init__(
            name=name,
            externals=externals,
            author=author,
        )

        # references
        self.add_property("model", Model, model, member=False, direction=IN)
        self.add_property("dataset", Dataset, dataset, member=False, direction=IN)
        self.add_property("validation", Dataset, validation, member=False, direction=IN)
        self.add_property("test", Dataset, test, member=False, direction=IN)
        self.add_property(
            "checkpoint",
            Checkpoint,
            checkpoint,
            member=False,
            direction=IN,
        )
        self.add_property("solution", Solution, solution, member=False, direction=IN)
        self.add_property("version", Version, version, direction=IN)
        self.add_property("uri", URI, uri, direction=IN)  # where are things saved to
        self.add_property(
            "infrastructure",
            Infrastructure,
            infrastructure,
            default=Infrastructure.UNKNOWN,
            direction=IN,
        )

        # members
        self.add_property("metric", float, metric, direction=OUT)
        self.add_property("epochs", int, epochs, direction=OUT)  # how many ran epochs
        self.add_property(
            "result_checkpoints",
            [Checkpoint],
            result_checkpoints,
            member=True,
            direction=OUT,
        )
        self.add_property(
            "result_weights", [Weights], result_weights, member=True, direction=OUT
        )
        self.add_property(
            "result_model", Model, result_model, member=True, direction=OUT
        )

    def create_weights(self, object_type=None, **kwargs):
        """Construct weights, add it to the run and return"""
        if object_type is None:
            object_type = Weights
        weights = object_type(**kwargs)
        weights.parent = self
        weights.metric = self.metric
        if kwargs.get("name") is None:
            weights.name = weights.default_name()
        self.result_weights.append(weights)
        return self.result_weights

    def create_checkpoint(self, object_type=None, **kwargs):
        """Construct a checkpoint, add it to the run and return"""
        if object_type is None:
            object_type = Checkpoint
        checkpoint = object_type(**kwargs)
        checkpoint.parent = self
        checkpoint.epoch = self.epochs
        checkpoint.metric = self.metric
        if kwargs.get("name") is None:
            checkpoint.name = checkpoint.default_name()
        self.add_result_checkpoints([checkpoint])
        return checkpoint

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Run"


class ProvisionStatus(enum.IntEnum):

    INVALID = 0
    REVIEW = 1
    ACTIVE = 2
    REVOKED = 3

    def __repr__(self):
        return self.name.upper()


class License(Entity):
    """
    Entity representing a license for data or model usage.

    The License entity encapsulates  terms, parties, validity periods,
    and jurisdictional information for licensing agreements. It tracks which
    models and datasets are governed by this license and provides derivative
    relationship queries.

    Licenses are shared and are fundamental entities owned by the store.
    """

    def __init__(
        self,
        name=None,
        version=None,
        parties=None,
        start=None,
        finish=None,
        date=None,
        jurisdictions=None,
        externals=None,
        uri=None,
        grants=None,
        excludes=None,
        requires=None,
        permitted_uses=None,
        excluded_uses=None,
        status=ProvisionStatus.ACTIVE,
        explicit=None,
        notes=None,
        spdx=None,
    ):
        """Initialize the License with terms and validity periods."""
        super(License, self).__init__(name=name, externals=externals)

        # references
        self.add_property(
            "grants",
            [Right],
            grants,
            member=False,
            direction=IN,
        )
        self.add_property(
            "excludes",
            [Right],
            excludes,
            member=False,
            direction=IN,
        )
        self.add_property(
            "requires",
            [Right],
            requires,
            member=False,
            direction=IN,
        )
        self.add_property(
            "excluded_uses",
            [Use],
            excluded_uses,
            member=False,
            direction=IN,
        )
        self.add_property(
            "permitted_uses",
            [Use],
            permitted_uses,
            member=False,
            direction=IN,
        )

        # members
        self.add_property("spdx", str, spdx)
        self.add_property("version", Version, version)
        self.add_property("date", Datetime, date)
        self.add_property("start", Datetime, start)
        self.add_property("finish", Datetime, finish)
        self.add_property("revoked", Datetime, None)
        self.add_property("uri", URI, uri)
        self.add_property("status", ProvisionStatus, status)
        self.add_property("notes", [str], notes)
        self.add_property("explicit", bool, explicit)
        self.add_property("parties", [Party], parties, member=False, direction=IN)
        self.add_property(
            "jurisdictions", [Jurisdiction], jurisdictions, member=False, direction=IN
        )

        if not date:
            self.date = Datetime()

    @property
    def permits(self):
        required = set(self.requires)
        granted = set(self.grants)
        return list(granted | required)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "License"

    def is_permitted(self, rights):
        """
        Check rights list is permitted by the license
        Note: the license may grant more rights than being asked for

        2 methods for checking if rights are permitted:
        * What is not explicitly denied is implicitly allowed - permissive
        * What is not explicitly allowed is implicitly denied - restrictive

        If being explicit - all rights MUST be present in what is granted by the license
        Required rights must always be present in given rights list
        Excluded rights must always be absent from the rights list
        """

        # license must be active
        if not self.is_active():
            return False

        # an empty rights list is a valid input as it may pass
        if rights is None:
            rights = set()

        # make our list properties into sets
        rights = set(rights)
        required = set(self.requires)
        grants = set(self.grants)
        excluded = set(self.excludes)

        # rights must be expliclty granted if the license is restrictive
        if self.explicit:
            if not rights.issubset(grants):
                return False

        # all requires must be present
        if not required.issubset(rights):
            return False

        # all rights must not be in excludes
        if not rights.isdisjoint(excluded):
            return False

        # all good
        return True

    def is_valid(self):
        """Is this license a coherent valid license"""

        # time is invalid
        if self.start is not None and self.finish is not None:
            if self.start == self.finish:
                return False

        # what is granted and what is excluded must be mutally exclusive
        if not set(self.excludes).isdisjoint(set(self.requires) | set(self.grants)):
            return False

        return True

    def is_compatible(self, other_license):
        """
        A license is compatible if it doesn't permit what this license excludes

        If this license is explicit - then the other license must permit at least
        what this license permits
        """

        # licenses must be active
        if not self.is_active():
            return False
        if not other_license.is_active(location=self.location, party=self.party):
            return False

        # if this license is explict, then the other license must permit what we permit
        if self.explicit:
            if not set(self.other_license.permits).issubset(set(self.permits)):
                return False

        # requires and excludes must be mutually exclusive
        if not set(self.permits).isdisjoint(set(other_license.excludes)):
            return False
        if not set(self.excludes).isdisjoint(set(other_license.permits)):
            return False

        return True

    def within_lifetime(self, time=None):
        if time is None:
            time = Datetime()
        if self.start is not None and time < self.start:
            return False
        if self.finish is not None and time >= self.finish:
            return False
        return True

    def in_jurisdication(self, location):
        if len(self.jurisdictions) == 0:  # no specified jurisdiction
            return True
        for j in self.jurisdictions:
            if location == j or location in j.regions:
                return True
        return False

    def valid_party(self, party):
        return party in self.parties

    def is_active(self, time=None, party=None, location=None):
        """License is internally valid, not revoked, within lifetime and from this jurisdiction"""
        if not self.is_valid():
            return False
        if self.is_revoked():
            return False
        if party is not None:
            if not self.with_party(party=party):
                return False
        if location is not None:
            if not self.in_jurisdication(location=location):
                return False
        if time is not None:
            if not self.within_lifetime(time=time):
                return False
        return True

    def is_revoked(self):
        return self.status == ProvisionStatus.REVOKED

    def revoke(self, timestamp=None):
        if not self.is_revoked():
            if timestamp is None:
                timestamp = Datetime()
            self.revoked = timestamp
            self.status = ProvisionStatus.REVOKED


class DeliveryLevel(enum.IntEnum):
    """
    Where the results of a model are permitted to go
    """

    INVALID = 0
    NONE = 1  # No delivery to anyone, testing only
    ASSISTIVE = 2  # Not in the output, but used as part of production
    INTERNAL = 3  # In the output but only given to another dept
    CLIENT = 4  # In the output, delievery to client, maybe not in the final show
    FINAL = 5  # Delivery as part of the actual show

    def __str__(self):
        return self.name.upper()


class Persistence(enum.IntEnum):
    """
    How the results are stored
    """

    INVALID = 0
    BUSINESS_OPS = 1  # not used in production assets
    PRODUCTION_USE = 2  # in production but not persistent
    TRANSFORMATIONAL = 3  # results are stored and reworked

    def __str__(self):
        return self.name.upper()


class Approval(Entity):
    """
    Approvals for artifacts at a facility, usually pertaining to a context
    and set of uses.

    Approvals can also require or exclude certain rights, which can be a way
    to override the rights on existing licenses for the artifacts to a more
    strict setting - eg. no fine-tuning, even when fine-tuning is permitted
    in the model's licenses
    """

    def __init__(
        self,
        name=None,
        artifacts=None,
        purpose=None,
        contexts=None,
        infrastructures=None,
        delivery=None,
        persistence=None,
        permitted_uses=None,
        excluded_uses=None,
        licenses=None,
        permitted_rights=None,
        excluded_rights=None,
        approved_by=None,
        approved_date=None,
        start=None,
        finish=None,
        status=ProvisionStatus.ACTIVE,
        tools=None,
        notes=None,
        externals=None,
        derivatives_approved=False,
        jurisdictions=None,
    ):
        super(Approval, self).__init__(name=name, externals=externals)

        # inputs
        self.add_property(
            "approved_by", [Party], approved_by, member=False, direction=IN
        )
        self.add_property(
            "artifacts", [Artifact], artifacts, member=False, direction=IN
        )
        self.add_property("contexts", [Context], contexts, member=False, direction=IN)
        self.add_property(
            "infrastructures", [Infrastructure], infrastructures, direction=IN
        )
        self.add_property(
            "delivery",
            DeliveryLevel,
            delivery,
            default=DeliveryLevel.FINAL,  # MOST restrictive
        )
        self.add_property("persistence", Persistence, persistence, direction=IN)
        self.add_property("purpose", str, purpose, direction=IN)
        self.add_property("notes", [str], notes, direction=IN)
        self.add_property("approved_date", Datetime, approved_date, direction=IN)
        self.add_property("start", Datetime, start, direction=IN)
        self.add_property("finish", Datetime, finish, direction=IN)
        self.add_property(
            "status",
            ProvisionStatus,
            status,
            default=ProvisionStatus.ACTIVE,
            direction=IN,
        )
        self.add_property(
            "derivatives_approved", bool, derivatives_approved, direction=IN
        )
        self.add_property(
            "permitted_uses", [Use], permitted_uses, member=False, direction=IN
        )
        self.add_property(
            "excluded_uses", [Use], excluded_uses, member=False, direction=IN
        )
        self.add_property("licenses", [License], licenses, member=False, direction=IN)
        self.add_property(
            "permitted_rights", [Right], permitted_rights, member=False, direction=IN
        )
        self.add_property(
            "excluded_rights", [Right], excluded_rights, member=False, direction=IN
        )
        self.add_property("tools", [Tool], tools, member=False, direction=IN)
        self.add_property(
            "infrastructures",
            [Infrastructure],
            infrastructures,
            member=False,
            direction=IN,
        )
        self.add_property(
            "jurisdictions", [Jurisdiction], jurisdictions, member=False, direction=IN
        )

    @classmethod
    def category(cls):
        return "Approval"

    def is_active(self):
        return self.status == ProvisionStatus.ACTIVE

    def permits_uses(self, uses):
        return all(self._permits_use(use) for use in uses)

    def _permits_use(self, use):
        if use in self.excluded_uses:
            return False
        if use in self.permitted_uses:
            return True
        if use.specializations:
            for child in use.specializations:
                if self._permits_use(child):
                    return True
        return False

    def permits_context(self, context):
        if context is None:
            return False
        return any(
            context.path == c.path or c.path in context.path.parents
            for c in self.contexts
        )

    def permits_infrastructure(self, infrastructure):
        # Can be run anywhere
        if not self.infrastructures:
            return True
        tiered = range(Infrastructure.LOCAL, Infrastructure.REMOTE_MULTI + 1)
        for permitted in self.infrastructures:
            if infrastructure == permitted:
                return True
            # Tiered comparison if possible
            if (
                infrastructure in tiered
                and permitted in tiered
                and infrastructure <= permitted
            ):
                return True
        return False

    def permits_delivery(self, delivery):
        if delivery == DeliveryLevel.INVALID:
            return False
        if self.delivery == DeliveryLevel.INVALID:
            return False
        if delivery is None:
            return False
        if self.delivery is None:
            return True
        return delivery <= self.delivery

    def permits_rights(self, rights):
        """
        Check rights list is permitted by the approval

        When permitted rights are declared, they are explicit and all
        rights must be part of what's permitted. But when they are undeclared,
        any rights are allowed

        Excluded rights must always be absent from the rights list
        """
        # make our list properties into sets
        rights = set(rights or [])
        permitted = set(self.permitted_rights or [])
        excluded = set(self.excluded_rights or [])

        # all rights must not be in excludes
        if not rights.isdisjoint(excluded):
            return False

        # empty permissions means open
        if not permitted:
            return True

        # when permissions are declared, all rights must be explicitly permitted
        if not rights.issubset(permitted):
            return False

        # all good
        return True

    def permits_jurisdiction(self, jurisdiction):
        if len(self.jurisdictions) == 0:  # no specified jurisdiction
            return True
        for j in self.jurisdictions:
            if jurisdiction == j or jurisdiction in j.regions:
                return True
        return False


class Tool(Entity):
    def __init__(
        self,
        name=None,
        description=None,
    ):
        super(Tool, self).__init__(name=name)
        self.add_property("description", str, description)

    @classmethod
    def category(cls):
        return "Tool"


class Use(Entity):
    def __init__(
        self,
        name=None,
        aliases=None,
        description=None,
        specializations=None,
    ):
        super(Use, self).__init__(name=name, aliases=aliases)
        self.add_property("description", str, description)
        self.add_property("specializations", [Use], specializations, direction=OUT)

    @classmethod
    def category(cls):
        return "Use"


class Context(Entity):
    def __init__(
        self,
        name=None,
        string=None,
        show=None,
        sequence=None,
        shot=None,
        parents=None,
    ):
        super(Context, self).__init__(name)
        self.add_property("string", str, string)
        self.add_property("show", str, show)
        self.add_property("sequence", str, sequence)
        self.add_property("shot", str, shot)
        self.add_property("parents", [Context], parents, member=False, direction=IN)

    @classmethod
    def category(cls):
        return "Context"

    @property
    def path(self):
        return Path(self.string)

    def __str__(self):
        return self.string


class Parameters(Entity):

    @classmethod
    def category(cls):
        return "Parameters"


class Inference(Entity):
    """
    Entity representing a model inference execution and results.

    The Inference entity captures the execution of a trained model on input
    data, including the model, weights used, performance metrics, and output
    results. It provides provenance tracking for inference operations.

    This is the bridge between the training sessions and the on-disk assets
    we use in production. There will likely be a large volume of these inferences.

    Inferences are fundamental entities, owned by the store.
    """

    def __init__(
        self,
        name=None,
        context=None,
        model=None,
        weights=None,
        inputs=None,
        outputs=None,
        metric=1.0,
        externals=None,
        solution=None,
        session=None,
        infrastructure=None,
        author=None,
        caller=None,
        parameters=None,
        use=None,
        approval=None,
        functions=None,
    ):
        """Initialize the Inference with model, weights, and results."""
        super(Inference, self).__init__(
            name=name,
            externals=externals,
            author=author,
        )

        # inputs
        self.add_property(
            "model",
            Model,
            model,
            member=False,
            direction=IN,
            description="The specific model",
        )
        self.add_property(
            "functions",
            [Function],
            functions,
            member=False,
            direction=IN,
            description="Replacements to portions of the model",
        )
        self.add_property(
            "inputs",
            Dataset,
            inputs,
            member=False,
            direction=IN,
        )
        self.add_property(
            "weights",
            [Weights],
            weights,
            member=False,
            direction=IN,
        )
        self.add_property(
            "solution",
            Solution,
            solution,
            member=False,
            direction=IN,
        )
        self.add_property(
            "session",
            Session,
            session,
            member=False,
            direction=IN,
            description="The session that ran this inference",
        )
        self.add_property(
            "infrastructure",
            Infrastructure,
            infrastructure,
            default=Infrastructure.UNKNOWN,
            direction=IN,
            description="Where the inference was ran",
        )
        self.add_property(
            "parameters",
            Parameters,
            parameters,
            direction=IN,
            description="The inference parameters",
        )
        self.add_property(
            "approval",
            Approval,
            approval,
            direction=IN,
            description="The approval under which this inference was ran",
        )
        self.add_property(
            "context",
            Context,
            context,
            direction=IN,
            description="The specific context this inference was ran",
        )
        self.add_property(
            "use",
            Use,
            use,
            direction=IN,
            description="The specific use this inference was ran",
        )

        # outputs
        self.add_property("outputs", Dataset, outputs, member=False, direction=OUT)
        self.add_property("metric", float, metric, direction=OUT)
        self.add_property("caller", str, caller, direction=OUT)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Inference"


class Artifact(Entity, ABC):
    """
    Abstract base class for licensed digital artifacts.

    The Artifact class provides a foundation for managing digital assets with
    licensing, authorship, and provenance tracking. Artifacts are immutable -
    identity is the name plus the creation time, and an altered artifact is a
    new entity linked back through ancestors. Each artifact can have an
    equivalent variant - the same content in a differing format, for example an
    ONNX representation of a PyTorch model.
    """

    def __init__(
        self,
        name=None,
        uri=None,
        ancestors=None,
        includes=None,
        variants=None,
        checksum=None,
        version=None,
        licenses=None,
        origin=None,
        location=None,
        author=None,
        context=None,
        tags=None,
        dependencies=None,
        externals=None,
        solution=None,
        infrastructure=Infrastructure.UNKNOWN,
        delivery=None,
        description=None,
    ):
        """Initialize the Artifact with metadata and relationships."""
        super(Artifact, self).__init__(
            name=name,
            externals=externals,
            author=author,
        )

        # inputs
        self.add_property("licenses", [License], licenses, member=False, direction=IN)
        self.add_property("tags", [Tag], tags, member=False, direction=IN)
        self.add_property(
            "ancestors", [Artifact], ancestors, member=False, direction=IN
        )
        self.add_property("includes", [Artifact], includes, member=False, direction=IN)
        self.add_property("origin", Party, origin, member=False, direction=IN)
        self.add_property(
            "location", Jurisdiction, location, member=False, direction=IN
        )
        self.add_property("version", Version, version, required=True, direction=IN)
        self.add_property("solution", Solution, solution, member=False, direction=IN)
        self.add_property(
            "context",
            Context,
            context,
            direction=IN,
            description="The context this artifact belongs to",
        )
        self.add_property("delivery", DeliveryLevel, delivery, direction=IN)
        self.add_property(
            "dependencies",
            [Package],
            dependencies,
            direction=IN,
            description="What packages this might need in the env",
        )

        # outputs
        self.add_property(
            "uri",
            URI,
            uri,
            required=True,
            direction=OUT,
            description="Data location in the asset manager",
        )
        self.add_property(
            "checksum",
            str,
            checksum,
            required=True,
            direction=OUT,
            description="Optional hash of the artifact",
        )
        self.add_property(
            "variants",
            [Artifact],
            variants,
            member=True,
            direction=OUT,
            description="Provenance equivalent versions",
        )
        self.add_property(
            "infrastructure",
            Infrastructure,
            infrastructure,
            default=Infrastructure.UNKNOWN,
            direction=OUT,
            description="Where this artifact is hosted",
        )
        self.add_property(
            "description",
            str,
            description,
            required=True,
            direction=OUT,
            description="Summary of what this is",
        )

    def set_solution(self, solution):
        """Add artifacts only if is_compliant"""
        if solution.is_compliant([self]):
            self.solution = solution  # it points backward for scaling
            return True
        return False

    @property
    def key(self):
        """
        Override key to use URI for assets - which are unique
        """
        return self.uri if self.uri is not None else super(Artifact, self).key


class Resource(Artifact):
    def __init__(
        self,
        name=None,
        uri=None,
        author=None,
        version=None,
        licenses=None,
        context=None,
        delivery=None,
        tags=None,
        ancestors=None,
        variants=None,
        externals=None,
        infrastructure=None,
    ):
        super(Resource, self).__init__(
            name=name,
            uri=uri,
            version=version,
            author=author,
            licenses=licenses,
            tags=tags,
            context=context,
            ancestors=ancestors,
            variants=variants,
            externals=externals,
            infrastructure=infrastructure,
            delivery=delivery,
        )

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Resource"


class Function(Artifact):
    """
    A functional subsystem
    """

    def __init__(
        self,
        name=None,
        context=None,
        uri=None,
        version=None,
        licenses=None,
        origin=None,
        author=None,
        input_names=None,
        input_types=None,
        output_names=None,
        output_types=None,
        dependencies=None,
        ancestors=None,
        variants=None,
        externals=None,
        infrastructure=None,
        delivery=None,
        description=None,
    ):
        """Initialize the Model with type specifications and metadata."""
        super(Function, self).__init__(
            name=name,
            context=context,
            uri=uri,
            version=version,
            licenses=licenses,
            origin=origin,
            author=author,
            dependencies=dependencies,
            ancestors=ancestors,
            variants=variants,
            externals=externals,
            infrastructure=infrastructure,
            delivery=delivery,
            description=description,
        )

        # members
        self.add_property(
            "input_names",
            [str],
            input_names,
            direction=IN,
        )
        self.add_property(
            "input_types",
            [Type],
            input_types,
            default=[Type(type_class=Asset)],
            direction=IN,
        )
        self.add_property(
            "output_names",
            [str],
            output_names,
            direction=IN,
        )
        self.add_property(
            "output_types",
            [Type],
            output_types,
            default=[Type(type_class=Asset)],
            direction=IN,
        )

    @classmethod
    def category(cls):
        return "Function"


class Model(Function):
    """
    Entity representing a machine learning model artifact.

    The Model class extends Artifact to represent ML models with input/output
    type specifications, performance metrics, and dataset associations. It
    tracks model lineage and provides queries for related training runs.

    Models are a fundamental type and owned by the store, though they can be
    referenced by solutions.
    """

    def __init__(
        self,
        name=None,
        model_id=None,
        context=None,
        uri=None,
        version=None,
        licenses=None,
        origin=None,
        author=None,
        input_names=None,
        input_types=None,
        output_names=None,
        output_types=None,
        dependencies=None,
        ancestors=None,
        variants=None,
        externals=None,
        infrastructure=None,
        delivery=None,
        description=None,
    ):
        """Initialize the Model with type specifications and metadata."""
        super(Model, self).__init__(
            name=name,
            context=context,
            uri=uri,
            version=version,
            licenses=licenses,
            origin=origin,
            author=author,
            dependencies=dependencies,
            ancestors=ancestors,
            variants=variants,
            externals=externals,
            infrastructure=infrastructure,
            delivery=delivery,
            input_names=input_names,
            input_types=input_types,
            output_names=output_names,
            output_types=output_types,
            description=description,
        )

        # members
        self.add_property("model_id", str, model_id, required=True, direction=OUT)
        self.add_property("metric", float, 1.0, required=True, direction=OUT)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Model"


class Checkpoint(Artifact):
    """
    Entity representing a model checkpoint artifact.

    The Checkpoint class extends Artifact to represent saved model states
    during training. Checkpoints capture model parameters at specific points
    in training and can be used to resume training or for inference.

    Checkpoints are owned by runs.
    """

    def __init__(
        self,
        name=None,
        context=None,
        uri=None,
        model=None,
        author=None,
        version=None,
        licenses=None,
        dependencies=None,
        externals=None,
        metric=1.0,
        epoch=0,
        infrastructure=None,
        delivery=None,
    ):
        """Initialize the Checkpoint with model and run associations."""
        super(Checkpoint, self).__init__(
            name=name,
            context=context,
            uri=uri,
            version=version,
            licenses=licenses,
            dependencies=dependencies,
            externals=externals,
            infrastructure=infrastructure,
            author=author,
            delivery=delivery,
        )

        # externals
        self.add_property("model", Model, model, member=False, direction=IN)

        # members
        self.add_property("metric", float, metric, required=True, direction=OUT)
        self.add_property("epoch", int, epoch, direction=OUT)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Checkpoint"


class Weights(Artifact):
    """
    Entity representing trained model weights artifact.

    The Weights class extends Artifact to represent trained neural network
    parameters or model weights. These are typically the result of training
    runs and can be loaded into models for inference or further training.

    Weights created by runs are owned by them, otherwise they are fundamental
    entities owned by the store.
    """

    def __init__(
        self,
        name=None,
        context=None,
        uri=None,
        author=None,
        version=None,
        licenses=None,
        origin=None,
        model=None,
        metric=1.0,
        epoch=0,
        dependencies=None,
        externals=None,
        infrastructure=None,
        delivery=None,
    ):
        """Initialize the Weights with model association and performance metric."""
        super(Weights, self).__init__(
            name=name,
            context=context,
            uri=uri,
            version=version,
            licenses=licenses,
            origin=origin,
            author=author,
            dependencies=dependencies,
            externals=externals,
            infrastructure=infrastructure,
            delivery=delivery,
        )

        # references)
        self.add_property("model", Model, model, member=False, direction=IN)

        # members
        self.add_property("metric", float, metric, required=True, direction=OUT)
        self.add_property("epoch", int, epoch, direction=OUT)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Weights"


class Group(Entity):
    """
    A group of entities
    """

    def __init__(
        self,
        name=None,
        context=None,
        items=None,
        externals=None,
    ):
        """Initialize"""
        super(Group, self).__init__(
            name=name,
            context=context,
            externals=externals,
        )
        self.add_property("items", [Entity], items, member=False, direction=IN)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Group"

    def __len__(self):
        return len(self.items)

    def __getitem__(self, key):
        return self.items[key]

    def __setitem__(self, key, value):
        self.items[key] = value


class Dataset(Artifact):
    """
    This is a mulitpurpose dataset class to represent a set of items
    for training or inference.

    I can be either:
    * A list of assets which it owns entirely
    * A list of references to other datasets which it pulls it's assets from
    * A URI which defers assets to a subclass, in which case the asset list is empty

    These are separate because the source & deriviatives vary depending
    on which it uses - having a flat list of polymorphic items would result
    in akward provenance tracing, where the item type would indiciate which
    direction you would trace.
    """

    def __init__(
        self,
        name=None,
        context=None,
        uri=None,
        version=None,
        licenses=None,
        origin=None,
        author=None,
        assets=None,
        datasets=None,
        dependencies=None,
        externals=None,
        infrastructure=None,
        delivery=None,
        description=None,
    ):
        """Initialize the Dataset with items and metadata."""
        super(Dataset, self).__init__(
            name=name,
            context=context,
            uri=uri,
            version=version,
            licenses=licenses,
            origin=origin,
            author=author,
            dependencies=dependencies,
            externals=externals,
            infrastructure=infrastructure,
            delivery=delivery,
            description=description,
        )

        # properties
        self.add_property(
            "source_datasets", [Dataset], datasets, member=False, direction=IN
        )
        self.add_property(
            "source_assets",
            [Asset],
            assets,
            member=False,
            direction=IN,
        )
        self.add_property(
            "derivative_datasets",
            [Dataset],
            None,
            member=False,
            direction=OUT,
        )
        self.add_property(
            "derivative_assets",
            [Asset],
            None,
            member=False,
            direction=OUT,
        )

        # proxies
        self._assets = self.source_assets
        self._datasets = self.source_datasets

    @property
    def sources(self):
        return self.source_assets + self.source_datasets

    @property
    def derivatives(self):
        return self.derivative_assets + self.derivative_datasets

    @property
    def datasets(self):
        return self._datasets

    def add_datasets(self, datasets):
        self._datasets.extend(datasets)

    def remove_datasets(self, datasets):
        self._datasets = [d for d in self._datasets if d not in datasets]

    @property
    def assets(self):
        return self._assets

    def add_assets(self, assets):
        self._assets.extend(assets)

    def remove_assets(self, assets):
        self._assets = [a for a in self._assets if a not in assets]

    def set_as_source(self, source=True):
        if source:
            self.derivative_assets.extend(self.source_assets)
            self.derivative_datasets.extend(self.source_datasets)
            self.source_assets = []
            self.source_datasets = []
            self._assets = self.derivative_assets
            self._datasets = self.derivative_datasets
        else:
            self.source_assets.extend(self.derivative_assets)
            self.source_datasets.extend(self.derivative_datasets)
            self.derivative_assets = []
            self.derivative_datasets = []
            self._assets = self.source_assets
            self._datasets = self.source_datasets

    def clear(self):
        self.derivative_assets = []
        self.derivative_datasets = []
        self.source_assets = []
        self.source_datasets = []

    def __getitem__(self, index):
        if isinstance(index, int):
            return self.assets[index]
        return super(Dataset, self).__getitem__(index)

    def __iter__(self):
        """
        Create an iterator that iterates over the assets then the datasets depth first
        Note that if there are assets - each asset row is paired with a None
        """
        dataset_iterators = []
        for dataset in self.datasets:
            dataset_iterators.append(dataset.__iter__())
        asset_iterator = PaddedTableIterator(
            self.assets, 0
        )  # need to return rows of asset lists
        return RowMajorIterator([asset_iterator] + dataset_iterators)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Dataset"


class Watermark(Entity):
    """
    Representation of a provenance watermark embedded into an asset
    These hold arbitrary POD properties
    """

    def __init__(
        self,
        name=None,
    ):
        super(Watermark, self).__init__(name=name)
        # TODO : make entry list 'native' in some way
        self.add_property("entry_names", [str])

    def add_entry(self, name, value):
        if not value.__class__ in [str, int, float]:
            raise RMTCException(
                f"Failed to add watermark entry {name} as {value} is not a POD type"
            )
        self.add_property(name, value.__class__, value, member=True)
        self.add_entry_names([name])

    @property
    def entries(self):
        props = []
        for name in self.entry_names:
            props.append(self.properties[name])
        return props

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Watermark"


class Asset(Artifact):
    """
    Entity representing a data asset or file artifact.

    The Asset class extends Item to represent individual data files, images,
    documents, or other digital assets. Assets can be standalone or produced
    by inference operations, providing flexible data management capabilities.

    Assets are volatile during training and deleted shortly after creation,
    during inference, assest are persistant and owned by the inference.

    Note: though assets derive from artifact for the purpose of managing
    within the entity structure, they cannot be pushed or pulled from the database
    """

    def __init__(
        self,
        name=None,
        context=None,
        uri=None,
        version=None,
        licenses=None,
        origin=None,
        author=None,
        dependencies=None,
        externals=None,
        watermarks=None,
        infrastructure=None,
        delivery=None,
    ):
        """Initialize the Asset with optional inference association."""
        super(Asset, self).__init__(
            name=name,
            context=context,
            uri=uri,
            version=version,
            licenses=licenses,
            origin=origin,
            author=author,
            dependencies=dependencies,
            externals=externals,
            infrastructure=infrastructure,
            delivery=delivery,
        )
        self.add_property("watermarks", [Watermark], watermarks, direction=OUT)

    @classmethod
    def category(cls):
        """Get the entity type name."""
        return "Asset"
