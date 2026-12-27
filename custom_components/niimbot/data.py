"""Per-entry runtime state for the Niimbot integration."""

from asyncio import Task
from dataclasses import dataclass, field

from .cloud import LabelCloudLookup
from .coordinator import NiimbotCoordinator, NiimbotImageCoordinator
from .niimprint import NiimbotDevice


@dataclass
class NiimbotRuntimeData:
    """Everything a loaded config entry holds, attached as entry.runtime_data."""

    address: str
    device: NiimbotDevice
    coordinator: NiimbotCoordinator
    image_coordinator: NiimbotImageCoordinator
    cloud_lookup: LabelCloudLookup | None
    cloud_tasks: set[Task[None]] = field(default_factory=set)
