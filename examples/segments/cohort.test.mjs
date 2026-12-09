import {test} from 'node:test'
import assert from 'node:assert/strict'
import {createSegments} from './cohort.mjs'

test('inclusive start, exclusive end and tenant-scoped filtering', t => {
 const db = createSegments()
 t.after(() => db.close())
 for (const [tenant,member,event,seenAt] of [
  ['a','member-1','1',10], ['a','member-1','2',20], ['a','member-1','3',30],
  ['a','member-2','4',9], ['b','member-1','1',20], ['b','member-1','2',21]
 ]) db.record({tenant,member,event,seenAt})
 assert.deepEqual(db.audience('a',{from:10,until:30,minimum:2}).map(r=>[r.member,r.visits]),[['member-1',2]])
 assert.equal(db.audience('b',{from:10,until:30,minimum:2})[0].visits,2)
})
test('event replay does not change a cohort',t=>{
 const db=createSegments()
 t.after(()=>db.close())
 const row={tenant:'a',member:'member-1',event:'same',seenAt:15}
 assert.equal(db.record(row),true)
 assert.equal(db.record(row),false)
 assert.deepEqual(db.audience('a',{from:0,until:20,minimum:2}),[])
 assert.throws(()=>db.audience('a',{from:30,until:20}),RangeError)
})
