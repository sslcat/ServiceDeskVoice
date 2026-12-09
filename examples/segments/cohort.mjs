import {DatabaseSync} from 'node:sqlite'

export function createSegments() {
 const db = new DatabaseSync(':memory:')
 db.exec(`
  CREATE TABLE engagement (
   tenant TEXT NOT NULL, member TEXT NOT NULL, event TEXT NOT NULL,
   seen_at INTEGER NOT NULL, PRIMARY KEY (tenant, event)
  );
  CREATE INDEX engagement_by_tenant_time ON engagement(tenant, seen_at, member);
 `)
 const record = db.prepare('INSERT OR IGNORE INTO engagement VALUES (?, ?, ?, ?)')
 const match = db.prepare(`
  SELECT member, COUNT(*) as visits
  FROM engagement
  WHERE tenant = ? AND seen_at >= ? AND seen_at < ?
  GROUP BY member
  HAVING COUNT(*) >= ?
  ORDER BY visits DESC, member
 `)
 return {
  record({ tenant, member, event, seenAt }) {
   if (![tenant, member, event].every(value => typeof value === 'string' && value.length > 0) ||
       !Number.isSafeInteger(seenAt)) throw new TypeError('Invalid event')
   return record.run(tenant, member, event, seenAt).changes === 1
  },
  audience(tenant, { from, until, minimum = 1 }) {
   if (!Number.isSafeInteger(from) || !Number.isSafeInteger(until) ||
       from >= until || !Number.isSafeInteger(minimum) || minimum < 1) {
    throw new RangeError('Invalid audience window or threshold')
   }
   return match.all(tenant, from, until, minimum)
  },
  close: () => db.close()
 }
}
