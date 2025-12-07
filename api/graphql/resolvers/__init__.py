# =============================================================================
# GraphQL Resolvers
# =============================================================================

from . import sensor_resolver
from . import prediction_resolver
from . import control_resolver
from . import monitoring_resolver
from . import report_resolver

__all__ = [
    "sensor_resolver",
    "prediction_resolver",
    "control_resolver",
    "monitoring_resolver",
    "report_resolver",
]
