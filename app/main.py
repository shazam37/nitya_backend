from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.routers import wiki, conversations, documents, schemes, payments, user

app = FastAPI(
    title="Nitya API",
    version="1.0.0",
    description="AI life assistant for Indian citizens",
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(wiki.router, prefix="/v1/wiki", tags=["wiki"])
app.include_router(conversations.router, prefix="/v1/conversations", tags=["conversations"])
app.include_router(documents.router, prefix="/v1/documents", tags=["documents"])
app.include_router(schemes.router, prefix="/v1/schemes", tags=["schemes"])
app.include_router(payments.router, prefix="/v1/payments", tags=["payments"])
app.include_router(user.router, prefix="/v1/me", tags=["user"])


@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0", "env": settings.ENVIRONMENT}
