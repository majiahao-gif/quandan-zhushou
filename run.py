import uvicorn
from app.config.config import ServerConfig
uvicorn.run("app:app", host=ServerConfig.host, port=ServerConfig.port)