import test from 'node:test'
import assert from 'node:assert/strict'
import {selectFeedback} from './feedback.mjs'

test('filters by enum, bounds results and selects requested fields', async () => {
 const result = await selectFeedback('query($topic:Topic,$n:Int){feedback(topic:$topic,limit:$n){id}}',{topic:'ACCESS',n:1})
 assert.equal(result.errors, undefined)
 assert.deepEqual(result.data.feedback.map(row=>row.id),['1'])
 assert.deepEqual(Object.keys(result.data.feedback[0]),['id'])
})
test('aggregates topic counts and respects a zero limit', async () => {
 const {data,errors} = await selectFeedback('{topicCounts{topic count} feedback(limit:0){id}}')
 assert.equal(errors,undefined)
 assert.deepEqual(data.feedback,[])
 assert.equal(data.topicCounts.find(row=>row.topic==='ACCESS').count,2)
})
test('rejects an unknown topic or field', async () => {
 const invalidTopic = await selectFeedback('query($t:Topic){feedback(topic:$t){id}}',{t:'OTHER'})
 assert.equal(invalidTopic.errors.length,1)
 const absentField = await selectFeedback('{feedback{customerEmail}}')
 assert.equal(absentField.errors.length,1)
})
