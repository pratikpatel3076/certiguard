"""Is everything ready to run the demo? Used by start.ps1.

    python -m scripts.doctor

Exit codes: 0 ready, 2 Ganache not reachable, 3 contract or demo data missing
(run deploy_contract + seed_demo).
"""
import sys

from app import config
from app.services import blockchain


def main():
    try:
        w3 = blockchain._connected_web3()
    except blockchain.BlockchainError as e:
        print(f"Ganache: not reachable at {config.GANACHE_URL} ({e})")
        return 2
    print(f"Ganache: reachable, chain {w3.eth.chain_id}, block {w3.eth.block_number}")

    try:
        address = blockchain._contract_address()
    except blockchain.BlockchainError:
        print("Contract: not deployed yet")
        return 3
    if len(w3.eth.get_code(address)) == 0:
        print(f"Contract: {address} is not on this chain (Ganache was reset)")
        return 3
    print(f"Contract: {address}")

    db = config.DATA_DIR / "certiguard.db"
    if "CERTIGUARD_DATABASE_URL" not in __import__("os").environ and not db.exists():
        print("Demo data: missing")
        return 3
    print("Demo data: present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
