# MTB / Chishte OLT Monitor

Multi-vendor OLT monitoring starter inventory:
- C-Data: 2
- Solitine: 1
- Hoso: 1
- BDPON: 1

## Run
Python 3.11+:
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

First login: admin / ChangeMe@123 (change this immediately).
Set OLT_ADMIN_PASSWORD before first run to override the initial password.
Set SECRET_KEY and OLT_FERNET_KEY in production. Generate Fernet key:
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

## Safety and scope
The first release is a read-only monitoring foundation. Connection test only attempts CLI login and reads the prompt; no configuration commands are sent. Vendor-specific ONU/PON, optical RX power and LOS polling must be implemented and validated against each exact model and firmware. Do not expose management ports publicly; prefer VPN, SSH, read-only device accounts and firewall allowlists.

Credentials are encrypted at rest with Fernet. Configure a persistent data volume and back up the SQLite database and encryption key separately.

## Monitoring workspace (foundation release)

The Monitoring menu now includes:
- PON port inventory
- ONU inventory with status and optional RX power entry
- ONU signal-history records
- Alarm center for manually recorded Offline / LOS states
- Monitoring overview linked to the configured OLT inventory

**Important:** These are inventory and manual-record workflows. They do not claim to discover ONUs or read live optical power yet. Automatic polling is intentionally gated until the exact model and firmware for each C-Data, Solitine, Hoso and BDPON OLT are confirmed and read-only commands are validated. Do not use manual records as live telemetry.

The Docker image uses Gunicorn for serving Flask in production. Keep the OLT database volume and `OLT_FERNET_KEY` backed up together; never change the encryption key after storing OLT credentials unless a migration is performed.
