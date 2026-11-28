# Limitations and partially implemented items

Stated plainly so that the demonstration and report do not overclaim.

## AI
* **Real CLIP inference was not run in the build environment** (model download blocked there). The integration follows the standard `transformers` CLIP API (pinned `transformers<5`) and is tested with a stand-in backend. Run `install_ai.bat` to use it. The first analysis loads the model (tens of seconds on CPU).
* **No accuracy figures are reported.** No labelled evaluation dataset was built. Zero-shot CLIP is known to be imperfect on domain-specific civic photos, which is why the admin always decides.
* The **heuristic fallback is not computer vision.** Its category suggestion relies mainly on the description text; the colour cues are deliberately given low weight. It is labelled as such everywhere.
* The bundled **sample images are synthetic drawings**, not photographs, so they are poor inputs for CLIP. Use real photos.

## Blockchain & IPFS
* **Polygon Amoy and Pinata were not exercised live.** The transaction path was verified on a local in-memory EVM. Amoy may require tuning of gas settings (the code uses EIP-1559 with a 30 gwei priority fee on chain 80002).
* Transactions are signed by a **single backend service wallet**. There is no per-user MetaMask signing; smart-contract writer roles exist for adding more signers.
* Events recorded while in local mode are not back-filled on-chain when Polygon is enabled later; lifecycle events for incidents stamped offline will revert on-chain ("not stamped") and are shown as *failed*.
* The locally computed CID equals the real IPFS CID only for files ≤ 256 KiB added with raw leaves. Larger files get a CID-formatted content hash that is not retrievable from IPFS unless pinned.

## Application
* Single-process Flask development server (threaded). Fine for a laptop demo; production would need a WSGI server (e.g. waitress), HTTPS and a managed database.
* Session tokens are stored in the browser's localStorage (or sessionStorage if "keep me signed in" is unticked).
* No email/SMS/push notifications: notifications are in-app only.
* PDF export uses the browser's *Print → Save as PDF*; there is no server-side PDF generator.
* Admin user management (creating RWA admins, PMC users, auditors) is done through the seed/database; the UI supports resident self-registration and vendor login creation only.
* SLA deadlines use calendar hours (no business-hours/holiday calendar).
* The ArchiMate model is rendered by a custom SVG viewer; it is not exported as an Open Group exchange-format file.
* The Windows batch files were written and reviewed but could not be executed in the Linux build environment. The Python code is platform-independent (pathlib, UTF-8 file I/O).

## Compliance
* The compliance module **organises and tracks evidence only**. It does not determine or certify legal or regulatory compliance (fire NOC, lift licences, electrical inspections, etc.).
