from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from pydantic import BaseModel

router = APIRouter()

class Customer(BaseModel):
    id: int
    name: str
    mobile: str

# Mock database for demonstration purposes
customers_db = [
    Customer(id=1, name="John Doe", mobile="1234567890"),
    Customer(id=2, name="Jane Smith", mobile="0987654321"),
]

@router.get("/search/", response_model=List[Customer])
async def search_customers(
    name: Optional[str] = Query(None, description="Search by customer name"),
    mobile: Optional[str] = Query(None, description="Search by customer mobile number"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1)
):
    start_index = (page - 1) * limit
    end_index = start_index + limit
    
    filtered_customers = customers_db

    if name:
        filtered_customers = [c for c in filtered_customers if name.lower() in c.name.lower()]
    
    if mobile:
        filtered_customers = [c for c in filtered_customers if mobile == c.mobile]
    
    paginated_customers = filtered_customers[start_index:end_index]

    return paginated_customers

@router.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return {"error": str(exc.detail)}
