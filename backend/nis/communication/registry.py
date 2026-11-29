"""Extensible technology registry and resolvers."""

from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from contextvars import ContextVar
import json
from hashlib import sha256
from math import isfinite
from threading import RLock
from functools import wraps
from typing import Any, Iterable

from backend.nis.communication.core.components import IdentityDecoder, IdentityEncoder, TechnologyBindingAdapter, TechnologyLoadCalculator, TechnologyTimingModel, TechnologyTransportGenerator, TechnologyValidator, required_rate_fields, _normalize_wide_integers, validate_parameter_rule_syntax
from backend.nis.communication.core.models import ImplementationStatus, Layer, TechnologyCapability, TechnologyProfile, TechnologyStack, TransportRequirement
from backend.nis.communication.core.physical import physical_profile, validate_physical_realization


def _synchronized_registry_access(method):
    """Keep catalog snapshots atomic with complete generated-profile mutations."""
    @wraps(method)
    def synchronized(self, *args, **kwargs):
        with self._snapshot_lock:
            return method(self, *args, **kwargs)
    return synchronized


LAYER_ORDER = {layer.value: index for index, layer in enumerate(Layer)}


def _identity_token(value: Any) -> str:
    value = str(value or "custom_protocol").translate(str.maketrans({char: "-" for char in "\u2010\u2011\u2012\u2013\u2014\u2212"}))
    token = value.strip().lower().replace("-", "_").replace("/", "_").replace(" ", "_")
    while "__" in token:
        token = token.replace("__", "_")
    return token


# Ingress aliases belong to technology identities and are exported with them.
# Device classes (for example SPS/PLC) are not communication technologies.
from backend.nis.communication.catalog import TECHNOLOGY_IDS, technology_identity
BUILTIN_PROFILE_ALIASES = {key: tuple(identity["aliases"]) for key in TECHNOLOGY_IDS
                           if (identity := technology_identity(key)).get("aliases")}
BUILTIN_INGRESS_ALIASES = {
    _identity_token(alias): canonical
    for canonical, aliases in BUILTIN_PROFILE_ALIASES.items() for alias in aliases
}


def format_rate_bps(value: int) -> str:
    rate = int(value)
    for divisor, unit in ((1_000_000_000, "Gbit/s"), (1_000_000, "Mbit/s"), (1_000, "kbit/s")):
        if rate >= divisor:
            number = rate / divisor
            rendered = f"{number:.3f}".rstrip("0").rstrip(".").replace(".", ",")
            return f"{rendered} {unit}"
    return f"{rate} bit/s"


class TechnologyRegistry:
    def __init__(self) -> None:
        self._snapshot_lock = RLock()
        self._profiles: dict[str, TechnologyProfile] = {}
        self._aliases: dict[str, str] = {}
        self._bindings: dict[str, Any] = {}
        self._generators: dict[str, Any] = {}
        self._validators: dict[str, list[Any]] = {}
        self._encoders: dict[str, Any] = {}
        self._decoders: dict[str, Any] = {}
        self._load_calculators: dict[str, Any] = {}
        self._timing_models: dict[str, Any] = {}
        self._revision = 0
        self._parameter_key_snapshots: dict[str | None, tuple[int, frozenset[str]]] = {}
        self._parameter_review_snapshots: dict[str, tuple[int, dict[str, Any]]] = {}
        self._parameter_validation_cache = ContextVar('technology_parameter_validation_cache', default=None)

    @property
    @_synchronized_registry_access
    def revision(self) -> int:
        """Invalidate consumer snapshots after any successful registry change."""
        return self._revision

    def normalize_id(self, value: Any) -> str:
        token = _identity_token(value)
        return self._aliases.get(token, BUILTIN_INGRESS_ALIASES.get(token, token))

    @_synchronized_registry_access
    def register_profile(self, technology_id: str, profile: dict[str, Any]) -> None:
        from backend.nis.communication.services.licensing import licensing_policy
        from backend.nis.communication.services.sources import additional_profile_references
        identity = self.normalize_id(technology_id)
        profile = {**profile, 'licensing_policy': licensing_policy(identity),
                   'source_references': [*profile.get('source_references', []), *additional_profile_references(identity)]}
        validate_parameter_rule_syntax(profile)
        key = self.normalize_id(technology_id)
        if key in self._profiles:
            raise ValueError(f"technology already registered: {key}")
        supplied_aliases = profile.get("aliases") or ()
        if not isinstance(supplied_aliases, (list, tuple)):
            raise ValueError("technology aliases must be a list")
        label = str(profile.get("label") or key).strip()
        aliases = list(dict.fromkeys(str(alias).strip() for alias in
                       (*BUILTIN_PROFILE_ALIASES.get(key, ()), label, *supplied_aliases)
                       if str(alias).strip()))
        pending_aliases: dict[str, str] = {}
        for alias in aliases:
            alias_key = _identity_token(alias)
            if alias_key and alias_key != key:
                owner = self._aliases.get(alias_key, BUILTIN_INGRESS_ALIASES.get(alias_key))
                if alias_key in self._profiles and alias_key != key:
                    raise ValueError(f"technology alias conflicts with canonical identity: {alias_key}")
                if owner and owner != key:
                    raise ValueError(f"technology alias already registered: {alias_key}")
                pending_aliases[alias_key] = key
        self._profiles[key] = TechnologyProfile.from_dict({
            **deepcopy(profile), "id": key, "canonical_id": key, "display_name": label,
            "aliases": aliases,
            "classification": profile.get("connection_type") or profile["layer"],
            "fallback_allowed": False,
            # A profile describes available models; registration supplies no
            # project parameters, physical realization or execution evidence.
            "verification_status": "UNVERIFIED", "verification_scope": "REGISTRY_TEMPLATE",
        })
        self._aliases.update(pending_aliases)
        self._revision += 1

    @_synchronized_registry_access
    def register_generated_profile(self, profile: dict[str, Any]) -> None:
        """Register or update a validated generated pack without touching built-ins."""
        technology_id = self.normalize_id(profile.get("id"))
        existing = self._profiles.get(technology_id)
        if existing and existing.to_dict().get("knowledge_origin") != "GENERATED_TECHNOLOGY_PACK":
            raise ValueError(f"generated pack cannot replace built-in technology: {technology_id}")
        if profile.get("knowledge_origin") != "GENERATED_TECHNOLOGY_PACK":
            raise ValueError("generated profile origin is missing")
        # An imported description cannot install executable capacity code.
        profile = deepcopy(profile)
        profile["id"] = technology_id
        profile["capacity_evidence"] = {
            "status": "MODEL_MISSING", "frame_model": None,
            "schedule_model": None, "requires_confirmed_device_parameters": True,
        }
        components = dict(profile.get("components") or {})
        components.update(timing_model=None, load_model=None)
        profile["components"] = components
        registries = ("_profiles", "_aliases", "_bindings", "_generators", "_validators",
                      "_encoders", "_decoders", "_load_calculators", "_timing_models")
        before = {name: dict(getattr(self, name)) for name in registries}
        try:
            if existing:
                self._aliases = {alias: owner for alias, owner in self._aliases.items() if owner != technology_id}
                for name in registries:
                    if name != "_aliases":
                        getattr(self, name).pop(technology_id, None)
            self.register_defaults([profile])
        except Exception:
            # Validation and alias failures must leave the previously registered
            # profile, its aliases and all executable components usable.
            for name, values in before.items():
                setattr(self, name, values)
            self._revision += 1
            raise

    @_synchronized_registry_access
    def register_binding(self, technology_id: str, binding: Any) -> None:
        self._bindings[self.normalize_id(technology_id)] = binding
        self._revision += 1

    @_synchronized_registry_access
    def register_generator(self, technology_id: str, generator: Any) -> None:
        self._generators[self.normalize_id(technology_id)] = generator
        self._revision += 1

    @_synchronized_registry_access
    def register_validator(self, technology_id: str, validator: Any) -> None:
        self._validators.setdefault(self.normalize_id(technology_id), []).append(validator)
        self._revision += 1

    @_synchronized_registry_access
    def register_encoder(self, technology_id: str, encoder: Any) -> None:
        self._encoders[self.normalize_id(technology_id)] = encoder
        self._revision += 1

    @_synchronized_registry_access
    def register_decoder(self, technology_id: str, decoder: Any) -> None:
        self._decoders[self.normalize_id(technology_id)] = decoder
        self._revision += 1

    @_synchronized_registry_access
    def register_load_calculator(self, technology_id: str, calculator: Any) -> None:
        self._load_calculators[self.normalize_id(technology_id)] = calculator
        self._revision += 1

    @_synchronized_registry_access
    def register_timing_model(self, technology_id: str, timing_model: Any) -> None:
        self._timing_models[self.normalize_id(technology_id)] = timing_model
        self._revision += 1

    @_synchronized_registry_access
    def register_defaults(self, definitions: Iterable[dict[str, Any]]) -> None:
        for raw in definitions:
            technology_id = self.normalize_id(raw["id"])
            profile = {**raw, "capabilities": TechnologyCapability(**raw.get("capabilities", {})).to_dict()}
            self.register_profile(technology_id, profile)
            # A planned executable model still has enforceable parameter rules.
            self.register_validator(technology_id, TechnologyValidator(technology_id, profile))
            status = ImplementationStatus(profile["implementation_status"])
            if status in {ImplementationStatus.IMPLEMENTED, ImplementationStatus.PARTIAL, ImplementationStatus.EXPERIMENTAL, ImplementationStatus.LEGACY}:
                binding = TechnologyBindingAdapter(technology_id, self.validate_binding_stack)
                self.register_binding(technology_id, binding)
                self.register_generator(technology_id, TechnologyTransportGenerator(technology_id, profile["transport_unit"], profile.get("max_payload_bytes")))
                self.register_encoder(technology_id, IdentityEncoder())
                self.register_decoder(technology_id, IdentityDecoder())
                # Generic payload-plus-overhead arithmetic is not a technology
                # timing model. Only profiles backed by a capacity branch expose
                # these adapters to callers.
                if (profile.get("capacity_evidence") or {}).get("status") == "MODEL_AVAILABLE":
                    timing = TechnologyTimingModel(technology_id, profile)
                    self.register_timing_model(technology_id, timing)
                    self.register_load_calculator(technology_id, TechnologyLoadCalculator(technology_id, timing))

    def timing_implementation(self, technology_id):
        """Resolve registered executable owner without an industry/technology fallback."""
        model = self._timing_models.get(self.normalize_id(technology_id))
        return getattr(model, 'implementation', None)

    def capacity_parameter_implementation(self, technology_id):
        """Optional evidence adaptation attached to the registered timing owner."""
        implementation = self.timing_implementation(technology_id)
        if implementation is None:
            return None
        from importlib import import_module, util
        name = implementation.__package__ + '.parameters'
        return import_module(name) if util.find_spec(name) else None

    def scheduling_implementation(self, technology_id):
        """Use the registered timing owner; no parallel technology registry."""
        implementation = self.timing_implementation(technology_id)
        if implementation is None:
            return None
        from importlib import import_module
        return import_module(implementation.__package__ + '.scheduling')

    def forwarded_release_wait(self, row, period):
        owner = self.scheduling_implementation(row.get('protocol'))
        hook = getattr(owner, 'forwarded_release_wait', None)
        return hook(row, period) if hook else 0

    def get_capabilities(self, technology_id: str) -> dict[str, bool]:
        return deepcopy(self.profile(technology_id)["capabilities"])

    @_synchronized_registry_access
    def profile(self, technology_id: str, *, fields: Iterable[str] | None = None) -> dict[str, Any]:
        key = self.normalize_id(technology_id)
        if key not in self._profiles:
            raise KeyError(f"unknown technology: {key}")
        if fields is not None:
            # Hot transport lookups need a few owned attributes, not a copy of
            # every constraint and reference. Results remain detached, including
            # nested schema metadata; the registered profile stays authoritative.
            definition = self._profiles[key].definition
            return deepcopy({name: definition[name] for name in fields if name in definition})
        return self._profiles[key].to_dict()

    @_synchronized_registry_access
    def profiles(self, *, fields: Iterable[str] | None = None) -> list[dict[str, Any]]:
        """Enumerate detached current profiles, optionally only owned metadata."""
        selected = tuple(fields) if fields is not None else None
        return [self.profile(key, fields=selected) for key in sorted(self._profiles)]

    @_synchronized_registry_access
    def catalog_binding(self) -> dict[str, Any]:
        """Bind the complete catalog once per registry revision, never project data."""
        revision = self._revision
        cached = getattr(self, '_catalog_binding_snapshot', None)
        if cached is not None and cached[0] == revision:
            result = deepcopy(cached[1])
            if self._revision != revision:
                raise ValueError('Technology registry changed while binding its catalog; retry the current revision.')
            return result
        profiles = self.profiles()
        def digest(value):
            return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()
        result = {
            'technology_ids': sorted(profile['id'] for profile in profiles),
            'technology_catalog_sha256': digest(profiles),
            'technology_parameter_roles_sha256': digest({
                profile['id']: self.parameter_roles(profile['id']) for profile in profiles}),
        }
        if self._revision != revision:
            raise ValueError('Technology registry changed while binding its catalog; retry the current revision.')
        self._catalog_binding_snapshot = (revision, deepcopy(result))
        return result

    def rate_profile(self, technology_id: str) -> dict[str, Any]:
        # Public results remain detached from registered definitions.
        return deepcopy(self._rate_profile_definition(technology_id))

    def _rate_profile_definition(self, technology_id: str) -> dict[str, Any]:
        """Resolve only the explicitly declared transport, never an industry fallback."""
        profile = self._profiles[self.normalize_id(technology_id)].definition
        if profile.get('rate_source_profile_id'):
            rate_id=self.normalize_id(profile['rate_source_profile_id'])
            if rate_id not in profile.get('default_stack',()) or rate_id not in self._profiles:
                raise ValueError(f"{profile['id']}: rate source must be an explicitly registered stack layer")
            return self._profiles[rate_id].definition
        if (profile.get("rate_model") or {}).get("fields"):
            return profile
        for layer in profile.get("default_stack") or ():
            candidate = self._profiles[self.normalize_id(layer)].definition
            if (candidate.get("rate_model") or {}).get("fields"):
                return candidate
        return profile

    def parameter_defaults_review(self, technology_id: str) -> dict[str, Any]:
        from backend.nis.communication.catalog import _parameter_defaults_review
        return _parameter_defaults_review(self.normalize_id(technology_id), self.rate_profile(technology_id))

    def parameter_roles(self, technology_id: str) -> dict[str, str]:
        """Classify saved values without generating new default proposals."""
        from backend.nis.communication.catalog import parameter_value_role
        schema = self._profiles[self.normalize_id(technology_id)].definition.get('parameter_schema', {})
        return {name: parameter_value_role(name, spec) for name, spec in schema.items() if spec.get('label')}

    def transport_parameter_keys(self, technology_id: str) -> set[str]:
        """Native ingress ownership without copying display/schema metadata."""
        schema = self._profiles[self.normalize_id(technology_id)].definition.get('parameter_schema', {})
        return {name for name, spec in schema.items()
                if spec.get('parameter_origin') in {'TRANSPORT_PROFILE', 'DEVICE_CONFIGURATION'}}

    def constrain_simulation_values(self, technology_id: str, values: dict[str, Any], fixed: Iterable[str]) -> dict[str, Any]:
        """Derive detached scenario values using the current native constraints.

        The constraint evaluator reads the authoritative definition without
        copying its display metadata for each message. It changes only the
        separate proposals; explicit fixed values retain their authority.
        """
        from backend.nis.communication.catalog import _constrained_simulation_proposals
        key = self.normalize_id(technology_id)
        definition = self._profiles[key].definition
        proposals = {name: {'value': deepcopy(value)} for name, value in values.items()}
        result = _constrained_simulation_proposals(key, definition, proposals, set(fixed))
        return {name: deepcopy(proposal['value']) for name, proposal in result.items()}

    def parameter_fields(self, technology_id: str) -> list[dict[str, Any]]:
        """One profile-owned schema for UI, wizard and API consumers."""
        from backend.nis.communication.catalog import PARAMETER_UI_ALIASES, simulation_parameter_values, parameter_value_role
        profile = self._profiles[self.normalize_id(technology_id)].definition
        proposals = simulation_parameter_values(profile['id'], profile)
        result = []
        for name, spec in profile.get('parameter_schema', {}).items():
            if not spec.get('label'):
                continue
            field = {**deepcopy(spec), 'key': PARAMETER_UI_ALIASES.get(name, name), 'native_key': name}
            field['value_role'] = parameter_value_role(name, spec)
            proposal = deepcopy(proposals[name])
            field['simulation_default'] = proposal['value']
            field['simulation_default_provenance'] = proposal
            field['not_applicable_when'] = [{PARAMETER_UI_ALIASES.get(key, key): value for key, value in rule.get('when', {}).items()}
                for rule in profile.get('parameter_constraints') or [] if rule['parameter'] == name
                and rule.get('allowed') in ([], ['']) and not any(key.startswith('when_') for key in rule)]
            if (spec.get('integer') or spec.get('type') == 'integer') and any(
                isinstance(spec.get(bound), int) and abs(spec[bound]) > 2**53 - 1 for bound in ('min', 'max', 'minimum', 'maximum')):
                field['numeric_encoding'] = 'DECIMAL_STRING'
                for bound, aliases in (('min', ('min', 'minimum')), ('max', ('max', 'maximum'))):
                    actual = next((spec[key] for key in aliases if spec.get(key) is not None), None)
                    if actual is not None:
                        field['decimal_' + bound] = str(actual)
                        field.pop(bound, None)
            if field.get('numeric_encoding') == 'DECIMAL_STRING':
                field['simulation_default'] = str(field['simulation_default'])
                field['simulation_default_provenance']['value'] = field['simulation_default']
            result.append(field)
        return result

    def parameter_value_review(self, technology_id: str) -> dict[str, Any]:
        """Persisted human catalog review, bound to the exact native field revision.

        Reviewing simulation settings supplies no physical/device evidence. A
        changed profile cannot inherit the approval of an older field revision.
        """
        from backend.nis.communication.catalog import technology_review
        technology = self.normalize_id(technology_id)
        cached = self._parameter_review_snapshots.get(technology)
        if cached is not None and cached[0] == self._revision:
            return deepcopy(cached[1])
        fields = self.parameter_fields(technology)
        definition = self._profiles[technology].definition
        reviewed_schema = {'fields': fields, **{key: definition.get(key) for key in
                           ('parameter_constraints', 'parameter_aliases', 'rate_model', 'local_timing_schema')}}
        fingerprint = sha256(json.dumps(reviewed_schema, sort_keys=True, ensure_ascii=True,
                                        separators=(',', ':')).encode()).hexdigest()
        review = deepcopy(technology_review(technology).get('parameter_values_review') or {})
        values = {field['key']: field['simulation_default'] for field in fields}
        matching = (review.get('revision_sha256') == fingerprint
                    and review.get('values') == values
                    and review.get('source') == 'EXPLICIT_USER_CATALOG_REVIEW'
                    and review.get('hardware_evidence') is False
                    and review.get('status') == 'CONFIRMED')
        result = {**review, 'technology': technology, 'revision_sha256': fingerprint,
                  'values': values, 'status': 'CONFIRMED' if matching else 'REVIEW_REQUIRED',
                  'hardware_evidence': False}
        self._parameter_review_snapshots[technology] = (self._revision, deepcopy(result))
        return result

    def with_parameter_reviews(self, parameters: dict[str, Any]) -> dict[str, Any]:
        """Reuse reviewed settings and invalidate only unconfirmed changed values."""
        from backend.nis.communication.catalog import PARAMETER_CORE_ALIASES, PARAMETER_UI_ALIASES
        ids = [parameters.get('technology')]
        ids += list(parameters.get('simulation_parameter_assumptions') or {})
        ids += list(parameters.get('technology_parameters') or {})
        ids += [row.get('technology') for row in parameters.get('networks') or []]
        reviews = {}
        for technology in dict.fromkeys(self.normalize_id(item) for item in ids if item):
            review = self.parameter_value_review(technology)
            changed = []
            scopes = []
            assumed = (parameters.get('simulation_parameter_assumptions') or {}).get(technology) or {}
            scopes.append(('simulation', assumed.get('values') or {}, assumed.get('provenance') or {}))
            scoped = (parameters.get('technology_parameters') or {}).get(technology) or {}
            scopes.append(('technology', scoped.get('values') or {}, scoped.get('provenance') or {}))
            if self.normalize_id(parameters.get('technology')) == technology:
                # Persisted simulation settings own unconfirmed legacy defaults.
                effective = {key: value for key, value in parameters.items()
                             if key not in (assumed.get('values') or {})
                             or ((parameters.get('parameter_provenance') or {}).get(key) or {}).get('source') in {'USER_CONFIRMED', 'EXPLICIT_USER_SPECIFICATION'}}
                scopes.append(('project', effective, parameters.get('parameter_provenance') or {}))
            scopes += [(str(row.get('id')), row, row.get('parameter_provenance') or {})
                       for row in parameters.get('networks') or []
                       if self.normalize_id(row.get('technology')) == technology]
            aliases = {**PARAMETER_CORE_ALIASES, **self._profiles[technology].definition.get('parameter_aliases', {})}
            config_keys = {PARAMETER_UI_ALIASES.get(key, key) for key, role in self.parameter_roles(technology).items()
                           if role == 'CONFIGURATION'}
            entries = []
            for scope, values, proofs in scopes:
                for supplied_key, value in values.items():
                    if supplied_key == 'bitrate' and ('arbitration_bitrate' in values or 'nominal_bitrate_bps' in values):
                        continue
                    key = PARAMETER_UI_ALIASES.get(aliases.get(supplied_key, supplied_key), aliases.get(supplied_key, supplied_key))
                    if key not in review['values']:
                        continue
                    proof = proofs.get(supplied_key) or {}
                    override = (scoped.get('provenance') or {}).get(supplied_key) or {}
                    if scope in {'simulation', 'project'} and supplied_key in (scoped.get('values') or {}) and (
                            override.get('source') == 'USER_CONFIRMED' and override.get('status') == 'CONFIRMED'
                            and override.get('value') == scoped['values'][supplied_key]):
                        continue
                    entries.append((scope, key, value, proof))
            stamped = set()
            for scope, key, value, proof in entries:
                setting_review = proof.get('parameter_review') or {}
                current_review = (setting_review.get('source') == 'EXPLICIT_USER_PARAMETER_REVIEW'
                                  and setting_review.get('status') == 'CONFIRMED' and setting_review.get('value') == value
                                  and setting_review.get('revision_sha256') == review['revision_sha256'])
                identity_matches = not proof.get('technology') or self.normalize_id(proof['technology']) == technology
                if (current_review and identity_matches and proof.get('value') == value
                        and (proof.get('source') == 'EXPLICIT_USER_SPECIFICATION'
                             or proof.get('source') == 'USER_CONFIRMED' and proof.get('status') == 'CONFIRMED'
                             or proof.get('source') == 'NIS_SIMULATION_ASSUMPTION' and proof.get('status') == 'ASSUMED'
                             and proof.get('hardware_evidence') is False)):
                    stamped.add((key, json.dumps(value, sort_keys=True)))
            configured = [(key, value) for _scope, key, value, _proof in entries
                          if key in config_keys and value is not None and value != '']
            # A normal form save must finish review after a profile update. This
            # acknowledges only this project's settings, not the catalog or PHY.
            project_reviewed = bool(configured) and all((key, json.dumps(value, sort_keys=True)) in stamped for key, value in configured)
            for scope, key, value, proof in entries:
                if value == review['values'][key]:
                    continue
                setting_review = proof.get('parameter_review') or {}
                confirmed = (proof.get('value') == value
                             and (not proof.get('technology') or self.normalize_id(proof['technology']) == technology)
                             and (proof.get('source') == 'EXPLICIT_USER_SPECIFICATION'
                                  or proof.get('source') == 'USER_CONFIRMED' and proof.get('status') == 'CONFIRMED'
                                  or proof.get('source') == 'NIS_SIMULATION_ASSUMPTION' and proof.get('hardware_evidence') is False
                                  and setting_review.get('source') == 'EXPLICIT_USER_PARAMETER_REVIEW'
                                  and setting_review.get('status') == 'CONFIRMED' and setting_review.get('value') == value
                                  and setting_review.get('revision_sha256') == review['revision_sha256']))
                if not confirmed:
                    changed.append({'scope': scope, 'parameter': key, 'value': value})
            approved = not changed and (review['status'] == 'CONFIRMED' or project_reviewed)
            reviews[technology] = {**review, 'catalog_status': review['status'], 'project_values_reviewed': project_reviewed,
                                   'changed_parameters': changed, 'status': 'CONFIRMED' if approved else 'REVIEW_REQUIRED'}
        return {**parameters, 'technology_parameter_reviews': reviews}

    def simulation_defaults_for_project(self, parameters: dict[str, Any], technology_ids=()) -> dict[str, Any]:
        """Fill missing project values; never edit central profiles or confirm devices.

        Comparable networks must use the exact registered protocol. Their reviewed
        fields may replace an otherwise arbitrary schema example, with named origins.
        Explicit values and saved user assumptions always take precedence.
        """
        result = dict(parameters)
        groups = deepcopy(parameters.get('simulation_parameter_assumptions') or {})
        ids = list(technology_ids) or [parameters.get('technology')]
        ids += [item.get('technology') for item in parameters.get('networks') or []]
        for technology in dict.fromkeys(self.normalize_id(item) for item in ids if item):
            fields = self.parameter_fields(technology)
            saved = (parameters.get('technology_parameters') or {}).get(technology) or {}
            previous = groups.get(technology) or {}
            values, proofs = dict(previous.get('values') or {}), dict(previous.get('provenance') or {})
            for field in fields:
                key = field['key']
                if field['value_role'] != 'CONFIGURATION' and values.get(key) == f"simulation:{technology}:{field['native_key']}":
                    # Remove only the exact old generated assumption. Explicit
                    # user/group facts and operational values are untouched.
                    values.pop(key, None)
                    proofs.pop(key, None)
                if key in values or key in (saved.get('values') or {}):
                    continue
                global_proof = (parameters.get('parameter_provenance') or {}).get(key) or {}
                if self.normalize_id(parameters.get('technology')) == technology and key in parameters and global_proof.get('source') in {'USER_CONFIRMED', 'EXPLICIT_USER_SPECIFICATION'}:
                    continue
                proposal = deepcopy(field['simulation_default_provenance'])
                if proposal['value'] is None:
                    continue
                if proposal.get('applicable') is False:
                    continue
                if proposal['basis'] in {'SCHEMA_SIMULATION_EXAMPLE', 'COMPARABLE_PROTOCOL_SCENARIO'}:
                    comparable = [item for item in parameters.get('networks') or []
                                  if self.normalize_id(item.get('technology')) == technology
                                  and key in item and ((item.get('parameter_provenance') or {}).get(key) or {}).get('source') in {'USER_CONFIRMED', 'EXPLICIT_USER_SPECIFICATION'}
                                  and ((item.get('parameter_provenance') or {}).get(key) or {}).get('status') != 'REVIEW_REQUIRED'
                                  and ((item.get('parameter_provenance') or {}).get(key) or {}).get('value') == item[key]]
                    if comparable and all(item[key] == comparable[0][key] for item in comparable):
                        candidate = comparable[0][key]
                        checked = self.validate_parameters(technology, {key: candidate})
                        if checked['status'] not in {'INVALID', 'UNKNOWN'}:
                            proposal.update(value=candidate, basis='COMPARABLE_PROJECT_NETWORK',
                                            comparable_network_ids=[item['id'] for item in comparable])
                values[key] = proposal['value']
                proofs[key] = {**proposal, 'value': values[key]}
            groups[technology] = {'values': values, 'provenance': proofs}
        result['simulation_parameter_assumptions'] = groups
        return self.with_parameter_reviews(result)

    def list_all(self) -> list[dict[str, Any]]:
        """Enumerate canonical definitions without implying verified projects."""
        return self.profiles()

    def resolve_stack(self, stack: str | Iterable[str]) -> dict[str, Any]:
        ids = tuple(self.normalize_id(item) for item in ([stack] if isinstance(stack, str) else stack))
        stack_model = TechnologyStack(ids)
        profiles = [self.profile(item) for item in ids]
        layers = [LAYER_ORDER[profile["layer"]] for profile in profiles]
        if layers != sorted(layers):
            raise ValueError(f"technology stack layers are not ordered: {ids}")
        top = ids[-1]
        return {
            "stack": stack_model,
            "profiles": profiles,
            "binding": self.resolve_binding(ids),
            "generator": self.resolve_generator(ids),
            "validators": self._validators.get(top, []),
            "encoder": self._encoders.get(top),
            "decoder": self._decoders.get(top),
            "timing_model": self._timing_models.get(top),
            "load_calculator": self._load_calculators.get(top),
        }

    def resolve_binding(self, stack: str | Iterable[str]) -> Any:
        ids = [self.normalize_id(item) for item in ([stack] if isinstance(stack, str) else stack)]
        for technology_id in reversed(ids):
            if technology_id in self._bindings:
                return self._bindings[technology_id]
        raise LookupError(f"no executable binding for stack: {ids}")

    def validate_binding_stack(self, technology_id: str, stack: Iterable[str]) -> tuple[str, ...]:
        """Validate an explicit choice; registry defaults are never inserted here."""
        key = self.normalize_id(technology_id)
        ids = tuple(self.normalize_id(item) for item in stack)
        if not ids or ids[-1] != key or len(ids) != len(set(ids)):
            raise ValueError("TECHNOLOGY_STACK_MISMATCH: duplicate layers or wrong binding technology")
        profiles = [self.profile(item) for item in ids]
        layers = [LAYER_ORDER[item["layer"]] for item in profiles]
        if layers != sorted(layers):
            raise ValueError("TECHNOLOGY_STACK_ORDER_INVALID: layers must be explicitly ordered")
        profile = self.profile(key)
        declared = profile.get("stack_variants") or [profile.get("default_stack") or [key]]
        variants = {tuple(self.normalize_id(item) for item in variant) for variant in declared}
        if ids not in variants:
            raise ValueError(f"TECHNOLOGY_STACK_UNVERIFIED: {ids} is not an explicitly declared stack for {key}")
        return ids

    def resolve_generator(self, stack: str | Iterable[str]) -> Any:
        ids = [self.normalize_id(item) for item in ([stack] if isinstance(stack, str) else stack)]
        for technology_id in reversed(ids):
            if technology_id in self._generators:
                return self._generators[technology_id]
        raise LookupError(f"no executable generator for stack: {ids}")

    def validate_chain(self, stack: str | Iterable[str], context: dict[str, Any]) -> list[dict[str, Any]]:
        resolved = self.resolve_stack(stack)
        findings = []
        for validator in resolved["validators"]:
            findings.extend(vars(item) for item in validator.validate(context))
        return findings

    def mechanisms(self, technology_id: str) -> dict[str, list[str]]:
        return deepcopy(self.profile(technology_id).get("mechanisms") or {})

    def physical_profile(self, technology_id: str):
        self.profile(technology_id)
        return physical_profile(self.normalize_id(technology_id))

    def validate_physical_realization(self, realization: dict[str, Any]) -> dict[str, Any]:
        technology_id = self.normalize_id(realization.get("technology_id") or realization.get("technology"))
        if technology_id not in self._profiles:
            return {"realization_id": realization.get("id"), "technology_id": technology_id,
                    "physical_layer_profile_id": None, "status": "INVALID", "findings": [{
                        "severity": "BLOCKER", "code": "TECHNOLOGY_PROFILE_MISSING",
                        "message": f"No technology profile is registered for {technology_id}",
                    }]}
        return validate_physical_realization({**realization, "technology_id": technology_id})

    def normalize_parameters(self, technology_id: str, parameters: dict[str, Any]) -> dict[str, Any]:
        """Normalize existing UI aliases without borrowing another rate model."""
        from backend.nis.communication.catalog import PARAMETER_CORE_ALIASES
        result = deepcopy(parameters)
        # Validation only reads definitions. Copy caller-owned values, not the
        # complete schema on every frame/network check of a large project.
        profile = self._profiles[self.normalize_id(technology_id)].definition
        fields = set(self._rate_profile_definition(technology_id).get('rate_model', {}).get('fields') or ())
        for alias, canonical in {**PARAMETER_CORE_ALIASES, **profile.get("parameter_aliases", {})}.items():
            if alias not in result:
                continue
            value = result.pop(alias)
            limits = profile.get('parameter_alias_limits', {}).get(alias)
            if limits and (not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value)
                           or limits.get('minimum') is not None and value < limits['minimum']
                           or limits.get('maximum') is not None and value > limits['maximum']):
                raise ValueError(f'TECHNOLOGY_PARAMETER_OUT_OF_RANGE: {alias} violates its declared legacy clock range')
            if alias == 'bitrate' and 'nominal_bitrate_bps' in fields:
                # Legacy workflow bitrate duplicated the data phase when both
                # explicitly named phases were supplied. Named phases own it.
                if 'arbitration_bitrate' in parameters or 'nominal_bitrate_bps' in parameters:
                    continue
                canonical = 'nominal_bitrate_bps'
            if canonical in result and result[canonical] != value:
                raise ValueError(f'TECHNOLOGY_PARAMETER_CONFLICT: {alias} contradicts {canonical}')
            result[canonical] = value
        schema = {field: spec for layer in profile.get('default_stack') or (technology_id,)
                  for field, spec in self._profiles[self.normalize_id(layer)].definition.get('parameter_schema', {}).items()}
        return _normalize_wide_integers(result, schema)

    def parameter_keys(self, technology_id: str | None = None) -> set[str]:
        """Known field names, including UI aliases, for consumer isolation."""
        from backend.nis.communication.catalog import PARAMETER_UI_ALIASES, RESERVED_PARAMETER_NAMES
        key = self.normalize_id(technology_id) if technology_id is not None else None
        snapshot = self._parameter_key_snapshots.get(key)
        if snapshot is not None and snapshot[0] == self._revision:
            return set(snapshot[1])
        revision = self._revision
        profiles = self._profiles.values() if key is None else [self._profiles[key]]
        names = {field for profile in profiles for field in profile.definition.get('parameter_schema', {})}
        names |= {alias for profile in profiles for alias in profile.definition.get("parameter_aliases", {})}
        names |= {PARAMETER_UI_ALIASES[name] for name in names if name in PARAMETER_UI_ALIASES} | (RESERVED_PARAMETER_NAMES if key is None else set())
        self._parameter_key_snapshots[key] = (revision, frozenset(names))
        # Consumers may extend their local allowed fields. Their edits must never
        # alter another protocol or survive a registry revision.
        return set(names)

    @contextmanager
    def parameter_validation_session(self):
        """Reuse pure native validation only within one synchronous calculation."""
        token = self._parameter_validation_cache.set({})
        try:
            yield
        finally:
            self._parameter_validation_cache.reset(token)

    def validate_parameters(self, technology_id: str, parameters: dict[str, Any]) -> dict[str, Any]:
        cache = self._parameter_validation_cache.get()
        cache_key = None
        if cache is not None:
            key = self.normalize_id(technology_id)
            definition = self._profiles[key].definition if key in self._profiles else {}
            stack = (self.normalize_id(item) for item in definition.get('default_stack') or (key,))
            # Extension validators may depend on external evidence or state.
            # Only the built-in, parameter-only validator can be memoized.
            pure = all(type(validator) is TechnologyValidator
                       for layer in stack for validator in self._validators.get(layer, ()))
            def json_value(value):
                if type(value) in (str, int, float, bool, type(None)):
                    return True
                if type(value) is list:
                    return all(json_value(item) for item in value)
                if type(value) is dict:
                    return all(type(name) is str and json_value(item) for name, item in value.items())
                return False
            try:
                if pure and json_value(parameters):
                    cache_key = (self._revision, key, json.dumps(parameters, sort_keys=True,
                                 separators=(',', ':'), allow_nan=False))
            except (ValueError, TypeError, RecursionError):
                pass  # Preserve the ordinary validator for non-JSON inputs.
            if cache_key is not None and cache_key in cache:
                return deepcopy(cache[cache_key])
        result = self._validate_parameters(technology_id, parameters)
        if cache_key is not None and len(cache) < 2048:
            cache[cache_key] = deepcopy(result)
        return result

    def _validate_parameters(self, technology_id: str, parameters: dict[str, Any]) -> dict[str, Any]:
        key = self.normalize_id(technology_id)
        if key not in self._profiles:
            return {"technology_id": key, "status": "UNKNOWN", "findings": [{
                "stage": "TECHNOLOGY_PROFILE", "code": "TECHNOLOGY_PROFILE_MISSING",
                "message": f"No technology profile is registered for {key}", "severity": "BLOCKER",
            }]}
        profile = self._profiles[key].definition
        stack = tuple(self.normalize_id(item) for item in (profile.get("default_stack") or (key,)))
        missing_stack = sorted(set(stack) - self._profiles.keys())
        if missing_stack:
            return {"technology_id": key, "status": "INVALID", "findings": [{
                "stage": "TECHNOLOGY_PROFILE", "code": "TECHNOLOGY_STACK_PROFILE_MISSING",
                "message": f"Registered stack layer is missing: {stack_id}", "severity": "BLOCKER",
            } for stack_id in missing_stack]}
        try:
            parameters = self.normalize_parameters(key, parameters)
        except ValueError as exc:
            return {'technology_id': key, 'status': 'INVALID', 'findings': [{
                'stage': 'TECHNOLOGY_PARAMETERS', 'code': 'TECHNOLOGY_PARAMETER_OUT_OF_RANGE'
                    if str(exc).startswith('TECHNOLOGY_PARAMETER_OUT_OF_RANGE:') else 'TECHNOLOGY_PARAMETER_CONFLICT',
                'message': str(exc), 'severity': 'BLOCKER',
            }]}
        rate_fields = {"bitrate_bps", "nominal_bitrate_bps", "data_bitrate_bps"}
        # A conventional stack declaration is not an actual configured IP path.
        # Validate the requested profile and explicitly supplied native layers;
        # report missing layer evidence separately without manufacturing inputs.
        unverified_stack_layers = [stack_id for stack_id in stack if stack_id != key
            and self._profiles[stack_id].definition.get('parameter_evidence_scope') == 'EXPLICIT_LAYER'
            and not any(field.startswith(prefix) for prefix in self._profiles[stack_id].definition.get('native_parameter_prefixes', ())
                        for field in parameters)]
        validation_stack = tuple(stack_id for stack_id in stack if stack_id not in unverified_stack_layers)
        supplied_rate_fields = set(parameters) & rate_fields
        stack_rate_fields = {
            field
            for stack_id in stack
            if stack_id in self._profiles
            for field in self._profiles[stack_id].rate_model.get("fields", ())
        }
        findings = [{
            "stage": "TECHNOLOGY_PARAMETERS",
            "code": "TECHNOLOGY_RATE_MODEL_MISMATCH",
            "message": f"{field} is not valid for {key} or its registered stack",
            "severity": "BLOCKER",
        } for field in sorted(supplied_rate_fields - stack_rate_fields)]
        stack_schema_fields = set(profile.get('parameter_schema', {})) | {
            field for stack_id in stack for field in self._profiles[stack_id].definition.get('required_parameters', ())}
        stack_schema_fields.update(field for stack_id in validation_stack
            if self._profiles[stack_id].definition.get('parameter_evidence_scope') == 'EXPLICIT_LAYER'
            for field in self._profiles[stack_id].definition.get('parameter_schema', {})
            if any(field.startswith(prefix) for prefix in self._profiles[stack_id].definition.get('native_parameter_prefixes', ())))
        registered_fields = self.parameter_keys()
        native_prefixes = {prefix for stack_id in stack
                           for prefix in self._profiles[stack_id].definition.get('native_parameter_prefixes', [])}
        undeclared_native_fields = {field for field in parameters
                                   if any(field.startswith(prefix) for prefix in native_prefixes)
                                   and field not in stack_schema_fields}
        findings.extend({
            'stage': 'TECHNOLOGY_PARAMETERS', 'code': 'TECHNOLOGY_PARAMETER_NOT_APPLICABLE',
            'message': f'{field} belongs to another technology, not the declared {key} stack',
            'parameter': field, 'severity': 'BLOCKER',
        } for field in sorted(((set(parameters) & registered_fields) - stack_schema_fields - rate_fields)
                              | undeclared_native_fields))
        shared_parameters = {field: value for field, value in parameters.items() if field not in rate_fields}
        for stack_id in validation_stack:
            allowed = set(self._profiles[stack_id].rate_model.get("fields") or ()) if stack_id in self._profiles else set()
            layer_native_fields = {field for field in self._profiles[stack_id].definition.get('parameter_schema', {})
                if self._profiles[stack_id].definition.get('parameter_evidence_scope') == 'EXPLICIT_LAYER'
                and any(field.startswith(prefix) for prefix in self._profiles[stack_id].definition.get('native_parameter_prefixes', ()))}
            layer_parameters = {
                **(shared_parameters if stack_id == key else {
                    field: value for field, value in shared_parameters.items()
                    if field in self._profiles[stack_id].definition.get('required_parameters', ()) or field in layer_native_fields}),
                **{field: parameters[field] for field in supplied_rate_fields & allowed},
            }
            for validator in self._validators.get(stack_id, ()):
                findings.extend(vars(item) for item in validator.validate({"parameters": layer_parameters}))
        # Validation of an empty/partial request must not certify a complete
        # physical transport. Catalog defaults are proposals, not supplied data.
        required_rates = {field for stack_id in validation_stack for field in
                          required_rate_fields(self._profiles[stack_id].rate_model, parameters)}
        missing = sorted(required_rates - supplied_rate_fields)
        if missing and not any(item["code"] == "TECHNOLOGY_RATE_MODEL_MISMATCH" for item in findings):
            already_missing = any(item["code"] == "TECHNOLOGY_PARAMETER_INVALID" for item in findings)
            if not already_missing:
                findings.extend({
                    "stage": "TECHNOLOGY_PARAMETERS", "code": "TECHNOLOGY_PARAMETER_MISSING",
                    "message": f"{field} requires an explicit value for {key}",
                    "parameter": field, "severity": "BLOCKER",
                } for field in missing)
        required_parameters = sorted({
            field for stack_id in validation_stack
            for field in self._profiles[stack_id].definition["required_parameters"]
        })
        for field in required_parameters:
            if field in stack_rate_fields:
                continue  # Rate validation above has stricter type/unit rules.
            value = parameters.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                findings.append({
                    "stage": "TECHNOLOGY_PARAMETERS", "code": "TECHNOLOGY_PARAMETER_MISSING",
                    "message": f"{field} requires an explicit value for {key}",
                    "parameter": field, "severity": "BLOCKER",
                })
        incomplete = findings and all(item["code"] in {
            'TECHNOLOGY_PARAMETER_SCOPE_UNVERIFIED',
            "TECHNOLOGY_PARAMETER_MISSING", "TECHNOLOGY_PARAMETER_INVALID",
        } for item in findings)
        return {"technology_id": key,
                "status": "UNVERIFIED" if incomplete else "INVALID" if findings else "VALID",
                "findings": findings, "required_parameters": required_parameters,
                "validation_scope": "DECLARED_PROFILE_PARAMETERS",
                "unverified_stack_layers": unverified_stack_layers,
                "stack_parameter_completeness": "UNVERIFIED" if unverified_stack_layers or findings else "COMPLETE_SUPPLIED_PARAMETERS",
                "required_parameter_completeness": "UNVERIFIED"}

    def change_parameters(self, previous_technology: str, target_technology: str, parameters: dict[str, Any]) -> dict[str, Any]:
        previous = self.profile(previous_technology)
        target = self.profile(target_technology)
        previous_fields = set(previous.get('parameter_schema') or {}) | set((previous.get("rate_model") or {}).get("fields") or ())
        target_fields = set(target.get('parameter_schema') or {}) | set((target.get("rate_model") or {}).get("fields") or ())
        retained = {key: value for key, value in parameters.items() if key not in previous_fields or key in target_fields}
        invalidated = sorted(key for key in parameters if key in previous_fields and key not in target_fields)
        validation = self.validate_parameters(target_technology, retained)
        return {
            "technology_id": self.normalize_id(target_technology), "parameters": retained,
            "invalidated_fields": invalidated, "validation": validation,
            "dependent_status": {name: "STALE" for name in ("capacity", "timing", "routing_feasibility", "simulation", "trace_expectations")},
        }

    def audit_bindings(self, bindings: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        findings: list[dict[str, Any]] = []
        for binding in bindings:
            technology_id = binding.get("technology_profile_id") or binding.get("technology_id") or binding.get("technology")
            result = self.validate_parameters(str(technology_id or ""), dict(binding.get("parameters") or {}))
            for finding in result["findings"]:
                findings.append({**finding, "binding_id": binding.get("binding_id") or binding.get("id"), "technology_id": result["technology_id"]})
        return findings

    def summary(self) -> dict[str, Any]:
        profiles = self.profiles()
        return {
            "technology_count": len(profiles),
            "implementation_status": {
                status.value: sum(profile["implementation_status"] == status.value for profile in profiles)
                for status in ImplementationStatus
            },
            "layers": [layer.value for layer in Layer],
            "technologies": profiles,
        }


class BindingResolver:
    def __init__(self, registry: TechnologyRegistry) -> None:
        self.registry = registry

    def resolve(
        self,
        *,
        requirement: TransportRequirement,
        hardware_capabilities: Iterable[str] = (),
        domain_profile: str | None = None,
    ) -> list[dict[str, Any]]:
        hardware = {str(item).lower() for item in hardware_capabilities}
        candidates: list[dict[str, Any]] = []
        for profile in self.registry.profiles():
            if profile["implementation_status"] not in {"IMPLEMENTED", "PARTIAL", "EXPERIMENTAL", "LEGACY"}:
                continue
            if domain_profile and profile["domain"] not in {domain_profile, "generic_networking", "custom"}:
                continue
            capabilities = profile["capabilities"]
            complexity = requirement.data_complexity.upper()
            if complexity in {"IMAGE_STREAM", "POINT_CLOUD", "AUDIO_STREAM"} and not capabilities["supports_streams"]:
                continue
            if requirement.safety and not capabilities["supports_safety_profile"]:
                continue
            if requirement.redundancy and not capabilities["supports_redundancy"]:
                continue
            required_interface = str(profile.get("hardware_interface") or "").lower()
            if hardware and not hardware.intersection({required_interface, profile['id'], *profile.get('hardware_capability_aliases', [])}):
                continue
            bitrate = int(profile.get("default_bitrate") or 0)
            if requirement.bandwidth_bps and bitrate and bitrate < requirement.bandwidth_bps:
                continue
            score = 100
            score += 15 if domain_profile == profile["domain"] else 0
            score += 10 if requirement.deterministic and profile.get("deterministic") else 0
            candidates.append({"technology_id": profile["id"], "score": score, "profile": profile})
        return sorted(candidates, key=lambda item: (-item["score"], item["technology_id"]))


class GeneratorResolver:
    def __init__(self, registry: TechnologyRegistry) -> None:
        self.registry = registry

    def resolve(self, binding: Any) -> Any:
        return self.registry.resolve_generator(binding.stack.technology_ids)
