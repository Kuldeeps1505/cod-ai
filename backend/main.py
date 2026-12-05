import logging
from ipaddress import ip_address

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api_routes import router
from src.flux_client import OUTPUT_DIR
from src.providers.factory import load_settings

load_dotenv()
settings = load_settings()
logging.getLogger("codai.providers").setLevel(logging.INFO)
logging.getLogger("codai.providers").addHandler(logging.StreamHandler())

app = FastAPI(title="CoD AI API", description="Content Design AI Backend API", version="1.0.0")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")

DEMO_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]
if settings.demo:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_demo(request: Request, call_next):
        try:
            local = request.client is not None and ip_address(request.client.host).is_loopback
        except ValueError:
            local = False
        origin = request.headers.get("origin")
        if not local or (origin is not None and origin not in DEMO_ORIGINS):
            return JSONResponse(status_code=403, content={"detail": "Classroom mode is only available on this computer."})
        return await call_next(request)

app.add_middleware(
    CORSMiddleware,
    allow_origins=DEMO_ORIGINS if settings.demo else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api")


@app.get("/")
def read_root():
    return {"message": "Welcome to CoD AI Backend!"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1" if settings.demo else "0.0.0.0", port=8000, reload=True)
