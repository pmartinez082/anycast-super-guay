import re
import subprocess


class FRRClient:

    COMMANDS = {
        "bgp_summary": ["show", "ip", "bgp", "summary"],
        "route_maps": ["show", "route-map"],
        "bgp_routes": ["show", "ip", "bgp"],
        "running_config": ["show", "running-config"],
    }

    def execute(self, command_name: str) -> str:
        if command_name not in self.COMMANDS:
            raise ValueError("Unsupported FRR command")

        command = [
            "sudo",
            "-n",
            "/usr/local/sbin/pop-frr-read",
            command_name,
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())

        return result.stdout

    def apply_preferences(self, bilbao: int, donosti: int) -> str:
        command = [
            "sudo",
            "-n",
            "/usr/local/sbin/pop-bgp-preferences",
            str(bilbao),
            str(donosti),
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

        if result.returncode != 0:
            raise RuntimeError(
                result.stderr.strip() or "FRR preference update failed"
            )

        return result.stdout.strip()

    def get_bgp_preferences(self) -> dict[str, int]:
        output = self.execute("running_config")
        preferences: dict[str, int] = {}

        for pop in ("BILBAO", "DONOSTI"):
            pattern = (
                rf"(?ms)^route-map PREFER-{pop} permit 10\s*\n"
                rf"(.*?)(?=^route-map |\Z)"
            )
            match = re.search(pattern, output)

            if not match:
                raise RuntimeError(f"Route-map PREFER-{pop} not found")

            local_pref = re.search(
                r"(?m)^\s*set local-preference (\d+)\s*$",
                match.group(1),
            )

            if not local_pref:
                raise RuntimeError(f"Local preference for {pop} not found")

            preferences[pop.lower()] = int(local_pref.group(1))

        return preferences
