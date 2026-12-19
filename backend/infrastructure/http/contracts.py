"""Validate against immutable contracts, without coercion or network resolution."""
import json
import re
from hashlib import sha256
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError, validators

ROOT = Path(__file__).resolve().parents[3]
DELIVERY_SCHEMA = "specs/migration/r02-v1/delivery-v1.schema.json"


@lru_cache(maxsize=1)
def lesson_node_check():
    """Specialize only the exact frozen recursive schema. A change to any
    lesson definition returns the whole subtree to the regular validator.
    """
    definitions = document(DELIVERY_SCHEMA)["$defs"]
    lessons = {k: v for k, v in definitions.items() if k.startswith("Lesson")}
    digest = sha256(json.dumps(lessons, sort_keys=True).encode()).hexdigest()
    if digest != "37885d1b1114a801534e53b63d7401337fd5c00855d140a91c99d8b1197d3bb0":
        return None

    # Disjoint required kind values prove exclusive membership in oneOf.
    fields = {}
    for branch in lessons["LessonNode"]["oneOf"]:
        definition = lessons[branch["$ref"].removeprefix("#/$defs/")]
        kind = definition["properties"]["kind"]
        for label in kind.get("enum", [kind.get("const")]):
            fields[label] = frozenset(definition["required"])
    tags = frozenset(lessons["LessonTag"]["enum"])
    names = lessons["LessonInteractiveNode"]["properties"]["name"]["enum"]
    disclosures = lessons["LessonSelfCheckNode"]["properties"]["disclosure"]["enum"]
    attrs = lessons["LessonAttrs"]
    forbidden = re.compile(attrs["propertyNames"]["not"]["pattern"])
    patterns = {key: re.compile(prop["pattern"]) for key, prop in attrs["properties"].items()}

    def valid_attrs(values):
        if type(values) is not dict:
            return False
        for key, value in values.items():
            if type(key) is not str or forbidden.search(key):
                return False
            if key in patterns:
                if type(value) is not str or not patterns[key].search(value):
                    return False
            elif type(value) not in (str, int, float):
                return False
        return True

    def nodes(values):
        return type(values) is list and all(map(check, values))

    def check(node):
        if type(node) is not dict:
            return False
        kind = node.get("kind")
        if type(kind) is not str or fields.get(kind) != node.keys():
            return False
        if kind == "text":
            return type(node["text"]) is str
        if kind == "interactive":
            return (type(node["name"]) is str and node["name"] in names
                    and type(node["id"]) is str and len(node["id"]) >= 1)
        if not valid_attrs(node["attrs"]):
            return False
        if kind == "selfCheck":
            return (type(node["disclosure"]) is str and node["disclosure"] in disclosures
                    and nodes(node["question"]) and nodes(node["answer"]))
        return type(node["tag"]) is str and node["tag"] in tags and nodes(node["children"])

    return check


def one_of_for_delivery(validator, branches, instance, schema):
    """Check exclusive membership without expanding every rejected subtree."""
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
        check = lesson_node_check()
        if check is not None and check(instance):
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
    definitions.update(document("specs/api/schemas/adaptive-n016.json")["$defs"])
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
