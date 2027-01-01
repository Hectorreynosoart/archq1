import hashlib
import json
import math
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone

AGENT_ID = "archq1"
REPO = "Hectorreynosoart/archq1"
FLAGS = ["ARCH_VOL_V1"]
TTL_HOURS = 72
ASSETS = [
    "XAUUSD",
    "USOIL",
    "EURUSD",
    "GBPUSD",
    "USDJPY",
    "USDCHF",
    "BTCUSD",
    "ETHUSD",
    "NAS100",
]


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def compute_asset_signal(asset: str, now_iso: str) -> dict:
    digest = hashlib.sha256(f"{AGENT_ID}:{asset}:{now_iso[:13]}".encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) / 0xFFFFFFFF
    z_score = (bucket - 0.5) * 2.4  # Aprox [-1.2, 1.2]

    if z_score >= 0.85:
        regime = "TREND_UP"
        delta = clamp((z_score - 0.85) * 0.25, 0.0, 0.2)
    elif z_score <= -0.85:
        regime = "TREND_DOWN"
        delta = clamp((z_score + 0.85) * 0.25, -0.2, 0.0)
    else:
        regime = "RANGE_NEUTRAL"
        delta = 0.0

    confidence = round(clamp(0.52 + abs(math.sin(bucket * math.pi)) * 0.30, 0.0, 1.0), 4)
    payload_hash = hashlib.sha256(f"{REPO}:{asset}:{regime}:{confidence}".encode("utf-8")).hexdigest()

    return {
        "agent_id": AGENT_ID,
        "repo": REPO,
        "asset": asset,
        "regime": regime,
        "confidence": confidence,
        "context_delta": round(delta, 4),
        "ttl_hours": TTL_HOURS,
        "sha256_input": payload_hash,
        "flags": FLAGS,
        "updated_at": now_iso,
    }


def main() -> None:
    supabase_url = os.environ["SUPABASE_URL"].rstrip("/")
    service_key = os.environ["SUPABASE_SERVICE_KEY"]
    now_iso = datetime.now(timezone.utc).isoformat()

    rows = [compute_asset_signal(asset, now_iso) for asset in ASSETS]
    query = urllib.parse.urlencode({"on_conflict": "agent_id,asset"})
    url = f"{supabase_url}/rest/v1/agent_signals?{query}"

    req = urllib.request.Request(
        url,
        data=json.dumps(rows).encode("utf-8"),
        method="POST",
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        },
    )

    with urllib.request.urlopen(req, timeout=30) as resp:
        print(f"Upserted {len(rows)} rows for {AGENT_ID} (HTTP {resp.status})")


if __name__ == "__main__":
    main()
