from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, RedirectResponse

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"
PAGES = {"catalog": "catalog.html", "customers": "customers.html", "orders": "orders.html", "config": "config.html"}

router = APIRouter(include_in_schema=False)


@router.get("/")
def root() -> RedirectResponse:
    return RedirectResponse("/catalog")


def _page(filename: str):
    def serve() -> FileResponse:
        return FileResponse(STATIC_DIR / "pages" / filename, media_type="text/html; charset=utf-8")

    return serve


for _name, _file in PAGES.items():
    router.add_api_route(f"/{_name}", _page(_file), methods=["GET"], name=f"page_{_name}")
