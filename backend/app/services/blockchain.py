"""Ganache / CertificateRegistry smart-contract access.

The connection is opened lazily, so importing this module never needs Ganache.
Every failure is raised as BlockchainError with a message a user can act on.
"""
import json
from datetime import datetime, timezone
from functools import lru_cache

from web3 import Web3
from web3.exceptions import ContractLogicError

from app import config


class BlockchainError(Exception):
    """Ganache unreachable, contract missing, or a transaction failed."""


@lru_cache(maxsize=1)
def get_web3():
    return Web3(Web3.HTTPProvider(config.GANACHE_URL, request_kwargs={"timeout": 10}))


def load_artifact():
    """Compiled contract: {"abi": [...], "bytecode": "0x..."}."""
    if not config.CONTRACT_ARTIFACT_PATH.exists():
        raise BlockchainError(
            "Compiled contract not found. Run: python -m scripts.deploy_contract")
    return json.loads(config.CONTRACT_ARTIFACT_PATH.read_text(encoding="utf-8"))


def _connected_web3():
    w3 = get_web3()
    try:
        connected = w3.is_connected()
    except Exception:
        connected = False
    if not connected:
        raise BlockchainError(
            f"Cannot reach Ganache at {config.GANACHE_URL}. Is Ganache running?")
    return w3


def _contract_address():
    if config.CONTRACT_ADDRESS:
        return Web3.to_checksum_address(config.CONTRACT_ADDRESS)
    if not config.CONTRACT_DEPLOYMENT_PATH.exists():
        raise BlockchainError(
            "No contract deployed yet. Run: python -m scripts.deploy_contract")
    data = json.loads(config.CONTRACT_DEPLOYMENT_PATH.read_text(encoding="utf-8"))
    return Web3.to_checksum_address(data["address"])


def get_contract():
    w3 = _connected_web3()
    address = _contract_address()
    if len(w3.eth.get_code(address)) == 0:
        raise BlockchainError(
            f"No contract found at {address} on this chain (Ganache was probably "
            "restarted with a fresh workspace). Run: python -m scripts.deploy_contract")
    return w3.eth.contract(address=address, abi=load_artifact()["abi"])


def get_default_account():
    """First Ganache account: the contract owner and default issuer."""
    return _connected_web3().eth.accounts[0]


def deploy_contract(w3=None, account=None):
    """Deploy a fresh CertificateRegistry. Returns (address, receipt)."""
    w3 = w3 or _connected_web3()
    account = account or w3.eth.accounts[0]
    artifact = load_artifact()
    factory = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"])
    tx_hash = factory.constructor().transact({"from": account})
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
    if receipt.status != 1:
        raise BlockchainError("Contract deployment transaction failed.")
    return receipt.contractAddress, receipt


def _reason(e):
    """Short, readable reason from a web3 revert ("Certificate already registered")."""
    text = getattr(e, "message", None) or (e.args[0] if e.args else str(e))
    text = str(text)
    if "revert" in text:
        text = text.split("revert", 1)[1]
    return text.strip(" :'\"") or "transaction reverted"


def _send(fn):
    """Send a contract transaction from the issuer account; return tx details."""
    w3 = get_web3()
    try:
        tx_hash = fn.transact({"from": get_default_account()})
    except ContractLogicError as e:
        raise BlockchainError(f"The contract refused: {_reason(e)}") from e
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
    if receipt.status != 1:
        raise BlockchainError("The transaction failed on chain.")
    return {"tx_hash": Web3.to_hex(receipt.transactionHash),
            "block_number": receipt.blockNumber}


def store_hash(cert_hash):
    """Register one 32-byte certificate hash. Returns {"tx_hash", "block_number"}."""
    return _send(get_contract().functions.storeCertificateHash(cert_hash))


def store_hashes(cert_hashes):
    """Register many hashes in ONE transaction (batch issuance)."""
    return _send(get_contract().functions.storeCertificateHashes(list(cert_hashes)))


def revoke_hash(cert_hash):
    """Mark a registered hash as revoked on chain."""
    return _send(get_contract().functions.revokeCertificate(cert_hash))


def verify_hash(cert_hash):
    """True if the hash is registered and not revoked."""
    return bool(get_contract().functions.verifyCertificateHash(cert_hash).call())


def get_record(cert_hash):
    """Return {"issuer", "issued_at", "revoked"}, or None if not registered."""
    issuer, issued_at, revoked = get_contract().functions.getCertificate(cert_hash).call()
    if issued_at == 0:
        return None
    return {"issuer": issuer,
            "issued_at": datetime.fromtimestamp(issued_at, tz=timezone.utc),
            "revoked": revoked}
