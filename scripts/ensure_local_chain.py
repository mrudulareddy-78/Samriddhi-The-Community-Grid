"""Wait for the local Ganache chain and deploy the contracts if they are not there yet.

Used by run_local_chain.bat. Reads POLYGON_RPC_URL / POLYGON_PRIVATE_KEY / CONTRACTS_DEPLOYMENT_FILE
from the environment (the .bat sets them to the local chain).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from web3 import Web3  # noqa: E402

from backend.config import Config  # noqa: E402


def main():
    w3 = Web3(Web3.HTTPProvider(Config.POLYGON_RPC_URL, request_kwargs={"timeout": 5}))
    print(f"Waiting for local blockchain at {Config.POLYGON_RPC_URL} ...")
    for _ in range(90):
        try:
            if w3.is_connected():
                break
        except Exception:
            pass
        time.sleep(2)
    else:
        sys.exit("Local blockchain did not start. Is Node.js installed? (node --version)")
    print(f"Local blockchain is up (chain id {w3.eth.chain_id}).")

    dep = Config.DEPLOYMENT_FILE
    if dep.exists():
        addr = json.loads(dep.read_text(encoding="utf-8"))["contracts"].get("AuditVault")
        if addr and w3.eth.get_code(Web3.to_checksum_address(addr)) not in (b"", b"\x00"):
            print("Contracts already deployed.")
            return
        print("Chain was reset - redeploying contracts.")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "deploy_contracts.py")], check=True)


if __name__ == "__main__":
    main()
