import { createDesk, serve } from '../../app.mjs'

// Wrap the existing service with a randomly allocated loopback port.
const desk=createDesk(process.argv[2])
const server=serve(desk)
server.listen(0,'127.0.0.1',()=>{
  console.log('desk '+server.address().port)
})
process.stdin.resume()
process.stdin.on('end',()=>server.close(()=>desk.close()))
