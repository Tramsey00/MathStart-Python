"""Compare the release fast path with the unmodified delivery schema."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator

from backend.infrastructure.http import contracts
from backend.infrastructure.http.transport import APIError


class LessonNodeTests(unittest.TestCase):
    def test_node_equivalence(self):
        bundle = contracts.document(contracts.DELIVERY_SCHEMA)
        reference = Draft202012Validator({"$defs": bundle["$defs"], "$ref": "#/$defs/LessonNode"})
        check = contracts.lesson_node_check()
        self.assertIsNotNone(check)
        text = {"kind": "text", "text": ""}
        element = {"kind": "element", "tag": "a", "attrs": {"href": "/a", "n": 2.5}, "children": [text]}
        interactive = {"kind": "interactive", "id": "a", "name": "linear"}
        disclosure = {"kind": "selfCheck", "question": [element], "answer": [interactive],
                      "attrs": {}, "disclosure": "solution"}
        cases = [None, [], {}, {"kind": "unknown"}, dict(disclosure, answer=[dict(text, text=False)])]
        for valid in (text, element, interactive, disclosure,
                      *(dict(element, kind=k) for k in ("paragraph", "note", "example", "table", "figure"))):
            cases.extend([valid, dict(valid, extra=True)])
            for key in valid:
                cases.append({k: v for k, v in valid.items() if k != key})
                for value in (None, False, 0, "", "unknown", [], {}):
                    cases.append({**valid, key: value})
        for key in ("href", "xlink:href", "src", "on", "ONclick", "other"):
            for value in (" //host", "javascript:x", "data:x", "vbscript:x", "/path", 1, True, None, {}):
                cases.append(dict(element, attrs={key: value}))

        for node in cases:
            with self.subTest(node=node):
                expected = reference.is_valid(node)
                self.assertEqual(check(node), expected)
                if expected:
                    contracts.validate(node, "LessonNode", True)
                else:
                    with self.assertRaises(APIError):
                        contracts.validate(node, "LessonNode", True)

    def test_changed_schema_disables_specialization(self):
        bundle = deepcopy(contracts.document(contracts.DELIVERY_SCHEMA))
        bundle["$defs"]["LessonTextNode"]["properties"]["text"]["minLength"] = 1
        with patch.object(contracts, "document", return_value=bundle):
            self.assertIsNone(contracts.lesson_node_check.__wrapped__())
