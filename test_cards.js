const assert=require('node:assert/strict')
const source=require('fs').readFileSync('index.html','utf8')
const summary=new Function(source.slice(source.indexOf('function summary'),source.indexOf('function render'))+'return summary')()
const rows=summary('automatic','MakeMKV\n/dev/sr0   •   Ripping    Movie\n━━··  50.0%\n/dev/sr1   •   Waiting for next disc    Next\nRip failed: error')
assert.deepEqual(rows.map(row=>row.drive),['/dev/sr0','/dev/sr1'])
assert.equal(rows[0].detail,'Movie')
assert.equal(rows[0].progress,'50.0')
assert.equal(rows[1].detail,'Failed · Next')
assert.equal(summary('transfers','MakeMKV   /   Movies     11:00:00\n3 queued\nOverall upload\n━━  100.0%')[0].progress,undefined)
const transfer=summary('transfers','MakeMKV   /   SMB     11:00:00\n3 queued\nVerifying   •   Movie/Movie.mkv\n━━··  51.4%\nOverall upload\n━━  100.0%')[0]
assert.equal(transfer.progress,'51.4')
assert.equal(transfer.meta,'SMB · 3 queued')
assert.equal(transfer.detail,'Movie')
const scans=summary('automatic','MakeMKV\n/dev/sr0   •   Scanning\n━━··  50.0%\n/dev/sr1   •   Waiting to scan')
assert.equal(scans[0].label,'Drive 1 · Scanning')
assert.equal(scans[0].progress,'50.0')
assert.equal(scans[1].label,'Drive 2 · Waiting to scan')
assert.equal(scans[1].progress,undefined)
assert.equal(rows[1].label,'Drive 2 · Waiting for disc')

const recovery=summary('automatic',`MakeMKV
/dev/sr0   •   Recovering disc
━···  25.0%
Creating temporary ISO
1.00 of 4.00 GB written   •   0:01:40 elapsed
Avg 10.00 MB/s   •   First pass ETA 0:05:00
/dev/sr1   •   Recovering disc    Movie
━━━·  99.9%
Retrying unreadable sectors
3.99 of 4.00 GB written   •   0:10:00 elapsed
4.00 MB unread   •   ETA unknown`)
assert.equal(recovery[0].label,'Drive 1 · Creating temporary ISO')
assert.equal(recovery[0].progress,'25.0')
assert.match(recovery[0].meta,/1.00 of 4.00 GB written.*elapsed\nAvg 10.00 MB.s.*ETA 0:05:00/)
assert.equal(recovery[1].label,'Drive 2 · Retrying unreadable sectors')
assert.equal(recovery[1].detail,'Movie')
assert.match(recovery[1].meta,/4.00 MB unread.*ETA unknown/)
assert.equal(summary('automatic','MakeMKV\n/dev/sr0   •   Recovering disc\nCreating temporary ISO')[0].progress,undefined)

assert.equal(summary('automatic','MakeMKV\n/dev/sr0   •   Waiting for next disc    Movie\nCancelled. Partial rip excluded from transfer.')[0].label,'Drive 1 · Cancelled')

const locked=summary('automatic','MakeMKV\n/dev/sr0   •   Recovering disc\nDisc settings: Movies · Re-rip disabled · Recovery enabled\n━━··  50.0%\nCreating temporary ISO\n2 GB written')[0]
assert.equal(locked.label,'Drive 1 · Creating temporary ISO')
assert.match(locked.meta,/Movies · Re-rip disabled · Recovery enabled/)
assert.equal(summary('transfers','MakeMKV   /   Library\nTransfer progress unavailable')[0].label,'Transfer progress unavailable')
