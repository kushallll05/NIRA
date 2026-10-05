from memory.formation import MemoryFormation
from memory.manager import MemoryManager
from memory.store import MemoryStore



def test_memory_persists_across_managers(tmp_path) -> None:
    database_path = tmp_path / "test_memory.db"

    first_store = MemoryStore(
        database_path=str(database_path)
    )

    first_manager = MemoryManager(
        store=first_store
    )

    memory = first_manager.remember(
        content="Kushal prefers dark mode.",
        memory_type="preference",
        importance=0.9,
    )

    second_store = MemoryStore(
        database_path=str(database_path)
    )

    second_manager = MemoryManager(
        store=second_store
    )

    restored_memory = second_manager.get(
        memory.memory_id
    )

    assert restored_memory is not None
    assert restored_memory.memory_id == memory.memory_id
    assert restored_memory.content == (
        "Kushal prefers dark mode."
    )
    assert restored_memory.memory_type == "preference"
    assert restored_memory.importance == 0.9

def test_memory_retrieval(tmp_path) -> None:
    database_path = tmp_path / "test_memory.db"

    store = MemoryStore(
        database_path=str(database_path)
    )

    manager = MemoryManager(
        store=store
    )

    manager.remember(
        content="Kushal prefers dark mode.",
        memory_type="preference",
        importance=0.9,
    )

    manager.remember(
        content="Kushal is building Nira.",
        memory_type="project",
        importance=0.8,
    )

    results = manager.search(
        "What mode does Kushal prefer?"
    )

    assert len(results) > 0

    assert results[0].content == (
        "Kushal prefers dark mode."
    )

def test_memory_formation_detects_preference(
    tmp_path,
) -> None:
    database_path = tmp_path / "test_memory.db"

    manager = MemoryManager(
        store=MemoryStore(
            database_path=str(database_path)
        )
    )

    formation = MemoryFormation(
        memory=manager
    )

    decision = formation.evaluate(
        "I prefer dark mode."
    )

    assert decision.should_remember
    assert decision.memory_type == "preference"
    assert decision.importance == 0.8


def test_memory_formation_ignores_normal_question(
    tmp_path,
) -> None:
    database_path = tmp_path / "test_memory.db"

    manager = MemoryManager(
        store=MemoryStore(
            database_path=str(database_path)
        )
    )

    formation = MemoryFormation(
        memory=manager
    )

    decision = formation.evaluate(
        "What is the weather today?"
    )

    assert not decision.should_remember


def test_memory_formation_stores_memory(
    tmp_path,
) -> None:
    database_path = tmp_path / "test_memory.db"

    manager = MemoryManager(
        store=MemoryStore(
            database_path=str(database_path)
        )
    )

    formation = MemoryFormation(
        memory=manager
    )

    memory = formation.process(
        "I am building Nira."
    )

    assert memory is not None
    assert memory.memory_type == "project"
    assert memory.content == "I am building Nira."

    stored = manager.get(
        memory.memory_id
    )

    assert stored is not None
    assert stored.content == "I am building Nira."   