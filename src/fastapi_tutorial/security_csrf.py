from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status

from fastapi_tutorial.core.config import settings


def require_trusted_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    fetch_site = request.headers.get("sec-fetch-site")

    trusted_origin = settings.FRONTEND_BASE_URL.rstrip("/")

    # Reject requests explicitly identified as cross-site.
    if fetch_site == "cross-site":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-site request rejected",
        )

    if origin:
        if origin.rstrip("/") != trusted_origin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Untrusted request origin",
            )
        return

    # Fallback for clients that send Referer instead of Origin.
    if referer:
        parsed = urlsplit(referer)
        referer_origin = f"{parsed.scheme}://{parsed.netloc}"

        if referer_origin != trusted_origin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Untrusted request origin",
            )
        return

    # Cookie-authenticated browser requests must provide
    # origin evidence. CLI clients can supply Origin explicitly.
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Missing Origin or Referer header",
    )
