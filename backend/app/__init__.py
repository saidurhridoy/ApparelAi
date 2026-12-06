"""AI Merchandiser BD backend package.

Environment is loaded here, before any module reads ``os.environ``: a local
``backend/.env`` (git-ignored) supplies development keys, while a platform-set
variable always wins because dotenv never overrides an existing value.
"""
import os

try:  # optional: the serverless bundle may omit dotenv
    from dotenv import load_dotenv

    _here = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(os.path.join(os.path.dirname(_here), ".env"))
    load_dotenv()
except Exception:  # pragma: no cover - import guard only
    pass
