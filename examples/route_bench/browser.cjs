// Run with a local installation of Playwright and Chrome.
const assert = require('node:assert/strict')
const { chromium }=require('playwright')
const fs=require('node:fs')
async function main(){
 const b=await chromium.launch({channel:'chrome'})
 const errors=[]
 try{
   for(const [width,height] of [[1440,920],[390,844]]){
     const p=await b.newPage({viewport:{width,height}})
     p.setDefaultTimeout(4000)
     p.on('pageerror',e=>errors.push(e.message))
     const u=new URL(process.argv[2]||'http://127.0.0.1:4387')
     assert.equal(u.hostname,'127.0.0.1')
     p.on('request',r=>{if(new URL(r.url()).origin!==u.origin)errors.push('Unexpected request')})
     await p.goto(u.href)
     await p.waitForSelector('#detail tr')
     const text=sel=>p.locator(sel).innerText()
     assert.equal(await p.locator('#quality tr').count(),3)
     assert.equal(await p.locator('#service tr').count(),4)
     assert.equal(await p.locator('#case option').count(),6)
     assert.match(await text('#prompt'),/need a person/)
     assert.match(await text('#metrics'),/6 \/ 120/)
     assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
     fs.mkdirSync('reports/local',{recursive:true})
     await p.screenshot({path:'reports/local/'+width+'.png',fullPage:true})
     const initial=await text('#service')
     await p.locator('#conc').selectOption('1')
     assert.notEqual(await text('#service'),initial)
     await p.locator('#conc').selectOption('8')
     await p.locator('#repeat').click()
     assert.notEqual(await text('#service'),initial)
     await p.locator('#case').selectOption('1')
     assert.match(await text('#prompt'),/receipt/)
     await p.locator('#first').click()
     assert.equal(await text('#service'),initial)
     await p.close()
     console.log('PASS Chrome',width,'px. Metrics, tables, drift replay, client count, repeated run and layout.')
   }
   assert.deepEqual(errors,[])
 }finally{await b.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
