import * as h from '@hegeldev/hegel'
import * as g from '@hegeldev/hegel/generators'
import assert from 'node:assert/strict'
let auth='MediaBrowser Client="properties", Device="node", DeviceId="sq124", Version="1"'
async function api(path,method='GET',body){
 const r=await fetch('http://127.0.0.1:18124/'+path,{method,headers:{Authorization:auth,'Content-Type':'application/json'},body:JSON.stringify(body)})
 if(!r.ok)throw Error(method+' '+path+' '+r.status)
 const data=await r.text()
 return data?JSON.parse(data):null
}
const login=await api('Users/AuthenticateByName','POST',{Username:'trial',Pw:'trial'})
auth+=', Token="'+login.AccessToken+'"'
const episodes=async()=> (await api('Items?recursive=true&includeItemTypes=Episode&sortBy=IndexNumber')).Items.map(x=>x.Id)
const ids=await episodes()
assert.equal(new Set(ids).size,4)
const int=(tc,n)=>tc.draw(g.integers({minValue:0,maxValue:n-1}))
const seed=Number(process.argv[2]||124)
const count=Number(process.argv[3]||24)
async function check(name,fn,n=count){
 if(process.argv[4]&&!new RegExp(process.argv[4]).test(name))return
 let runs=0
 try{
  await h.testAsync(async tc=>{runs++;await fn(tc)},{seed,testCases:n})
  console.log('PASS',name,runs)
 }catch(e){console.error('FAIL',name,runs,e.message);process.exitCode=1}
}
// Fixture calibration only. Draw a member of the four-item library.
await check('fixture', async tc=>{
  const id = ids[int(tc,ids.length)]
  const [item] = (await api('Items?recursive=true&ids='+id)).Items
  assert.deepEqual([item?.Id,item?.Type],[id,'Episode'])
})
