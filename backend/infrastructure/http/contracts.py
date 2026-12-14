"""Validate against immutable contracts, without coercion or network resolution."""
import json
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError, validators

ROOT = Path(__file__).resolve().parents[3]
DELIVERY_SCHEMA = "specs/migration/r02-v1/delivery-v1.schema.json"


@lru_cache(maxsize=1)
def lesson_node_discriminator():
    definitions = document(DELIVERY_SCHEMA)["$defs"]
    branches = definitions["LessonNode"]["oneOf"]
    by_kind = {}
    for index, branch in enumerate(branches):
        definition = definitions[branch["$ref"].removeprefix("#/$defs/")]
        kind = definition["properties"]["kind"]
        for label in kind.get("enum", [kind.get("const")]):
            if "kind" not in definition["required"] or not isinstance(label, str) or label in by_kind:
                return branches, None
            by_kind[label] = index
    return branches, by_kind


@lru_cache(maxsize=1)
def lesson_node_schemas():
    definitions = document(DELIVERY_SCHEMA)["$defs"]
    node = definitions["LessonNode"]

    def has_scope(value):
        if isinstance(value, dict):
            return bool(value.keys() & {"$id", "$schema", "$dynamicRef", "$dynamicAnchor", "$anchor"}) or any(
                has_scope(child) for child in value.values())
        return isinstance(value, list) and any(has_scope(child) for child in value)

    # These are pointers in the already-loaded, scope-free frozen bundle.
    # Fall back to the resolver if a future schema introduces its own resource scope.
    if has_scope(definitions):
        return None
    branches = node["oneOf"]
    if any(set(branch) != {"$ref"} or not branch["$ref"].startswith("#/$defs/")
           or branch["$ref"][8:] not in definitions for branch in branches):
        return None
    return node, tuple(definitions[branch["$ref"][8:]] for branch in branches)


def one_of_for_delivery(validator, branches, instance, schema):
    """Check exclusive membership without expanding every rejected subtree."""
    lesson_branches, by_kind = lesson_node_discriminator()
    if branches is lesson_branches and by_kind is not None and isinstance(instance, dict):
        kind = instance.get("kind")
        index = by_kind.get(kind) if isinstance(kind, str) else None
        if index is None:
            yield ValidationError("Unknown lesson node kind")
        else:
            local = lesson_node_schemas() if _verified_lesson_documents.get() is not None else None
            yield from validator.descend(instance, local[1][index] if local else branches[index], schema_path=index)
        return
    matches = 0
    for branch in branches:
        if next(validator.descend(instance, branch), None) is None:
            matches += 1
            if matches > 1:
                break
    if matches != 1:
        yield ValidationError("Exactly one delivery schema branch must match")


_verified_lesson_documents = ContextVar("verified_lesson_documents", default=None)
_validate_reference = Draft202012Validator.VALIDATORS["$ref"]


def delivery_reference(validator, reference, instance, schema):
    memo = _verified_lesson_documents.get()
    if memo is not None and reference == "#/$defs/LessonNode":
        local = lesson_node_schemas()
        if local is not None:
            yield from validator.descend(instance, local[0])
            return
    if memo is None or reference != "#/$defs/LessonDocument" or not isinstance(instance, dict):
        yield from _validate_reference(validator, reference, instance, schema)
        return
    key = id(instance)
    if memo.get(key) is instance:
        return
    for error in _validate_reference(validator, reference, instance, schema):
        yield error
        return
    # The frozen delivery schema refers to the same document from properties and both
    # renderer conditions. Reuse success only within this single validation of the object.
    memo[key] = instance


DeliveryValidator = validators.extend(Draft202012Validator, {
    "oneOf": one_of_for_delivery, "$ref": delivery_reference,
})


@lru_cache(maxsize=None)
def document(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def runtime_dto():
    base = document("specs/api/schemas/dto-v1.schema.json")
    additions = document("specs/api/schemas/practice-dto-v1.addendum.json")
    definitions = dict(base["$defs"])
    for name, fields in additions.items():
        original = definitions[name]
        if original["properties"].keys() & fields.keys():
            raise ValueError(f"Practice DTO fields overwrite {name}")
        definitions[name] = {**original, "properties": {**original["properties"], **fields}}
    practice = document("specs/api/schemas/practice-flow-v2.schema.json")["$defs"]
    if practice.keys() & definitions.keys():
        raise ValueError("Practice flow schema overrides an existing DTO")
    definitions.update(practice)
    guided = document("specs/api/schemas/adaptive-v1.addendum.json")
    for name in ("DiagnosticSession", "PracticeSession"):
        original = definitions[name]
        definitions[name] = {**original, "properties": {**original["properties"], "results": guided["results"]},
                             "required": [*original["required"], "results"]}
    original = definitions["PracticeCreateRequest"]
    definitions["PracticeCreateRequest"] = {**original, "properties": {
        **original["properties"], "origin_exercise_id": guided["origin_exercise_id"]}}
    definitions.update(guided["$defs"])
    history = document("specs/api/schemas/attempt-history-v1.addendum.json")["$defs"]
    if history.keys() & definitions.keys():
        raise ValueError("Attempt history schema overrides an existing DTO")
    return {**base, "$defs": {**definitions, **history}}


@lru_cache(maxsize=None)
def validator(name, delivery=False):
    bundle = document(DELIVERY_SCHEMA) if delivery else runtime_dto()
    schema_validator = DeliveryValidator if delivery else Draft202012Validator
    return schema_validator({"$defs": bundle["$defs"], "$ref": "#/$defs/" + name}, format_checker=FormatChecker())


def validate(value, name, delivery=False):
    schema = validator(name, delivery)
    if delivery:
        scope = _verified_lesson_documents.set({})
        try:
            valid = schema.is_valid(value)
        finally:
            _verified_lesson_documents.reset(scope)
    else:
        valid = schema.is_valid(value)
    if not valid:
        from .transport import unavailable
        raise unavailable()
    return value
