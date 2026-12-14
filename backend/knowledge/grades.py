"""Reviewed Knowledge extension. Pilot identities and edges remain immutable."""
from uuid import uuid4

import sqlalchemy as sa

from .graph import GraphError, PILOT_VERSION
from .models import skill
from .repository import read_pilot_graph
from .vocabulary import LABELS, VERSION


def install_grades(connection, grades):
    """Caller owns the bank transaction. Never mutate pilot nodes or dependency edges."""
    connection.execute(sa.text("SELECT pg_advisory_xact_lock(hashtextextended('mathstart.knowledge.pilot-v1', 0))"))
    graph = read_pilot_graph(connection)
    if graph is None or any(not node.active for node in graph.skills) or grades.keys() != LABELS.keys():
        raise GraphError('Incomplete Knowledge inventory')
    pilot = {node.code for node in graph.skills}
    expected = {
        code: dict(name=LABELS[code][0], description=LABELS[code][1], active=True,
                   grade_min=min(grades[code]), grade_max=max(grades[code]), graph_version=VERSION)
        for code in grades.keys() - pilot
    }
    installed = {}
    for row in connection.execute(sa.select(skill).order_by(skill.c.code).with_for_update(read=True)).mappings():
        code = row['code']
        if code in pilot:
            if row['graph_version'] != PILOT_VERSION or not row['active']:
                raise GraphError('Inactive pilot node')
        elif code in expected:
            if any(row[key] != value for key, value in expected[code].items()):
                raise GraphError('Knowledge definition conflict')
        elif row['active'] or row['graph_version'] == VERSION:
            raise GraphError('Unexpected Knowledge scope')
        else:
            continue
        installed[code] = row['id']
    missing = sorted(expected.keys() - installed.keys())
    if missing:
        if len(missing) != len(expected):
            raise GraphError('Partial Knowledge installation')
        for code in missing:
            installed[code] = uuid4()
        connection.execute(skill.insert(), [dict(id=installed[c], code=c, **expected[c]) for c in missing])
    return installed
