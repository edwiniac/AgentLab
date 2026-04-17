# API Gateway Runbook

**Service**: `api-gateway`  
**Team**: Platform SRE  
**Escalation**: #platform-oncall → @platform-sre-lead

---

## Symptom: High 5xx error rate

**Threshold**: > 5% over 5 minutes triggers P2; > 15% triggers P1.

### Investigation steps

1. **Check pod health**
   ```bash
   kubectl get pods -n production -l app=api-gateway
   kubectl describe pod <pod-name> -n production | grep -A 10 "Events:"
   ```

2. **Check recent OOM kills**
   ```bash
   kubectl get events -n production --field-selector reason=OOMKilled
   ```

3. **Identify error source** — check which upstream is generating 5xx:
   ```bash
   kubectl logs -n production -l app=api-gateway --since=10m | grep "5[0-9][0-9]" | \
       awk '{print $NF}' | sort | uniq -c | sort -rn | head -20
   ```

4. **Check rate-limiter sidecar metrics**
   ```
   Grafana: API Gateway / Sidecar Memory → look for sawtooth pattern (OOM cycle)
   ```

### Common causes and fixes

| Cause | Indicators | Fix |
|-------|-----------|-----|
| Rate-limiter sidecar memory leak | OOM kills, sawtooth memory graph | Roll back sidecar version: `helm rollback api-gateway -n production` |
| Upstream service failure | 5xx concentrated on specific paths | Check upstream health, engage upstream team |
| Certificate expiry | TLS handshake errors | `openssl s_client -connect api.meridian.io:443 \| grep "Not After"` |
| Config map update causing restart storm | Many pods in `CrashLoopBackOff` | Check recent ConfigMap changes: `kubectl rollout history deploy/api-gateway` |

### Rollback procedure

```bash
# Identify last known good revision
helm history api-gateway -n production

# Roll back (replace N with the last good revision)
helm rollback api-gateway N -n production

# Verify
kubectl rollout status deploy/api-gateway -n production
```

---

## Symptom: Memory pressure / OOM

**Threshold**: Container memory > 80% for 2 minutes.

1. Check which containers are near limit:
   ```bash
   kubectl top pods -n production -l app=api-gateway --containers
   ```

2. Check for memory leak pattern (gradual increase over hours):
   ```
   Grafana: API Gateway / Memory Usage → select "rate-limiter" container
   ```

3. If sawtooth pattern: OOM cycling. Immediate mitigation: scale up replicas, then roll back.
   ```bash
   kubectl scale deploy api-gateway -n production --replicas=8
   helm rollback api-gateway -n production
   ```

---

## Escalation

- **< 5 min no progress on P1**: Page @platform-sre-lead
- **Root cause unknown after 15 min**: Engage #incident-response war room
- **Suspected security incident** (unexpected traffic pattern, auth errors): Page @security-oncall
