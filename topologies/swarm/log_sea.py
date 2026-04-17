"""Synthetic log-sea generator for Swarm topology demo and tests."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LogSegment:
    region: str           # e.g. "api-gateway:2024-11-15T02:45-02:50"
    service: str
    entries: list[str]    # raw log lines
    contains_anomaly: bool = False
    anomaly_hint: str = ""


def generate_incident_log_sea(
    incident_id: str = "inc-2024-001",
    n_segments: int = 20,
    seed: int = 42,
) -> list[LogSegment]:
    """
    Generate a synthetic log sea based on the API gateway outage incident.

    ~30% of segments contain genuine anomalous signals (OOM, high error rate).
    ~70% are normal background traffic logs.
    """
    rng = random.Random(seed)
    segments = []

    services = ["api-gateway", "auth-service", "postgres-primary", "metrics-ingestion"]
    time_windows = [
        ("02:42", "02:45"), ("02:45", "02:47"), ("02:47", "02:49"),
        ("02:49", "02:51"), ("02:51", "02:53"), ("02:53", "02:55"),
        ("02:55", "02:57"), ("02:57", "02:59"), ("02:59", "03:01"),
        ("03:01", "03:05"), ("03:05", "03:10"), ("03:10", "03:15"),
        ("03:15", "03:20"), ("03:20", "03:25"),
    ]

    # Anomalous windows (API gateway + auth-service during incident)
    anomalous = {
        ("api-gateway", "02:47", "02:49"): ("oom_memory_leak", "OOM kills and memory spike"),
        ("api-gateway", "02:49", "02:51"): ("high_error_rate", "5xx error rate 23%"),
        ("api-gateway", "02:51", "02:53"): ("oom_memory_leak", "Container memory at 92%, GC not reclaiming"),
        ("api-gateway", "02:53", "02:55"): ("oom_memory_leak", "3 OOM kills in 15 minutes"),
        ("auth-service", "02:51", "02:53"): ("cascade_failure", "JWT timeout due to upstream OOM"),
        ("auth-service", "02:53", "02:55"): ("cascade_failure", "800% increase in validation errors"),
    }

    count = 0
    for service in services:
        for t_start, t_end in rng.sample(time_windows, min(n_segments // len(services) + 1, len(time_windows))):
            if count >= n_segments:
                break
            region = f"{service}:2024-11-15T{t_start}-{t_end}"
            is_anomalous = (service, t_start, t_end) in anomalous
            anomaly_type, hint = anomalous.get((service, t_start, t_end), ("", ""))

            entries = _generate_log_entries(service, t_start, t_end, is_anomalous, anomaly_type, rng)
            segments.append(LogSegment(
                region=region,
                service=service,
                entries=entries,
                contains_anomaly=is_anomalous,
                anomaly_hint=hint,
            ))
            count += 1

    rng.shuffle(segments)
    return segments[:n_segments]


def _generate_log_entries(
    service: str,
    t_start: str,
    t_end: str,
    is_anomalous: bool,
    anomaly_type: str,
    rng: random.Random,
) -> list[str]:
    entries = []
    n_normal = rng.randint(12, 20)
    n_anomalous = rng.randint(3, 7) if is_anomalous else 0

    # Normal background entries
    normal_templates = {
        "api-gateway": [
            "INFO  request_processed path=/api/v2/metrics latency=34ms status=200",
            "INFO  request_processed path=/api/v1/auth/verify latency=12ms status=200",
            "DEBUG pool_stats active=42/50 idle=8 wait_queue=0",
            "INFO  health_check status=ok uptime=72h",
            "DEBUG rate_limiter bucket_remaining=950/1000 window=60s",
        ],
        "auth-service": [
            "INFO  jwt_validated sub=user-48291 iat=1731634000 exp=1731720400",
            "INFO  token_refreshed sub=user-12443 latency=8ms",
            "DEBUG session_store get key=sess-abc123 hit=true",
            "INFO  health_check status=ok",
        ],
        "postgres-primary": [
            "INFO  query_ok duration=2ms rows=1 table=users",
            "INFO  connection_acquired pool=38/100",
            "DEBUG vacuum_running table=metrics_raw progress=12%",
            "INFO  replication_lag replica=0.2s",
        ],
        "metrics-ingestion": [
            "INFO  batch_ingested count=500 latency=180ms queue_depth=1200",
            "DEBUG pipeline_stage name=transform input=500 output=498",
            "INFO  flush_complete bytes=24MB",
        ],
    }

    templates = normal_templates.get(service, ["INFO  noop"])
    for _ in range(n_normal):
        ts = f"2024-11-15T{t_start}:{rng.randint(10, 59):02d}.{rng.randint(0, 999):03d}Z"
        entries.append(f"{ts} [{service}] {rng.choice(templates)}")

    # Anomalous entries
    anomaly_templates = {
        "oom_memory_leak": [
            "ERROR rate-limiter: memory usage 91% (4.55GB/5.0GB), GC overhead 22%",
            "WARN  rate-limiter: connection object GC root reference detected, possible leak",
            "ERROR OOMKiller: container rate-limiter killed (oom_score=987)",
            "ERROR rate-limiter: heap dump triggered at 94% memory",
            "CRIT  pod rate-limiter-5d8f9b restarted (reason=OOMKilled, count=2)",
        ],
        "high_error_rate": [
            "ERROR upstream_response status=503 path=/api/v2/query/batch latency=5001ms",
            "ERROR 5xx_rate=23.4% threshold=10% ALERT_TRIGGERED",
            "WARN  circuit_breaker HALF_OPEN upstream=metrics-query failure_count=8/10",
            "ERROR request_failed status=502 reason=upstream_timeout downstream=api-gateway",
        ],
        "cascade_failure": [
            "ERROR jwt_validation_timeout upstream=token-introspection latency=5012ms",
            "ERROR jwt_error_rate=801% baseline=100% ANOMALY_DETECTED",
            "WARN  fallback_auth activated type=cached-token age=300s",
            "ERROR auth_service: upstream api-gateway returning 503 for introspect endpoint",
        ],
    }

    a_templates = anomaly_templates.get(anomaly_type, [])
    if a_templates:
        for _ in range(n_anomalous):
            ts = f"2024-11-15T{t_start}:{rng.randint(10, 59):02d}.{rng.randint(0, 999):03d}Z"
            entries.append(f"{ts} [{service}] {rng.choice(a_templates)}")

    # Sort by timestamp
    entries.sort()
    return entries


def segments_to_problem_payload(segments: list[LogSegment]) -> dict:
    """Convert log segments to Problem.payload format for SwarmTopology."""
    return {
        "log_segments": [
            {
                "region": s.region,
                "service": s.service,
                "entries": s.entries,
            }
            for s in segments
        ],
        "total_regions": len(segments),
        "expected_anomaly_types": list({
            s.anomaly_hint for s in segments if s.contains_anomaly
        }),
    }
