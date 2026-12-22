import httpx


class CoreAPIClient:

    def __init__(
        self,
        base_url: str,
        timeout: float = 10.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def health(self) -> dict:
        response = httpx.get(
            f"{self.base_url}/api/v1/health",
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def get_bgp_preferences(self) -> dict:
        response = httpx.get(
            f"{self.base_url}/api/v1/bgp/preferences",
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def apply_preferences(
        self,
        bilbao: int,
        donosti: int,
    ) -> dict:
        response = httpx.post(
            f"{self.base_url}/api/v1/bgp/preferences/apply",
            json={
                "bilbao": bilbao,
                "donosti": donosti,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()
