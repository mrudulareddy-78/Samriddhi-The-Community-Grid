@echo off
rem Start Samriddhi with a LOCAL blockchain (Ganache) instead of the local hash-chain-only mode.
rem No wallet or faucet needed. The key below is Ganache's public, built-in TEST account - never use it for real funds.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" ( echo Please run setup.bat first. & pause & exit /b 1 )

set POLYGON_RPC_URL=http://127.0.0.1:8545
set POLYGON_PRIVATE_KEY=0x4f3edf983ac636a65a842ce7c78d9aa706d3b113bce9c46f30d7d21715b23b1d
set POLYGON_CHAIN_ID=1337
set CONTRACTS_DEPLOYMENT_FILE=blockchain\deployments\local.json

rem Start Ganache in its own window unless it is already running. Chain data is kept in data\ganache.
".venv\Scripts\python.exe" -c "from web3 import Web3;import sys;sys.exit(0 if Web3(Web3.HTTPProvider('http://127.0.0.1:8545')).is_connected() else 1)" 2>nul
if errorlevel 1 (
  if not exist "data\ganache" mkdir "data\ganache"
  start "Local blockchain (Ganache) - keep this window open" cmd /k npx --yes ganache@7.9.2 --deterministic --chain.chainId 1337 --database.dbPath data\ganache --server.host 127.0.0.1 --server.port 8545
)

".venv\Scripts\python.exe" scripts\ensure_local_chain.py || ( pause & exit /b 1 )
".venv\Scripts\python.exe" run.py %*
pause
