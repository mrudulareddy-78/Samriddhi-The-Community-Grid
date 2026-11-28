"""Deploy the seven Samriddhi contracts to Polygon Amoy (or any EVM RPC) – OPTIONAL.

Prerequisites
  1. pip install -r requirements-blockchain.txt
  2. In .env set POLYGON_RPC_URL (e.g. https://rpc-amoy.polygon.technology) and POLYGON_PRIVATE_KEY
     of a TEST wallet funded with Amoy POL from a faucet. Never use a wallet holding real funds.
  3. python scripts/deploy_contracts.py

Writes blockchain/deployments/amoy.json. Restart `python run.py`; the console then shows
"Blockchain: blockchain – Connected to polygon-amoy" and new governance events are sent on-chain.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import Config  # noqa: E402
from backend.blockchain import deploy_all  # noqa: E402


def main():
    if not Config.POLYGON_RPC_URL or not Config.POLYGON_PRIVATE_KEY:
        sys.exit("Set POLYGON_RPC_URL and POLYGON_PRIVATE_KEY in .env first (see .env.example).")
    try:
        from web3 import Web3
    except ImportError:
        sys.exit("web3 is not installed: pip install -r requirements-blockchain.txt")
    w3 = Web3(Web3.HTTPProvider(Config.POLYGON_RPC_URL, request_kwargs={"timeout": 60}))
    if not w3.is_connected():
        sys.exit(f"Cannot reach RPC {Config.POLYGON_RPC_URL}")
    acct = w3.eth.account.from_key(Config.POLYGON_PRIVATE_KEY)
    chain_id = w3.eth.chain_id
    bal = w3.from_wei(w3.eth.get_balance(acct.address), "ether")
    print(f"Deploying from {acct.address} on chain {chain_id} (balance {bal} POL)")
    if bal == 0:
        sys.exit("Wallet balance is 0 – get test POL from the Polygon Amoy faucet first.")
    addrs = deploy_all(w3, acct.address, Config.POLYGON_PRIVATE_KEY, chain_id)
    Config.DEPLOYMENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    Config.DEPLOYMENT_FILE.write_text(json.dumps({
        "network": "polygon-amoy" if chain_id == 80002 else f"chain-{chain_id}", "chainId": chain_id,
        "deployer": acct.address, "deployedAt": datetime.now(timezone.utc).isoformat(), "contracts": addrs}, indent=2))
    print(f"Saved {Config.DEPLOYMENT_FILE}. Restart the app to enable on-chain recording.")


if __name__ == "__main__":
    main()
