from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Type


@dataclass(frozen=True)
class DomainEvent:
    user_id: str


@dataclass(frozen=True)
class TaskCompletedEvent(DomainEvent):
    task_id: str
    user_skill_id: str | None = None


@dataclass(frozen=True)
class SubskillToggledEvent(DomainEvent):
    user_skill_id: str
    progress: int


class DomainEventBus:
    """Lightweight in-process Observer bus decoupling side effects from use-cases."""

    def __init__(self) -> None:
        self._handlers: Dict[Type[DomainEvent], List[Callable[[Any], None]]] = defaultdict(list)

    def subscribe(self, event_type: Type[DomainEvent], handler: Callable[[Any], None]) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event: DomainEvent) -> None:
        for handler in self._handlers.get(type(event), []):
            handler(event)
