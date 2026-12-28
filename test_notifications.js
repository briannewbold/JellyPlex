const assert=require('node:assert/strict')
const source=require('node:fs').readFileSync('index.html','utf8').split('<script nonce="__NONCE__">')[1].split('async function refresh')[0]
const alerts=[], notifications=[]
const document={getElementById:()=>({append:e=>alerts.push(e.textContent)}),createElement:()=>({})}
class Notification{
  static permission='granted'
  constructor(title){notifications.push(title)}
}
const window={isSecureContext:true,Notification}
const announce=new Function('document','Notification','window','setTimeout',source.replace('__OPENED__','10')+';return announce')(document,Notification,window,()=>{})
const events=[{at:9,id:'old'},{at:11,id:'1',title:'Annie',result:'Done'},{at:11,id:'2',title:'Disc',result:'Failed'}]
announce(events)
announce(events)
assert.deepEqual(notifications,['Annie - Done','Disc - Failed'])
assert.deepEqual(alerts,notifications)
Notification.permission='denied'
announce([{at:12,id:'3',title:'Retry',result:'Done'}])
assert.equal(alerts[2],'Retry - Done')
assert.equal(notifications.length,2)
