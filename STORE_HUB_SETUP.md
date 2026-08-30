# DPN Aqua Labs — Built-in Store Hub Setup

## First computer / Hub

Use an always-on Windows PC or dedicated store computer.

1. Install the same DPN Aqua Labs version that will be used by every register.
2. Start DPN Aqua Labs and sign in with an administrative account.
3. Open **System Setup** or the Store Hub setup workflow.
4. Choose **Built-in Store Hub (Recommended)**.
5. Use port `47822` unless another local service already uses it.
6. Create/activate the Hub and restart DPN Aqua Labs when prompted.
7. Open **Terminal Command Center** and verify the Hub appears ONLINE.

The built-in Hub does **not** require PostgreSQL, WinGet database installation, Docker, or an external database server. The store database remains local to the Hub computer and clients access it only through the encrypted DPN Store Hub service.

## Add another register/workstation

1. Install the same DPN Aqua Labs version on the new computer.
2. On the Hub, open **Terminal Command Center → Store Mesh Pairing**.
3. Click **Open Pairing 10 Minutes**.
4. On the new computer, open **Terminal Command Center** and choose **Find My Store**.
5. Select the Hub and enter the temporary six-digit pairing code.
6. Restart the newly paired workstation if prompted.
7. Verify both computers appear in Terminal Command Center.

Each physical workstation automatically owns a unique terminal ID. Pairing transfers the Store ID, Hub endpoint, and encrypted Hub credential; it does not copy the Hub's terminal identity.

## Security / availability

- Keep port `47822` limited to the private store LAN/VPN.
- Keep the Hub computer powered on while registers are operating.
- Do not place the SQLite database on SMB/network shares.
- Keep operating-system backups of the Hub computer and the DPN Aqua Labs data directory.
- If the Hub is unavailable, client workstations should reconnect rather than silently switching to a separate local database.
