import test from 'node:test'
import assert from 'node:assert/strict'
import {mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {once} from 'node:events'
import {createDesk,serve} from './app.mjs'
test('routes known and ambiguous synthetic turns',()=>{const d=createDesk();try{assert.equal(d.turn('a','When are you open?').intent,'hours');assert.equal(d.turn('b','human please').intent,'handoff');assert.equal(d.turn('c','hello').intent,'clarify')}finally{d.close()}})
test('repeat delivery is idempotent across database reopen',()=>{const dir=mkdtempSync(join(tmpdir(),'desk-test-'));const path=join(dir,'test.sqlite');let d=createDesk(path);try{const first=d.turn('a','open');d.close();d=createDesk(path);assert.deepEqual(d.turn('a','open'),first);assert.equal(d.history().length,1)}finally{d.close();rmSync(dir,{recursive:true})}})
test('HTTP endpoint validates request and returns recorded history',async()=>{const d=createDesk(),s=serve(d);s.listen(0,'127.0.0.1');await once(s,'listening');try{const url='http://127.0.0.1:'+s.address().port+'/api/turns';for(const body of ['{',JSON.stringify({event:'z',text:''})])assert.equal((await fetch(url,{method:'POST',body})).status,400);assert.equal((await fetch(url,{method:'POST',body:JSON.stringify({event:'ok',text:'hours'})})).status,200);assert.equal((await(await fetch(url)).json())[0].intent,'hours')}finally{await new Promise(resolve=>s.close(resolve));d.close()}})
