from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from fastapi.staticfiles import StaticFiles
from app.config import APP_NAME, APP_VERSION, BASE_DIR
from app.api import health, claims, predict
from app.db.crud import DatabaseError
from app.db.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()          # creates the tables when the backend starts
    yield


app = FastAPI(
    title=APP_NAME, version=APP_VERSION, lifespan=lifespan,
    description="Fraud RISK scoring for automobile insurance claims. Scores are "
                "estimates for human review, not proof of fraud.")

# Lets a web page (frontend) call this API. For a real deployment, list exact origins.
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

app.include_router(health.router)
app.include_router(claims.router)
app.include_router(predict.router)
app.mount("/app", StaticFiles(directory=BASE_DIR / "frontend", html=True), name="frontend")


@app.exception_handler(DatabaseError)
async def database_error_handler(request: Request, exc: DatabaseError):
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError):
    return JSONResponse(status_code=500, content={"detail": "Database error."})


@app.get("/")
def home():
    return {"message": "FraudShield backend is running", "docs": "/docs"}