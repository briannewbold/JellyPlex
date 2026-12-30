import monitor as m
def result(stage, work, **kwargs):
    m.record_results({'/dev/sr0':dict(stage=stage,work=work,name='Movie',**kwargs)})
result('Waiting for next disc','old',updated=0)
result('Ripping','a')
assert not m.events
result('Saved','a')
result('Waiting for next disc','a')
result('Failed','b')
result('Waiting for next disc','b',message='Rip failed: error')
result('Waiting for next disc','c',message='Rip failed: read error')
result('Waiting for next disc','d',error=True,message='Post-copy action failed: eject')
assert [e['result'] for e in m.events]==['Done','Failed','Failed','Done']
assert len({e['id'] for e in m.events})==4
result('Saved','e',partial=True,outcome='1/3 verified')
assert m.events[-1]['result']=='Partial' and '1/3 verified' in m.events[-1]['title']
