from pydantic import BaseModel

class ConnectionsCategory(BaseModel):
    id: str
    connections: set[str]
    description: str
