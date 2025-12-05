from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import auth, campaigns, clients, reports, upload_batches

app = FastAPI(title="Google Ads Manual Reporting API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"]
    ,
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(clients.router)
app.include_router(campaigns.router)
app.include_router(upload_batches.router)
app.include_router(reports.router)


@app.get("/health")
def health():
    return {"status": "ok"}
