"""Compile and deploy the CertificateRegistry contract to Ganache.

Run from the backend folder (with Ganache running):

    python -m scripts.deploy_contract              # compile if needed, then deploy
    python -m scripts.deploy_contract --compile-only

Re-run it whenever Ganache starts with a fresh chain (e.g. Quickstart).
Each deploy creates a new, empty registry.
"""
import argparse
import json
from datetime import datetime, timezone

from app import config
from app.services import blockchain


def compile_contract():
    """Compile contracts/CertificateRegistry.sol into the committed artifact."""
    import solcx  # only needed when the contract changes

    if config.SOLC_VERSION not in [str(v) for v in solcx.get_installed_solc_versions()]:
        print(f"Installing solc {config.SOLC_VERSION} ...")
        solcx.install_solc(config.SOLC_VERSION)

    out = solcx.compile_files(
        [str(config.CONTRACT_SOURCE_PATH)],
        output_values=["abi", "bin"],
        solc_version=config.SOLC_VERSION,
        evm_version=config.EVM_VERSION,
        optimize=True,
    )
    key = next(k for k in out if k.endswith(":CertificateRegistry"))
    artifact = {
        "contractName": "CertificateRegistry",
        "solcVersion": config.SOLC_VERSION,
        "evmVersion": config.EVM_VERSION,
        "abi": out[key]["abi"],
        "bytecode": "0x" + out[key]["bin"],
    }
    config.CONTRACT_ARTIFACT_PATH.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    print(f"Compiled -> {config.CONTRACT_ARTIFACT_PATH}")


def needs_compile():
    art, src = config.CONTRACT_ARTIFACT_PATH, config.CONTRACT_SOURCE_PATH
    return not art.exists() or src.stat().st_mtime > art.stat().st_mtime


def deploy():
    address, receipt = blockchain.deploy_contract()
    w3 = blockchain.get_web3()
    info = {
        "address": address,
        "chain_id": w3.eth.chain_id,
        "ganache_url": config.GANACHE_URL,
        "block_number": receipt.blockNumber,
        "tx_hash": w3.to_hex(receipt.transactionHash),
        "deployer": receipt["from"],
        "deployed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.CONTRACT_DEPLOYMENT_PATH.write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(f"Deployed CertificateRegistry at {address} (block {info['block_number']})")
    print(f"Saved -> {config.CONTRACT_DEPLOYMENT_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--compile-only", action="store_true")
    parser.add_argument("--force-compile", action="store_true")
    args = parser.parse_args()
    if args.compile_only or args.force_compile or needs_compile():
        compile_contract()
    if not args.compile_only:
        deploy()
