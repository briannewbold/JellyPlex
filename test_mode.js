const assert = require('node:assert/strict')
const script = require('node:fs').readFileSync('index.html','utf8').split('<script nonce="__NONCE__">')[1].split('</script>')[0]
new Function(script)
const controls = script.slice(script.indexOf('let modeVersion'),script.indexOf('async function refresh')) +
  script.slice(script.indexOf("for(const button",script.indexOf('async function refresh')),script.indexOf('\nrefresh()'))
const buttons = ['movies','episodes'].map(value=>({
  value, parentElement:{id:"modes"}, setAttribute(k,v){this[k]=v}, getAttribute(k){return this[k]}
}))
const hint = {}
const document = {querySelectorAll:()=>buttons,getElementById:()=>hint}
async function fetch(url, options){
  assert.equal(url,'/mode')
  assert.equal(options.method,'POST')
  assert.equal(options.body.get('mode'),'episodes')
  return {ok:true,json:async()=>({mode:'episodes'})}
}
const show = new Function('document','fetch', controls+';return showMode')(document,fetch)
show('movies')
assert.equal(buttons[0]['aria-pressed'],'true')
buttons[1].onclick().then(()=>{
  assert.equal(buttons[1]['aria-pressed'],'true')
  assert.equal(buttons[0]['aria-pressed'],'false')
  assert.match(hint.textContent,/14 minutes/)
})
