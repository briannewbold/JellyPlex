const assert=require('node:assert/strict')
const source=require('fs').readFileSync('index.html','utf8')
const controls=['disabled','enabled'].map(value=>({
    value,parentElement:{id:'rerip'},attrs:{},
    getAttribute(key){return this.attrs[key]},
    setAttribute(key,v){this.attrs[key]=v}
}))
const hint={}
const document={querySelectorAll:()=>controls,getElementById:()=>hint}
const fetch=async (path,options)=>{
    assert.equal(path,'/rerip')
    assert.equal(options.method,'POST')
    return {ok:true,json:async()=>({rerip:options.body.get('rerip')})}
}
const start=source.indexOf('function showRerip')
const end=source.indexOf('\nrefresh()\n',start)
const display=new Function('document','fetch',source.slice(start,end)+';return showRerip')(document,fetch)
;(async()=>{
    display('disabled')
    assert.equal(controls[0].attrs['aria-pressed'],'true')
    await controls[1].onclick()
    assert.equal(controls[1].attrs['aria-pressed'],'true')
    assert.match(hint.textContent,/Automatically/)
    await controls[0].onclick()
    assert.match(hint.textContent,/15 seconds/)
})().catch(err=>{console.error(err);process.exitCode=1})
