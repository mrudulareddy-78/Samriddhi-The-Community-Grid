"""Optional Polygon Amoy integration with an honest local fallback.

Mode selection
--------------
* **polygon** – enabled only when `web3` is installed AND POLYGON_RPC_URL,
  POLYGON_PRIVATE_KEY are set AND a deployment file with contract addresses
  exists. Governance events are queued and sent as real transactions by a
  background worker; the stored tx hash comes from the network receipt.
* **local** – default. Events are recorded in `chain_records` with
  network='local-hash-chain', status='local-only', and NO transaction hash.
  The UI states explicitly that these are not on a blockchain.
"""
import json
import logging
import threading
import time

from .config import Config
from .db import WRITE_LOCK, connect
from .utils import iso, utcnow

log = logging.getLogger("samriddhi.chain")

CONTRACT_NAMES = ["IncidentRegistry", "VendorRegistry", "SLAPolicy", "EscalationLog",
                  "ComplianceTracker", "InsuranceClaims", "AuditVault"]

LOCAL_NETWORK = "local-hash-chain"


def load_artifact(name: str) -> dict:
    return json.loads((Config.CONTRACT_ARTIFACTS / f"{name}.json").read_text(encoding="utf-8"))


def to_bytes32(hex_str: str | None) -> bytes:
    if not hex_str:
        return b"\x00" * 32
    h = hex_str[2:] if hex_str.startswith("0x") else hex_str
    b = bytes.fromhex(h)
    return b[:32].rjust(32, b"\x00")


class ChainClient:
    """Wraps a web3 connection + signing account + deployed contracts."""

    def __init__(self, w3, account_address, private_key, addresses: dict, network_label: str, chain_id: int):
        self.w3 = w3
        self.address = account_address
        self.private_key = private_key  # None => node-managed (unlocked) account, used by tests
        self.addresses = addresses
        self.network = network_label
        self.chain_id = chain_id
        self.contracts = {n: w3.eth.contract(address=addresses[n], abi=load_artifact(n)["abi"])
                          for n in CONTRACT_NAMES if n in addresses}

    def send(self, contract_name: str, function_name: str, args: list) -> dict:
        c = self.contracts[contract_name]
        fn = getattr(c.functions, function_name)(*args)
        tx = {"from": self.address, "nonce": self.w3.eth.get_transaction_count(self.address, "pending"),
              "chainId": self.chain_id}
        try:
            tx["gas"] = int(fn.estimate_gas({"from": self.address}) * 1.25) + 10_000
        except Exception as e:  # revert reasons surface here
            raise RuntimeError(f"gas estimation failed / call would revert: {e}") from e
        try:
            block = self.w3.eth.get_block("latest")
            base = block.get("baseFeePerGas")
        except Exception:
            base = None
        if base is not None:
            prio = max(self.w3.to_wei(30, "gwei") if self.chain_id == 80002 else 1, _safe_prio(self.w3))
            tx["maxPriorityFeePerGas"] = prio
            tx["maxFeePerGas"] = int(base * 2 + prio)
        else:
            tx["gasPrice"] = self.w3.eth.gas_price
        built = fn.build_transaction(tx)
        if self.private_key:
            signed = self.w3.eth.account.sign_transaction(built, self.private_key)
            raw = getattr(signed, "raw_transaction", None) or getattr(signed, "rawTransaction")
            tx_hash = self.w3.eth.send_raw_transaction(raw)
        else:
            tx_hash = self.w3.eth.send_transaction(built)
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
        return {"tx_hash": "0x" + bytes(receipt["transactionHash"]).hex().removeprefix("0x"),
                "block_number": receipt["blockNumber"], "success": receipt["status"] == 1}

    def call(self, contract_name, function_name, args):
        return getattr(self.contracts[contract_name].functions, function_name)(*args).call()


def _safe_prio(w3):
    try:
        return w3.eth.max_priority_fee
    except Exception:
        return 1


class ChainService:
    def __init__(self):
        self.client: ChainClient | None = None
        self.reason = "not initialised"
        self._wake = threading.Event()
        self._worker = None
        self._stop = False

    # -- configuration -------------------------------------------------------
    def configure_from_env(self):
        if not Config.POLYGON_RPC_URL or not Config.POLYGON_PRIVATE_KEY:
            self.reason = "POLYGON_RPC_URL / POLYGON_PRIVATE_KEY not set – using local hash-chain audit only"
            return
        if not Config.DEPLOYMENT_FILE.exists():
            self.reason = (f"No deployment file at {Config.DEPLOYMENT_FILE.name}. Run "
                           "`python scripts/deploy_contracts.py` to deploy to Polygon Amoy.")
            return
        try:
            from web3 import Web3
        except ImportError:
            self.reason = "web3 package not installed (pip install -r requirements-blockchain.txt)"
            return
        try:
            w3 = Web3(Web3.HTTPProvider(Config.POLYGON_RPC_URL, request_kwargs={"timeout": 30}))
            if not w3.is_connected():
                self.reason = "RPC endpoint not reachable – using local hash-chain audit only"
                return
            acct = w3.eth.account.from_key(Config.POLYGON_PRIVATE_KEY)
            dep = json.loads(Config.DEPLOYMENT_FILE.read_text(encoding="utf-8"))
            addrs = {k: Web3.to_checksum_address(v) for k, v in dep["contracts"].items()}
            chain_id = int(dep.get("chainId", Config.POLYGON_CHAIN_ID))
            label = "polygon-amoy" if chain_id == 80002 else f"evm-chain-{chain_id}"
            self.client = ChainClient(w3, acct.address, Config.POLYGON_PRIVATE_KEY, addrs, label, chain_id)
            self.reason = f"Connected to {label} as {acct.address}"
        except Exception as e:  # never break the app because of the chain
            self.client = None
            self.reason = f"Blockchain init failed ({e.__class__.__name__}: {e}) – using local audit only"

    def use_client(self, client: ChainClient | None):
        """Inject a client (used by tests with a local EVM)."""
        self.client = client
        self.reason = f"Connected to {client.network}" if client else "disabled"

    @property
    def enabled(self):
        return self.client is not None

    def status(self, conn=None):
        st = {
            "mode": "blockchain" if self.enabled else "local",
            "network": self.client.network if self.enabled else LOCAL_NETWORK,
            "chain_id": self.client.chain_id if self.enabled else None,
            "account": self.client.address if self.enabled else None,
            "explorer": Config.POLYGON_EXPLORER if self.enabled and self.client.chain_id == 80002 else None,
            "contracts": dict(self.client.addresses) if self.enabled else {n: None for n in CONTRACT_NAMES},
            "reason": self.reason,
        }
        if conn is not None:
            st["counts"] = {r["status"]: r["n"] for r in conn.execute(
                "SELECT status, COUNT(*) n FROM chain_records GROUP BY status")}
        return st

    # -- recording -----------------------------------------------------------
    def record(self, conn, *, audit_entry: dict, event: str, contract: str, function: str, args: list,
               incident_id=None, now=None):
        """Insert a chain record in the caller's transaction. Never raises for chain problems."""
        now = now or iso(utcnow())
        if self.enabled:
            network, status, addr = self.client.network, "queued", self.client.addresses.get(contract)
        else:
            network, status, addr = LOCAL_NETWORK, "local-only", None
        conn.execute(
            """INSERT INTO chain_records (audit_id, incident_id, event, contract_name, function_name, args,
                   network, contract_address, status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (audit_entry["id"], incident_id, event, contract, function, json.dumps(args), network, addr,
             status, now, now))
        if self.enabled:
            self._wake.set()

    # -- worker --------------------------------------------------------------
    def start_worker(self):
        if self._worker or not self.enabled:
            return
        self._worker = threading.Thread(target=self._run, name="chain-worker", daemon=True)
        self._worker.start()

    def _run(self):
        while not self._stop:
            try:
                self.process_queue()
            except Exception:  # pragma: no cover
                log.exception("chain worker error")
            self._wake.wait(timeout=15)
            self._wake.clear()

    def process_queue(self, conn=None, limit=20) -> int:
        """Send queued records. Returns number processed. Safe to call synchronously (tests)."""
        if not self.enabled:
            return 0
        own = conn is None
        conn = conn or connect()
        done = 0
        try:
            pending = conn.execute("SELECT * FROM chain_records WHERE status='queued' ORDER BY id LIMIT ?",
                                   (limit,)).fetchall()
            for rec in pending:
                args = self._convert_args(rec["contract_name"], rec["function_name"], json.loads(rec["args"]))
                with WRITE_LOCK:
                    conn.execute("UPDATE chain_records SET status='submitted', updated_at=? WHERE id=?",
                                 (iso(utcnow()), rec["id"]))
                    conn.commit()
                try:
                    res = self.client.send(rec["contract_name"], rec["function_name"], args)
                    status = "confirmed" if res["success"] else "failed"
                    err = None if res["success"] else "transaction reverted"
                    vals = (status, res["tx_hash"], res["block_number"], err)
                except Exception as e:
                    vals = ("failed", None, None, str(e)[:500])
                with WRITE_LOCK:
                    conn.execute("""UPDATE chain_records SET status=?, tx_hash=?, block_number=?, error=?,
                                    updated_at=? WHERE id=?""", (*vals, iso(utcnow()), rec["id"]))
                    conn.commit()
                done += 1
        finally:
            if own:
                conn.close()
        return done

    def retry_failed(self, conn):
        conn.execute("UPDATE chain_records SET status='queued', error=NULL WHERE status='failed'")
        self._wake.set()

    def _convert_args(self, contract, function, args):
        """Convert JSON-stored args to ABI types using the contract ABI."""
        abi = load_artifact(contract)["abi"]
        fn = next(x for x in abi if x.get("type") == "function" and x["name"] == function
                  and len(x["inputs"]) == len(args))
        out = []
        for spec, v in zip(fn["inputs"], args):
            t = spec["type"]
            if t == "bytes32":
                out.append(to_bytes32(v))
            elif t.startswith("uint") or t.startswith("int"):
                out.append(int(v))
            elif t == "bool":
                out.append(bool(v))
            else:
                out.append(str(v))
        return out


chain = ChainService()


def deploy_all(w3, address, private_key=None, chain_id=None, log_fn=print) -> dict:
    """Deploy all seven contracts from the bundled artifacts. Returns {name: address}."""
    chain_id = chain_id or w3.eth.chain_id
    out = {}
    for name in CONTRACT_NAMES:
        art = load_artifact(name)
        c = w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"])
        tx = c.constructor().build_transaction({
            "from": address, "nonce": w3.eth.get_transaction_count(address, "pending"), "chainId": chain_id})
        if chain_id == 80002:
            prio = w3.to_wei(30, "gwei")
            base = w3.eth.get_block("latest").get("baseFeePerGas", w3.to_wei(30, "gwei"))
            tx["maxPriorityFeePerGas"], tx["maxFeePerGas"] = prio, int(base * 2 + prio)
        if private_key:
            signed = w3.eth.account.sign_transaction(tx, private_key)
            raw = getattr(signed, "raw_transaction", None) or getattr(signed, "rawTransaction")
            h = w3.eth.send_raw_transaction(raw)
        else:
            h = w3.eth.send_transaction(tx)
        rc = w3.eth.wait_for_transaction_receipt(h, timeout=300)
        if rc["status"] != 1:
            raise RuntimeError(f"deployment of {name} failed")
        out[name] = rc["contractAddress"]
        log_fn(f"  {name:<18} {rc['contractAddress']}  tx 0x{bytes(rc['transactionHash']).hex().removeprefix('0x')}")
    return out
