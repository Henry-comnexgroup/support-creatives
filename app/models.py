"""Import every module's models here so Base.metadata, and Alembic autogenerate, see all tables."""

from app.modules.chat import models as chat_models  # noqa: F401
from app.modules.gmail_accounts import models as gmail_accounts_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.mcp import models as mcp_models  # noqa: F401
from app.modules.media import models as media_models  # noqa: F401
from app.modules.muse_bridge import models as muse_bridge_models  # noqa: F401
from app.modules.muse_login import models as muse_login_models  # noqa: F401
from app.modules.profiles import models as profiles_models  # noqa: F401
from app.modules.proxies import models as proxies_models  # noqa: F401
from app.modules.xpaths import models as xpaths_models  # noqa: F401
