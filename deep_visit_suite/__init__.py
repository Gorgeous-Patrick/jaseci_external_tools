"""Ten fixed deep native-Jac applications; no runtime or DB initialization."""
from .catalog import CATALOG, catalog, operations
from .fixtures import make_fixture
from .oracle import reference, depth_evidence, validate_fixture
from .prepare import prepare_case,adapter
