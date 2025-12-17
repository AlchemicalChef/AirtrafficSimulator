"""
Network dynamics module for air traffic simulation.

This module models network-wide phenomena including:
- Delay propagation and cascading
- Congestion waves
- Bottleneck identification
- System resilience metrics
"""

from atcsim.network.delay_propagation import (
    DelayPropagationNetwork,
    Delay,
    PropagatedDelay,
    DelayType,
    PropagationPath,
    CascadeSimulator,
    create_delay_network,
)
from atcsim.network.connections import (
    # Enums
    ConnectionType,
    ConnectionStatus,
    MisconnectReason,
    # Data classes
    MCTRule,
    PassengerConnection,
    MissedConnection,
    ConnectionAnalytics,
    # Managers
    MCTDatabase,
    ConnectionManager,
    # Factory functions
    create_connection_manager,
    create_mct_database,
    add_custom_mct_rule,
)

__all__ = [
    # Delay Propagation
    "DelayPropagationNetwork",
    "Delay",
    "PropagatedDelay",
    "DelayType",
    "PropagationPath",
    "CascadeSimulator",
    "create_delay_network",
    # Connection Management
    "ConnectionType",
    "ConnectionStatus",
    "MisconnectReason",
    "MCTRule",
    "PassengerConnection",
    "MissedConnection",
    "ConnectionAnalytics",
    "MCTDatabase",
    "ConnectionManager",
    "create_connection_manager",
    "create_mct_database",
    "add_custom_mct_rule",
]
