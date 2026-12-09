import { buildSchema, graphql } from 'graphql'

const schema = buildSchema(`
 enum Topic { ACCESS PRICING DELIVERY }
 type Feedback { id: ID!, text: String!, topic: Topic! }
 type TopicCount { topic: Topic!, count: Int! }
 type Query { feedback(topic: Topic, limit: Int = 10): [Feedback!]!, topicCounts: [TopicCount!]! }
`)

const fixtures = [
 { id: '1', text: 'Login link expired', topic: 'ACCESS' },
 { id: '2', text: 'Please show the full price', topic: 'PRICING' },
 { id: '3', text: 'The pickup arrived late', topic: 'DELIVERY' },
 { id: '4', text: 'Password reset did not arrive', topic: 'ACCESS' }
]
const resolvers = {
 feedback({topic, limit}) {
  const cap = Math.min(Math.max(limit ?? 10, 0), 50)
  return fixtures.filter(row => !topic || row.topic === topic).slice(0, cap)
 },
 topicCounts() {
  const counts = new Map()
  for (const {topic} of fixtures) counts.set(topic, (counts.get(topic) ?? 0) + 1)
  return Array.from(counts, ([topic, count]) => ({topic, count}))
 }
}
export function selectFeedback(query, variables) {
 return graphql({schema, source:query, rootValue:resolvers, variableValues:variables})
}
