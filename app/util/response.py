from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder as encoder
class Result:
    @staticmethod
    def success(msg="success", data:any=None):
        content = {
            "code": 0 ,
            "success": True,
            "msg": msg,
            "data": data
        }
        return JSONResponse(content=encoder(content))

    @staticmethod
    def error(msg="error",status_code=None):
        content = {
            "code": 1 ,
            "success": False,
            "errorMsg": msg
        }
        if status_code:
            return JSONResponse(content=encoder(content),status_code=status_code)
        return JSONResponse(content=encoder(content))
