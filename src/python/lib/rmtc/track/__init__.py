# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

"""
The basic System & DOM classes, these specify how all the sub components
come together.
"""

import enum

from rmtc.track.entities import (
    Jurisdiction,
    Party,
    Right,
    Session,
    Model,
    Resource,
    Dataset,
    License,
    Asset,
    Weights,
    Checkpoint,
    Run,
    Solution,
    Inference,
    Group,
    Approval,
    Use,
    Context,
    DeliveryLevel,
)
from rmtc.track.store import StoreMessage
from rmtc.system import RMTCException, Broadcaster, ComplianceMode


class TrackingMessage(enum.IntEnum):

    INVALID = 0
    CLEARED = 1
    PULLED = 2
    PUSHED = 3
    SYNCED = 4
    DELETED = 5
    FETCHED = 6
    CREATED = 7
    UPDATED = 8
    ADDED = 9
    REMOVED = 10


class Tracking:
    """
    This class provides the primary entry point for RMTC and abstracts some of the
    processes for training, inference and storage.

    It manages connections to data stores and provides methods for database operations
    on various entity types.

    The storage system has been abstracted, some elements like password & user may
    not be applicable for all classes of storage (e.g. a file)
    """

    def __init__(
        self,
        store,
        objects,
        factory,
        secrets,
        log,
        jurisdiction=None,
        party=None,
        tracer=None,
        asset_manager=None,
        publisher=None,
        watermarkers=None,
        compliance_settings=None,
        classifiers=None,
        filters=None,
    ):
        # quick check for essentials required to run at all
        if log is None:
            raise RMTCException("Invalid log - can't init")
        if store is None:
            raise RMTCException("Invalid store - can't init system")
        if objects is None:
            raise RMTCException("Invalid objects - can't init")
        if factory is None:
            raise RMTCException("Invalid factory - can't init")
        if secrets is None:
            raise RMTCException("Invalid secrets - can't init")

        # optionals - warn if missing as some functionality will be invalid
        if asset_manager is None:
            log.debug("Invalid asset manager")
        if publisher is None:
            log.debug("Invalid publisher")
        if party is None:
            log.debug("Invalid party")
        if tracer is None:
            log.debug("Invalid tracer")
        if watermarkers is None:
            log.debug("Invalid watermarkers")
        if filters is None:
            log.debug("Invalid filters")
        if compliance_settings is None:
            log.debug("Invalid compliance settings")
        if classifiers is None:
            log.debug("Invalid classifiers")

        # store
        self._asset_manager = asset_manager
        self._publisher = publisher
        self._tracer = tracer
        self._store = store
        self._secrets = secrets
        self._log = log
        self._factory = factory
        self._objects = objects
        self._watermarkers = watermarkers or []
        self._filters = filters or []
        self._jurisdiction = jurisdiction  # where this tracking instance is invoked
        self._party = party  # which organisation invoked this tracking instance
        self._compliance_settings = compliance_settings
        self._classifiers = classifiers
        self._broadcaster = Broadcaster()

        # listen to the store and add entities to the DOM
        self._store.broadcaster.add(
            StoreMessage.ADDED,
            lambda entities: self.add_entities(entities),
        )
        self._store.broadcaster.add(
            StoreMessage.REMOVED,
            lambda entities: self.remove_entities(entities),
        )

    def is_valid(self):
        if not self.has_credentials():
            return False
        try:
            if self.open() is None:
                return False
        except Exception as ex:  # pylint: disable=broad-exception-caught
            self._log.debug(ex)
            return False
        return True

    def has_credentials(self):
        username = self._secrets.get_secret("RMTC_USER")
        password = self._secrets.get_secret("RMTC_PW")
        if not username or len(username) == 0:
            return False
        if not password or len(password) == 0:
            return False
        return True

    @property
    def mode(self):
        return self._mode

    @property
    def factory(self):
        return self._factory

    @property
    def tracer(self):
        return self._tracer

    @property
    def store(self):
        return self._store

    @property
    def objects(self):
        return self._objects

    @property
    def log(self):
        return self._log

    @property
    def broadcaster(self):
        return self._broadcaster

    @property
    def publisher(self):
        return self._publisher

    def watermark(self, entities):
        for watermark in self._watermarkers:
            if watermark.is_supported(entities):
                watermark(entities)
        return True

    def open(self):
        """Open a connection to the data store."""
        connection = self._store.connect(
            username=self._secrets.get_secret("RMTC_USER"),
            password=self._secrets.get_secret("RMTC_PW"),
        )
        if connection is None:
            raise RMTCException("Unable to open connection")
        return connection

    def clear(self):
        """Clear all local DOM objects - not persistent."""
        self._objects.clear()
        self._store.clear()
        self._broadcaster(TrackingMessage.CLEARED, [])

    def pull(self, entities=None, force=False):
        """Pull all objects from the data store into the DOM. Slow."""

        # TODO: need to check if DB has an updated, force ALWAYS syncs

        # get list to manage
        objs = []
        if entities is None:
            # collect all the entities and recurse down the tree
            objs = self._objects.get(recurse=True)
        else:
            objs = entities
        if force:
            for entity in objs:
                entity.mark_for_sync()

        # create connection
        connection = self.open()
        if connection is None:
            return []
        synced = connection.sync(objs)  # syncs only marked items
        connection.close()

        # filter for non-tracked entities
        objs = [entity for entity in objs if entity.is_tracked()]

        # notify
        if len(synced) > 0:
            self.log.info(f"Pulled: {len(synced)}")
            self.log.debug(f"Entities pulled: {synced}")
        self._broadcaster(TrackingMessage.PULLED, synced)
        self._broadcaster(TrackingMessage.SYNCED, synced)

        return synced

    def push(self, entities=None, force=False):
        """Push all objects to the data store. Should only push the updated data"""

        # create a connection
        connection = self.open()
        if connection is None:
            return []
        objs = []
        if entities is None:
            # collect all the entities and recurse down the tree
            objs = self._objects.get(recurse=True)
        else:
            objs = entities
        if force:
            for entity in objs:
                entity.mark_for_update()

        # filter for non-tracked entities
        objs = [entity for entity in objs if entity.is_tracked()]

        # do it
        created = connection.create(objs)  # creates items that don't exist in store
        updated = connection.update(objs)  # updates only marked items
        deleted = connection.delete(objs)  # deletes only marked items

        # remove entities from the DOM
        self.objects.remove(deleted)
        connection.close()

        # log & broadcast
        pushed = list(set(created + updated + deleted))
        if len(pushed) > 0:
            self.log.info(f"Pushed: {len(pushed)}")
            self.log.debug(f"Entities pushed: {pushed}")
        self._broadcaster(TrackingMessage.PUSHED, pushed)
        self._broadcaster(TrackingMessage.CREATED, created)
        self._broadcaster(TrackingMessage.UPDATED, updated)
        self._broadcaster(TrackingMessage.DELETED, deleted)

        return pushed

    def _get(self, connection, entity_ids, sync=True, force=False):
        """Fetch entities from the data store by IDs."""
        entities = connection.fetch(entity_ids)
        if force:
            # Always sync from the DB. This can overwrite local changes.
            # Useful when something needs to rely on DB as source of truth.
            sync = True
            for entity in entities:
                entity.mark_for_sync()
        if sync:
            connection.sync(entities)
        self._broadcaster(TrackingMessage.FETCHED, entities)
        if not force:
            self.add_entities(entities)
        return entities

    def trace_report(self, report, entities):
        report_instance = report(rmtc_system=self)
        return report_instance(entities)

    def trace_sources(self, entity, recurse=True):
        """Get source entities for a given entity recursively."""
        if entity is None:
            raise RMTCException("Entity is none")
        connection = self.open()
        if connection is None:
            raise RMTCException("Connection is none")
        results = self._trace_sources(
            entity=entity, recurse=recurse, connection=connection
        )
        connection.close()
        return results

    def _trace_sources(self, entity, recurse=True, connection=None, visited=None):
        """Get source entities for a given entity recursively."""
        if entity is None:
            raise RMTCException("Entity is none")
        if connection is None:
            raise RMTCException("Connection is none")
        if visited is None:
            visited = set()
        if entity in visited:
            raise RMTCException(f"Cycle in the graph - already visited {entity}")
        visited.add(entity)

        # get list of derivatives
        entities = entity.trace_sources(connection)

        # add to session
        self.add_entities(entities)

        # recurse
        sources = []
        if recurse:
            for child in entities:
                if child in visited:
                    continue
                sources.append(
                    self._trace_sources(
                        entity=child,
                        connection=connection,
                        visited=visited,
                    )
                )
        else:
            sources = [(child, []) for child in entities]

        return (entity, sources)

    def trace_derivatives(self, entity, recurse=True):
        """Get source entities for a given entity recursively."""
        if entity is None:
            raise RMTCException("Entity is none")
        connection = self.open()
        if connection is None:
            raise RMTCException("Connection is none")
        results = self._trace_derivatives(
            entity=entity, recurse=recurse, connection=connection
        )
        connection.close()
        return results

    def _trace_derivatives(self, entity, recurse=True, connection=None, visited=None):
        """Get derivative entities for a given entity recursively."""
        if entity is None:
            raise RMTCException("Entity is none")
        if connection is None:
            raise RMTCException("Connection is none")
        if visited is None:
            visited = set()
        if entity in visited:
            raise RMTCException(f"Cycle in the graph - already visited {entity}")
        visited.add(entity)

        # get list of derivatives
        entities = entity.trace_derivatives(connection)

        # add to session
        self.add_entities(entities)

        # recurse
        derivatives = []
        if recurse:
            for child in entities:
                if child in visited:
                    continue
                derivatives.append(
                    self._trace_derivatives(
                        entity=child,
                        connection=connection,
                        visited=visited,
                    )
                )
        else:
            derivatives = [(child, []) for child in entities]

        return (entity, derivatives)

    def trace_relations(
        self,
        entities,
        relations=None,  # follow specific edges
        categories=None,  # return specific node types
        connection=None,
        force=True,
        limit=None,
    ):
        owns = connection is None
        connection = connection or self.open()
        try:
            lineages_as_id = connection.queries.trace_relations(
                entities, relations=relations, limit=limit
            )
            lineages = {}
            for start_id, lineage_of_ids in lineages_as_id.items():
                lineage = self._get(connection, lineage_of_ids, force=force)
                # post query filter for categories
                if categories:
                    lineage = [l for l in lineage if l.category() in categories]
                lineages[start_id] = lineage
        finally:
            if owns:
                connection.close()
        return lineages

    def classify(
        self,
        classifier_cls,
        weights_list=None,
        approval=None,
        models=None,
        connection=None,
    ):
        """
        Classifies the given set of weights using a given classification system.

        An Approval can also be provided to specify the ceiling for how a model
        can be used, which may add additional information to the classification.
        """
        owns = connection is None
        connection = connection or self.open()

        try:
            classifier = next(
                (c for c in self._classifiers if isinstance(c, classifier_cls)), None
            )
            if classifier is None:
                raise RMTCException(
                    f"Cannot classify by class '{classifier_cls}' - not registered in config"
                )

            model_to_weights = None
            if weights_list is None:
                id_map = connection.queries.get_weights(models, latest=True)
                model_to_weights = {m_id: w_ids[0] for m_id, w_ids, in id_map.items()}
                weights_list = self._get(
                    connection, list(model_to_weights.values()), force=True
                )

            # Get by ordered license lineage by artifact list for performance
            # weights_list = [item[0] for item in weights_approvals]
            relations = [
                "model",  # Model -> Weights, Checkpoint and Run
                "dataset",  # Dataset -> Run
                "checkpoint",  # Checkpoint -> Run (a run that resumed from one)
                "result_weights",  # Run -> Weights
                "result_checkpoints",  # Run -> Checkpoint
                "ancestors",  # parent artifact -> artifact
            ]
            categories = ["Model", "Weights", "Checkpoint", "Dataset", "Asset"]
            lineages = self.trace_relations(
                weights_list,
                relations=relations,
                categories=categories,
                connection=connection,
            )

            weights_by_id = {w.obj_id: w for w in weights_list}
            weights_to_classification = {}
            for weights_id, lineage in lineages.items():
                weights_to_classification[weights_id] = classifier.classify(
                    lineage,
                    weights=weights_by_id.get(weights_id),
                    approval=approval,
                )

            if model_to_weights is None:
                return weights_to_classification

            return {
                model.obj_id: weights_to_classification.get(
                    model_to_weights.get(model.obj_id)
                )
                for model in models
            }
        finally:
            if owns:
                connection.close()

    def is_compliant(
        self,
        artifacts=None,
        rights=None,
    ):
        """
        Checks whether a given action on artifacts and its associated situation respects
        both the licenses pertaining to them.
        """

        if not artifacts:
            raise RMTCException("No artifacts provided to compliance check")

        # Check the lineage using the given artifacts as start nodes
        licenses = self._lineage_licenses(artifacts)
        if not licenses:
            self.log.warning(
                f"None of the artifacts in the lineages of {artifacts} have licenses. "
                "Compliance requires at least an 'Unknown' license."
            )
            return False

        return self._licenses_permit(licenses, rights)

    def is_approved(
        self,
        artifacts=None,
        uses=None,
        rights=None,
        context=None,
        infrastructure=None,
        delivery=DeliveryLevel.FINAL,
        jurisdiction=None,
    ):
        """
        Checks whether a given action on artifacts and its associated situation is approved
        """
        if artifacts is None:
            raise RMTCException("No artifacts given to check approval on")

        # approvals - NOTE: only on models for now
        if self._compliance_settings.mode == ComplianceMode.APPROVALS:
            models = self._approval_subjects(artifacts)
            if models is None:
                return False
            for model in models:
                if not self._is_approved(
                    model,
                    uses=uses,
                    context=context,
                    infrastructure=infrastructure,
                    delivery=delivery,
                    rights=rights,
                    jurisdiction=jurisdiction,
                ):
                    return False
            return True
        raise RMTCException(
            "Cannot check for approval - compliance mode is not set to approval mode"
        )

    def _approval_subjects(self, artifacts):
        models = {}
        for artifact in artifacts:
            if isinstance(artifact, (Weights, Checkpoint)):
                model = artifact.model
                if model is None:
                    self.log.warning(
                        f"{artifact.name} has no model; no approval can apply"
                    )
                    return None
            elif isinstance(artifact, Model):
                model = artifact
            else:
                continue  # datasets etc. are covered by their licenses
            models[model.obj_id] = model
        return list(models.values())

    def _licenses_permit(self, licenses, rights):
        # now = Datetime() TODO: Check within license lifetime (existing bug)
        for lic in licenses:
            if not lic.is_permitted(rights):
                return False
        return True

    def _lineage_licenses(self, artifacts):
        """Unique licenses across the lineages of the artifacts (each start included)"""
        relations = [
            "model",  # Model -> Weights, Checkpoint and Run
            "dataset",  # Dataset -> Run
            "checkpoint",  # Checkpoint -> Run (a run that resumed from one)
            "result_weights",  # Run -> Weights
            "result_checkpoints",  # Run -> Checkpoint
            "ancestors",  # parent artifact -> artifact
        ]
        categories = ["Model", "Weights", "Checkpoint", "Dataset", "Asset"]
        lineages = self.trace_relations(
            artifacts,
            relations=relations,
            categories=categories,
            force=True,
        )
        licenses = {}
        for lineage in lineages.values():
            for entity in lineage:
                for lic in entity.licenses:
                    licenses[lic.obj_id] = lic
        return list(licenses.values())

    def _is_approved(self, model, rights, **request):
        """Any single active approval that fits the request and whose licenses permit it"""
        for approval in self.get_approvals(artifact=model, force=True):
            if not approval.is_active():
                continue
            if not all(
                [
                    approval.permits_uses(request["uses"]),
                    approval.permits_context(request["context"]),
                    approval.permits_infrastructure(request["infrastructure"]),
                    approval.permits_delivery(request["delivery"]),
                    approval.permits_rights(rights),
                    approval.permits_jurisdiction(request["jurisdiction"]),
                ]
            ):
                continue
            if not self._licenses_permit(approval.licenses, rights):
                continue
            return True
        return False

    def get_approved_uses(self, artifact, context=None):
        results = []
        for approval in self.get_approvals(artifact=artifact, force=True):
            if not approval.is_active():
                continue
            if context is not None:
                if context not in approval.permitted_context:
                    continue
            results.extend(approval.permitted_use_cases)
        return results

    def delete_all(self, store_name=None):
        """
        Erase all data from the store.

        This is a destructive operation that removes all data from the store.
        Only allowed in none-prod mode for safety.
        """
        if self.store.immutable:
            raise RMTCException("Failed attempt made to erase immutable store")
        connection = self.open()
        if connection is None:
            return False
        deleted = connection.delete_all(store_name=store_name)
        connection.close()
        self.log.warning(f"Deleted: {deleted}")
        self._broadcaster(TrackingMessage.DELETED, deleted)
        self.clear()
        return True

    def get_runs(
        self,
        name=None,
        model=None,
        dataset=None,
        checkpoint=None,
        trainer=None,
        result_checkpoint=None,
        result_weights=None,
        solution=None,
        sync=True,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
    ):
        """
        Get training runs based on specified criteria.

        Runs are matched by name, creation window and relationships. Setting
        latest returns only the most recently created match.

        Note that run connections are directed to the most common object
        this means that a weights file points to the model, not the other way
        around, even though you could consider a weights object to be a derivative
        of a model.
        """
        connection = self.open()
        entity_ids = connection.queries.get_runs(
            name=name,
            model=model,
            trainer=trainer,
            dataset=dataset,
            checkpoint=checkpoint,
            result_checkpoint=result_checkpoint,
            result_weights=result_weights,
            solution=solution,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync)
        # the query returns newest first - only re-rank by metric when the
        # caller asked for a range rather than a single most recent result
        if not latest:
            results.sort(key=lambda run: run.metric)
        connection.close()
        return results

    def get_weights(
        self,
        models,
        latest=False,
        sync=True,
        force=False,
        connection=None,
    ):
        """
        Get Weights (or Checkpoints if a model has no weights) per model
        returns {model_id: [weights]} sorted newest first
        """
        owns = connection is None
        connection = connection or self.open()
        try:
            id_map = connection.queries.get_weights(models, latest=latest)
            ids = [w_id for w_ids in id_map.values() for w_id in w_ids]
            by_id = {
                w.obj_id: w for w in self._get(connection, ids, sync=sync, force=force)
            }
            return {
                m_id: [by_id[w_id] for w_id in w_ids if w_id in by_id]
                for m_id, w_ids in id_map.items()
            }
        finally:
            if owns:
                connection.close()

    def get_models(
        self,
        name=None,
        model_id=None,
        model_license=None,
        sync=True,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
    ):
        """Get models based on basic criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_models(
            name=name,
            model_license=model_license,
            model_id=model_id,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync)
        if not latest:
            results.sort(key=lambda model: model.metric)
        connection.close()
        return results

    def get_rights(
        self,
        name=None,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
        sync=True,
        force=False,
    ):
        connection = self.open()
        right_ids = connection.queries.get_rights(
            name=name,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        rights = self._get(connection, right_ids, sync=sync, force=force)
        connection.close()
        return rights

    def get_licenses(
        self,
        name=None,
        artifact=None,
        sync=True,
        force=False,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
    ):
        """Get licenses based on specified criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_licenses(
            name=name,
            artifact=artifact,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync=sync, force=force)
        connection.close()
        return results

    def get_approvals(
        self,
        name=None,
        artifact=None,
        context=None,
        permitted_uses=None,
        excluded_uses=None,
        status=None,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
        sync=True,
        force=False,
    ):
        connection = self.open()
        approval_ids = connection.queries.get_approvals(  # TODO: Params
            name=name,
            artifact=artifact,
            context=context,
            permitted_uses=permitted_uses,
            excluded_uses=excluded_uses,
            status=status,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        approvals = self._get(connection, approval_ids, sync=sync, force=force)
        connection.close()
        return approvals

    def get_uses(
        self,
        name=None,
        sync=True,
        force=False,
        exact=True,
        limit=None,
    ):
        """Get uses based on specified criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_uses(
            name=name,
            exact=exact,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync=sync, force=force)
        connection.close()
        return results

    def get_contexts(
        self,
        string=None,
        exact=True,
        sync=True,
        force=False,
        limit=None,
    ):
        """Get contexts based on specified criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_contexts(
            string=string,
            exact=exact,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync=sync, force=force)
        connection.close()
        return results

    def get_solutions(
        self,
        name=None,
        sync=True,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
    ):
        """Get solutions based on specified criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_solutions(
            name=name,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync)
        connection.close()
        return results

    def get_datasets(
        self,
        name=None,
        dataset_license=None,
        sync=True,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
    ):
        """Get datasets based on specified criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_datasets(
            name=name,
            dataset_license=dataset_license,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync)
        connection.close()
        return results

    def get_inferences(
        self,
        name=None,
        weights=None,
        model=None,
        inputs=None,
        outputs=None,
        solution=None,
        sync=True,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
    ):
        """Get inferences based on specified criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_inferences(
            name=name,
            model=model,
            weights=weights,
            inputs=inputs,
            outputs=outputs,
            solution=solution,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync)
        connection.close()
        return results

    def get_assets(
        self,
        uri=None,
        name=None,
        sync=True,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
    ):
        """Get assets based on specified criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_assets(
            name=name,
            uri=uri,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync)
        connection.close()
        return results

    def get_entity(
        self,
        name=None,
        category=None,
        obj_id=None,
        sync=True,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
    ):
        """
        Get a single entity based on specified criteria.

        Results come back newest first, so without an obj_id this resolves a
        name to the most recently created match.
        """
        ids = [obj_id] if obj_id is not None else None
        results = self.get_entities(
            name=name,
            categories=[category],
            obj_ids=ids,
            sync=sync,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
        )
        if len(results) > 0:
            return results[0]
        return None

    def get_artifact(
        self,
        uri,
        sync=True,
        categories=None,
        limit=None,
    ):
        """
        Get a single entity based on specified criteria.
        """
        results = self.get_artifacts(
            uris=[uri],
            sync=sync,
            categories=categories,
            limit=limit,
        )
        if len(results) > 0:
            return results[0]
        return None

    def get_entities(
        self,
        name=None,
        categories=None,
        obj_ids=None,
        sync=True,
        exact=True,
        version=None,
        instantiated_after=None,
        instantiated_before=None,
        latest=False,
        limit=None,
    ):
        """Get entities based on specified criteria."""
        connection = self.open()
        entity_ids = obj_ids or connection.queries.get_entities(
            name=name,
            categories=categories,
            exact=exact,
            version=version,
            instantiated_after=instantiated_after,
            instantiated_before=instantiated_before,
            latest=latest,
            limit=limit,
        )
        results = self._get(connection, entity_ids, sync)
        connection.close()
        return results

    def get_artifacts(
        self,
        uris,
        categories=None,
        limit=None,
        sync=True,
    ):
        categories = categories or [
            "Asset",
            "Dataset",
            "Model",
            "Checkpoint",
            "Weights",
            "Resource",
        ]
        connection = self.open()
        entity_ids = connection.queries.get_artifacts(
            uris=uris,
            limit=limit,
            categories=categories,
        )
        results = self._get(connection, entity_ids, sync)
        connection.close()
        return results

    def get_descendents(self, entities, sync=True):
        """Get entities based on specified criteria."""
        connection = self.open()
        entity_ids = connection.queries.get_descendents(
            entities=entities,
        )
        results = self._get(connection, entity_ids, sync)
        connection.close()
        return results

    def add_entities(self, entities):
        added = self.objects.add(entities)
        self._broadcaster(TrackingMessage.ADDED, added)
        return added

    def remove_entities(self, entities):
        removed = self.objects.remove(entities)
        self._broadcaster(TrackingMessage.REMOVED, removed)
        return removed

    def create_model(self, object_type=None, **kwargs):
        """
        Create and add a new model instance to the DOM.
        Passes kwargs to constructor.
        """
        if object_type is None:
            object_type = Model
        if not issubclass(object_type, Model):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")

        model = object_type(**kwargs)
        self.add_entities([model])
        return model

    def create_dataset(self, object_type=None, **kwargs):
        """
        Create and add a new dataset instance to the objects store.
        Passes kwargs to constructor.
        """
        if object_type is None:
            object_type = Dataset
        if not issubclass(object_type, Dataset):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        dataset = object_type(**kwargs)
        self.add_entities([dataset])
        return dataset

    def create_resource(self, object_type=None, **kwargs):
        """
        Create and add a new resource instance to the object store.
        Passes kwargs to constructor.
        """
        if object_type is None:
            object_type = Resource
        if not issubclass(object_type, Resource):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        new_resource = object_type(**kwargs)
        self.add_entities([new_resource])
        return new_resource

    def create_license(self, object_type=None, **kwargs):
        """
        Create and add a new license instance to the object store.
        Passes kwargs to constructor.
        """
        if object_type is None:
            object_type = License
        if not issubclass(object_type, License):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        new_license = object_type(**kwargs)
        self.add_entities([new_license])
        return new_license

    def create_asset(self, object_type=None, **kwargs):
        if object_type is None:
            object_type = Asset
        if not issubclass(object_type, Asset):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        new_asset = object_type(**kwargs)
        self.add_entities([new_asset])
        return new_asset

    def create_weights(self, object_type=None, run=None, **kwargs):
        if object_type is None:
            object_type = Weights
        if not issubclass(object_type, Weights):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        weights = None
        if run is not None:
            weights = run.create_weights(object_type, **kwargs)
        else:
            weights = object_type(**kwargs)
            if kwargs.get("name") is None:
                weights.name = weights.default_name()
        self.add_entities([weights])

        return weights

    def create_checkpoint(self, object_type=None, run=None, **kwargs):
        if object_type is None:
            object_type = Checkpoint
        if not issubclass(object_type, Checkpoint):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        checkpoint = None
        if run is not None:
            checkpoint = run.create_checkpoint(object_type, **kwargs)
        else:
            checkpoint = object_type(**kwargs)
            if kwargs.get("name") is None:
                checkpoint.name = checkpoint.default_name()
        self.add_entities([checkpoint])

        return checkpoint

    def create_run(self, object_type=None, solution=None, **kwargs):
        """Create a run and add to objects"""
        if object_type is None:
            object_type = Run
        if not issubclass(object_type, Run):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        if solution is not None:
            run = solution.create_run(object_type, **kwargs)
        else:
            run = object_type(**kwargs)
        self.add_entities([run])
        return run

    def create_solution(self, object_type=None, **kwargs):
        """
        Create and add a new solution instance to the object store.
        Passes kwargs to constructor.
        """
        if object_type is None:
            object_type = Solution
        if not issubclass(object_type, Solution):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        solution = object_type(
            origin=self._party, location=self._jurisdiction, **kwargs
        )
        if solution is not None:
            solution.add_filters(self._filters)
        self.add_entities([solution])
        return solution

    def create_inference(self, object_type=None, solution=None, session=None, **kwargs):
        if object_type is None:
            object_type = Inference
        if not issubclass(object_type, Inference):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        if solution is not None:
            inference = solution.create_inference(
                object_type, session=session, **kwargs
            )
        else:
            inference = object_type(session=session, **kwargs)
        self.add_entities([inference])
        return inference

    def create_entity(self, type_name, **kwargs):
        if not self._factory.is_registered_type_name(type_name):
            raise RMTCException(f"Subclass {type_name} is not registered")
        entity = self._factory.create(type_name, **kwargs)
        self.add_entities([entity])
        return entity

    def create_group(self, **kwargs):
        group = Group(**kwargs)
        self.add_entities([group])
        return group

    def get_create(self, object_type, name, **kwargs):
        """Get the named item in it's category first, then create if not found"""
        entities = self.get_entities(
            categories=[object_type.category()], name=name, exact=True
        )
        if entities:
            return entities[0]
        entity = object_type(name=name, **kwargs)
        self.add_entities([entity])
        return entity

    def create_rights(self, name, **kwargs):
        """Create rights - must be unique"""
        entities = self.get_entities(
            categories=["Right"], name=name, exact=True, sync=False
        )
        if entities:
            raise RMTCException(f"Right {name} exists")
        right = Right(name=name, **kwargs)
        self.add_entities([right])
        return right

    def create_party(self, name):
        """Create a party - must be unique"""
        entities = self.get_entities(
            categories=["Party"], name=name, exact=True, sync=False
        )
        if entities:
            raise RMTCException(f"Party {name} exists")
        party = Party(name=name)
        self.add_entities([party])
        return party

    def create_jurisdiction(self, name):
        """Create a shared jurisdiction entry - must be unique"""
        entities = self.get_entities(
            categories=["Jurisdiction"], name=name, exact=True, sync=False
        )
        if entities:
            raise RMTCException(f"Jurisdition {name} exists")
        jurisdiction = Jurisdiction(name=name)
        self.add_entities([jurisdiction])
        return jurisdiction

    def create_approval(self, name, **kwargs):
        """Create approval - must be unique"""
        entities = self.get_entities(
            categories=["Approval"], name=name, exact=True, sync=False
        )
        if entities:
            raise RMTCException(f"Approval {name} exists")
        approval = Approval(name=name, **kwargs)
        self.add_entities([approval])
        return approval

    def create_use(self, name, **kwargs):
        """Create use - must be unique"""
        entities = self.get_entities(
            categories=["Use"], name=name, exact=True, sync=False
        )
        if entities:
            raise RMTCException(f"Use {name} exists")
        use = Use(name=name, **kwargs)
        self.add_entities([use])
        return use

    def create_context(self, name, **kwargs):
        """Create context - must be unique"""
        entities = self.get_entities(
            categories=["Context"], name=name, exact=True, sync=False
        )
        if entities:
            raise RMTCException(f"Context {name} exists")
        context = Context(name=name, **kwargs)
        self.add_entities([context])
        return context

    def create_session(self, object_type=None, **kwargs):
        if object_type is None:
            object_type = Session
        if not issubclass(object_type, Session):
            raise RMTCException(f"Subclass {object_type} in create is invalid")
        if not self._factory.is_registered_type_class(object_type):
            raise RMTCException(f"Subclass {object_type} is not registered")
        session = object_type(**kwargs)
        self.add_entities([session])
        return session

    def get_best_run(self, solution):
        connection = self.open()
        if connection is None:
            return None
        run_id = connection.queries.get_best_run(solution=solution)
        if run_id is not None:
            return self.get_entities(obj_ids=[run_id])[0]
        return None

    def publish(self, entities, **kwargs):

        # TODO: this needs to be a task to be scheduled

        # build legit list of things to publish
        to_publish = set()
        for entity in entities:
            if entity is None:
                self._log.warning(f"Invalid entity in publish list {entities}")
                continue
            if entity.requires_create():
                self._log.warning(
                    f"Unable to publish {entity} as not yet pushed to store"
                )
                continue
            if not self._publisher.is_supported([entity]):
                self._log.warning(
                    f"Unable to publish {entity} as not supported by {self._publisher}"
                )
                continue
            to_publish.add(entity)

        # publish them
        published = self._asset_manager.publish(list(to_publish), **kwargs)
        self.push(published)
        self._log.info(f"Published: {len(published)}")

        return published
