import {DatabaseSync} from 'node:sqlite'
import {createServer} from 'node:http'
import {readFileSync} from 'node:fs'
import {pathToFileURL} from 'node:url'

export function createDesk(filename=':memory:'){
 const db=new DatabaseSync(filename)
 db.exec('CREATE TABLE IF NOT EXISTS turns (event TEXT PRIMARY KEY, intent TEXT NOT NULL, reply TEXT NOT NULL)')
 const read=db.prepare('SELECT event,intent,reply FROM turns WHERE event=?')
 const save=db.prepare('INSERT INTO turns VALUES(?,?,?)')
 return {
  turn(event,text){
   if(typeof event!=='string'||!/^[a-zA-Z0-9-]{1,64}$/.test(event)||typeof text!=='string'||!text.trim()||text.length>500) throw new RangeError('Invalid turn')
   const earlier=read.get(event)
   if(earlier)return earlier
   const intent=/\b(person|human|agent)\b/i.test(text)?'handoff':/\b(hours|open|close)\b/i.test(text)?'hours':'clarify'
   const reply={handoff:'I have recorded a request for a team member in this demo.',hours:'Our synthetic service desk is open from nine to five on weekdays.',clarify:'Would you like our opening hours, or would you like to speak with a person?'}[intent]
   save.run(event,intent,reply)
   return read.get(event)
  },
  history:()=>db.prepare('SELECT event,intent,reply FROM turns ORDER BY rowid').all(),
  close:()=>db.close()
 }
}
export function serve(desk){
 const html=readFileSync(new URL('./index.html',import.meta.url))
 return createServer(async(req,res)=>{
  const json=(status,body)=>{res.writeHead(status,{'Content-Type':'application/json'});res.end(JSON.stringify(body))}
  if(req.method==='GET'&&req.url==='/'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});return res.end(html)}
  if(req.method==='GET'&&req.url==='/api/turns')return json(200,desk.history())
  if(req.method!=='POST'||req.url!=='/api/turns')return json(404,{error:'Unknown route'})
  const chunks=[];let size=0
  try{for await(const chunk of req){size+=chunk.length;if(size>2048)return json(413,{error:'Payload too large'});chunks.push(chunk)}
   const {event,text}=JSON.parse(Buffer.concat(chunks).toString())
   json(200,desk.turn(event,text))
  }catch(err){json(err instanceof SyntaxError||err instanceof RangeError||err instanceof TypeError?400:500,{error:'Turn could not be processed'})}
 })
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)serve(createDesk('demo.sqlite')).listen(5186,'127.0.0.1')
