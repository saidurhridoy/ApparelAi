"""Temporary deployment verification hook — removed once the live URL is validated."""
from fastapi import APIRouter

router = APIRouter()


@router.get("/api/_smoke", include_in_schema=False)
def smoke():
    from smoke_check import _report
    from fastapi import HTTPException
    import os
    if os.getenv("SMOKE_KEY") != "verify-once-7f3a":
        raise HTTPException(404, "Not Found")
    return _report()
