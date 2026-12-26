"""Deleting a memory key that was never remembered leaves nothing behind."""

from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from langbot.pkg.entity.persistence.base import Base
from langbot.pkg.entity.persistence.workflow import WorkflowMemory
from langbot.pkg.persistence.mgr import PersistenceManager
from langbot.pkg.workflow.memory import RunMemory, apply_items

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def memory():
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    persistence = PersistenceManager(SimpleNamespace())
    persistence.db = SimpleNamespace(get_engine=lambda: engine)
    async with engine.begin() as connection:
        await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=[WorkflowMemory.__table__]))
    yield RunMemory(persistence, 'workspace', 'wf', 'qq', 'user', None)
    await engine.dispose()


async def stored(memory):
    rows = await memory.manager.execute_async(sa.select(WorkflowMemory.key, WorkflowMemory.value))
    return {row.key: row.value for row in rows}


async def test_deleting_a_missing_nested_key_creates_no_parents():
    values = {'kept': {'a': 1}}
    assert apply_items(values, [{'key': 'x.y.z', 'op': 'delete'}, {'key': 'kept.b.c', 'op': 'delete'}]) == {
        'x.y.z': None,
        'kept.b.c': None,
    }
    assert values == {'kept': {'a': 1}}


async def test_deleting_below_a_plain_value_is_still_an_error():
    with pytest.raises(ValueError, match='not a map'):
        apply_items({'x': 'text'}, [{'key': 'x.y', 'op': 'delete'}])


@pytest.mark.parametrize('key', ['x', 'x.y', 'x.y.z'])
async def test_a_no_op_delete_stores_no_row(memory, key):
    assert await memory.write('user', [{'key': key, 'op': 'delete'}]) == {key: None}
    assert await stored(memory) == {}
    assert memory.values['user'] == {}


async def test_new_and_existing_roots_are_written_as_before(memory):
    await memory.write('user', [{'key': 'n', 'op': 'increment', 'value': 2}, {'key': 'm.a', 'value': 1}])
    await memory.write('user', [{'key': 'l', 'op': 'append', 'value': 'v'}, {'key': 'm.b', 'value': 2}])
    await memory.write('user', [{'key': 'm.a', 'op': 'delete'}, {'key': 'n', 'op': 'increment', 'value': 1}])
    assert await stored(memory) == {'n': '3', 'm': '{"b": 2}', 'l': '["v"]'}
    assert await memory.read('user') == {'n': 3, 'm': {'b': 2}, 'l': ['v']}
