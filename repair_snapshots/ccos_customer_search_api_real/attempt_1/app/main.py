from fastapi import FastAPI
from app.api.customer_search import router as customer_search_router

app = FastAPI()

app.include_router(customer_search_router, prefix="/api/v1")
