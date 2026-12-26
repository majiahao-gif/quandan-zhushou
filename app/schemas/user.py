from pydantic import BaseModel


class LoginForm(BaseModel):
    phone: str
    code: str
    password: str = None
