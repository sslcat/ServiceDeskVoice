import {selectFeedback} from './feedback.mjs'

const result = await selectFeedback(
 'query($topic:Topic){topicCounts{topic count} feedback(topic:$topic){id text topic}}',
 {topic:process.argv[2] ?? 'ACCESS'}
)
console.log(JSON.stringify(result,null,2))
if(result.errors)process.exitCode=1
