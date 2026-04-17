# Database Runbook

**Service**: `postgres-primary` / `postgres-replica-*`  
**Team**: Data Infrastructure  
**Escalation**: #data-oncall → @data-infra-lead

---

## Symptom: Connection pool pressure

**Threshold**: Active connections > 85% of pool limit triggers P2 alert.

### Investigation steps

1. **Check active connections**
   ```sql
   SELECT count(*), state, wait_event_type, wait_event
   FROM pg_stat_activity
   WHERE datname = 'meridian_prod'
   GROUP BY state, wait_event_type, wait_event
   ORDER BY count DESC;
   ```

2. **Identify long-running queries**
   ```sql
   SELECT pid, now() - query_start AS duration, state, query
   FROM pg_stat_activity
   WHERE state != 'idle'
     AND query_start < now() - interval '30 seconds'
   ORDER BY duration DESC
   LIMIT 20;
   ```

3. **Check for lock contention**
   ```sql
   SELECT blocked_locks.pid AS blocked_pid,
          blocking_locks.pid AS blocking_pid,
          blocked_activity.query AS blocked_query,
          blocking_activity.query AS blocking_query
   FROM pg_catalog.pg_locks blocked_locks
   JOIN pg_catalog.pg_stat_activity blocked_activity ON blocked_activity.pid = blocked_locks.pid
   JOIN pg_catalog.pg_locks blocking_locks ON blocking_locks.locktype = blocked_locks.locktype
   JOIN pg_catalog.pg_stat_activity blocking_activity ON blocking_activity.pid = blocking_locks.pid
   WHERE NOT blocked_locks.granted;
   ```

### Mitigations

| Situation | Action |
|-----------|--------|
| Many idle connections | Check PgBouncer config: `max_client_conn`, `pool_size`. Restart PgBouncer if config is correct. |
| Long-running queries blocking pool | Identify and kill if safe: `SELECT pg_terminate_backend(pid)` |
| Application connection leak | Check service logs for connection close errors; rolling restart of affected service |
| Sustained high load | Scale read replicas, route read traffic away from primary |

---

## Symptom: Replication lag

**Threshold**: Replica lag > 10s triggers P2; > 60s triggers P1.

1. **Check lag on all replicas**
   ```sql
   -- Run on primary
   SELECT client_addr, state, sent_lsn, write_lsn, flush_lsn, replay_lsn,
          (sent_lsn - replay_lsn) AS lag_bytes
   FROM pg_stat_replication;
   ```

2. **Check for replica blocker** (long transactions on primary blocking WAL cleanup):
   ```sql
   SELECT pid, xact_start, state, query
   FROM pg_stat_activity
   WHERE xact_start < now() - interval '5 minutes'
   ORDER BY xact_start;
   ```

3. If replica is severely lagging and catching up: monitor and wait.  
   If replica is not catching up: check disk I/O on replica instance, check network between AZs.

---

## Symptom: Disk usage approaching limit

**Threshold**: > 80% triggers P2; > 90% triggers P1.

1. **Find largest tables and indexes**
   ```sql
   SELECT schemaname, tablename,
          pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS total_size
   FROM pg_tables
   ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC
   LIMIT 20;
   ```

2. **Check for bloat** (dead tuples not vacuumed):
   ```sql
   SELECT schemaname, tablename, n_dead_tup, n_live_tup,
          round(n_dead_tup * 100.0 / nullif(n_live_tup + n_dead_tup, 0), 1) AS dead_pct
   FROM pg_stat_user_tables
   WHERE n_dead_tup > 10000
   ORDER BY n_dead_tup DESC;
   ```

3. **Force vacuum if needed**:
   ```sql
   VACUUM ANALYZE <bloated_table>;
   ```

4. If vacuum is not enough: expand disk via cloud console (EBS volume resize). No downtime required.

---

## Escalation

- **Connection pool > 95%**: Immediate. Page @data-infra-lead.
- **Primary unreachable**: Promote replica — follow [failover runbook](./database_failover.md).
- **Data loss suspected**: Engage @data-infra-lead + @cto immediately.
