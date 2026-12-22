from fastapi import FastAPI, HTTPException

from app.frr import FRRClient
from pydantic import BaseModel, Field

app = FastAPI(
    title="PoP Core API",
    version="1.0.0",
    description="REST API for FRRouting management",
)

frr = FRRClient()

class BGPPreferencesRequest(BaseModel):
    bilbao: int = Field(ge=0, le=1000)
    donosti: int = Field(ge=0, le=1000)


@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "service": "pop-core-api",
    }


@app.get("/api/v1/bgp/status")
def bgp_status():
    try:
        output = frr.execute("bgp_summary")

        return {
            "status": "ok",
            "output": output,
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error),
        )


@app.get("/api/v1/bgp/preferences")
def bgp_preferences():
    try:
        preferences = frr.get_bgp_preferences()

        return {
            "status": "ok",
            "preferences": preferences,
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error),
        )


@app.get("/api/v1/bgp/routes")
def bgp_routes():
    try:
        output = frr.execute("bgp_routes")

        return {
            "status": "ok",
            "output": output,
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error),
        )

@app.post("/api/v1/bgp/preferences")
def update_bgp_preferences(request: BGPPreferencesRequest):
    commands = [
        f"route-map PREFER-BILBAO permit 10",
        f"set local-preference {request.bilbao}",
        f"route-map PREFER-DONOSTI permit 10",
        f"set local-preference {request.donosti}",
    ]

    return {
        "status": "dry-run",
        "message": "No se han aplicado cambios en FRR",
        "requested_preferences": {
            "bilbao": request.bilbao,
            "donosti": request.donosti,
        },
        "commands": commands,
    }
@app.post("/api/v1/bgp/preferences/apply")
def apply_bgp_preferences(request: BGPPreferencesRequest):
    try:
        output = frr.apply_preferences(
            bilbao=request.bilbao,
            donosti=request.donosti,
        )

        return {
            "status": "success",
            "message": "BGP preferences applied",
            "preferences": {
                "bilbao": request.bilbao,
                "donosti": request.donosti,
            },
            "output": output,
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error),
        )


@app.get("/api/v1/bgp/preferences")
def bgp_preferences():
    try:
        preferences = frr.get_bgp_preferences()

        return {
            "status": "ok",
            "preferences": preferences,
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error),
        )
