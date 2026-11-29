"""Security acceptance on the work order's disposable stack, after smoke.sh."""
import base64
import json
import os
import subprocess
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = os.environ.get('BR_BASE_URL', 'http://127.0.0.1:52782')


def call(path, user='sam', body=None, expected=200, raw=False):
    credentials = {'sam': 'sam:BasketReadyDemo1!', 'admin': 'SuperUser:SYS',
                   'outsider': 'br-platform-outsider:BasketReadyDemo1!'}[user]
    request = Request(BASE + path, data=None if body is None else json.dumps(body).encode(),
        headers={'Authorization': 'Basic ' + base64.b64encode(credentials.encode()).decode(), 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=30) as response:
            status, payload = response.status, response.read().decode()
    except HTTPError as error:
        status, payload = error.code, error.read().decode()
    if expected == 'denied':
        assert status in (401, 403, 404) or (status == 200 and '<title>Login IRIS</title>' in payload), (path, status, payload[:300])
    else:
        assert status == expected, (path, status, payload[:300])
    return payload if raw else json.loads(payload)


def terminal(source):
    result = subprocess.run(['docker', 'compose', 'exec', '-T', 'sco', 'iris', 'session', 'IRIS', '-U', 'SC'],
        input=source + '\nhalt\n', text=True, capture_output=True, timeout=90)
    assert result.returncode == 0 and 'PLATFORM_OK=1' in result.stdout, result.stdout + result.stderr


for path in ('/api/basketready/v1/lots?item=PART004', '/api/basketready/v1/summary',
             '/api/basketready/v1/pack-plan', '/api/SC/scdata/v1/issues?pageSize=1',
             '/api/SC/scbi/v1/kpi/values/BR_CurrentHumidity'):
    call(path)
for path in ('/basketready/index.html', '/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard'):
    assert 'html' in call(path, raw=True).lower()
portal = '/csp/sys/sec/%25CSP.UI.Portal.Users.zen'
call(portal, expected=403, raw=True)
call(portal, user='admin', raw=True)
terminal('''
 set ok=1
 new $namespace
 set $namespace="%SYS"
 for app="/api/basketready","/csp/basketready","/basketready" { kill p set sc=##class(Security.Applications).Get(app,.p) if p("Resource")'="BasketReady" { set ok=0 } }
 set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) AS n FROM %SYS.Task WHERE NameSpace='SC' AND Name IN ('SC_MasterTask','SC_SCDailyTask') AND Suspended=1")
 if rs.%Next(),rs.%Get("n")'=2 { set ok=0 }
 write !,"PLATFORM_OK=",ok,!
''')
terminal('''
 set ok=$system.SQL.Security.CheckPrivilege("sam",1,"SC_Data.Product","s")
 set ok=ok&&('$system.SQL.Security.CheckPrivilege("sam",1,"SC_Data.Product","u"))
 set ok=ok&&$system.SQL.Security.CheckPrivilege("sam",1,"BasketReady_Data.Decision","s,i,u,d")
 write !,"PLATFORM_OK=",ok,!
''')
terminal('''
 new $namespace
 set $namespace="%SYS"
 set sc=##class(Security.Users).Create("br-platform-outsider","","BasketReadyDemo1!","Access boundary test","SC","","",0,1)
 write !,"PLATFORM_OK=",$system.Status.IsOK(sc),!
''')
try:
    for path in ('/api/basketready/v1/summary', '/basketready/index.html',
                 '/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard'):
        call(path, user='outsider', expected='denied', raw=True)
finally:
    terminal('''
 new $namespace
 set $namespace="%SYS"
 set sc=##class(Security.Users).Delete("br-platform-outsider")
 write !,"PLATFORM_OK=",$system.Status.IsOK(sc),!
''')
# A separate test issue exercises the humidity BPL without changing pack decisions.
from uuid import uuid4
uid = 'BR-PLATFORM-' + uuid4().hex[:12]
call('/api/SC/scdata/v1/issues', user='admin', expected=201, body={
    'uid': uid, 'description': 'Platform acceptance: native humidity workflow', 'triggerType': 'API',
    'triggerObjectId': 'PlatformAcceptance', 'impactedObjectType': 'HumidityDay',
    'impactedObjectId': 'HD-replay-LOC-WARE-001-20261214', 'processName': 'BasketReady.Process.HumidityAnalysis'})
call('/api/SC/scbi/v1/runissueanalysis/' + uid, user='admin', expected=201, body={'processName': 'BasketReady.Process.HumidityAnalysis'})
for attempt in range(40):
    terminal('set sc=##class(BasketReady.Pack.Bridge).Pump()\nset sc=##class(SC.Core.Tasks.CheckIssueAnalysisStatus).%New().OnTask()\nwrite !,"PLATFORM_OK=",$system.Status.IsOK(sc),!')
    issue = call('/api/SC/scdata/v1/issues?uid=' + uid)[0]
    if issue['status'] == 'workflow':
        break
    time.sleep(1)
else:
    raise AssertionError(issue)
issue = call('/api/SC/scdata/v1/issues/' + uid)
call('/api/SC/scbi/v1/completeissueworkflow/' + uid, body={'selectedOption': 'B', 'comment': 'Monitor humidity - operator acceptance'})
for attempt in range(40):
    issue = call('/api/SC/scdata/v1/issues?uid=' + uid)[0]
    if issue['status'] == 'closed':
        break
    time.sleep(1)
issue = call('/api/SC/scdata/v1/issues/' + uid)
assert issue['status'] == 'closed' and issue['latestAnalysis']['actionTaken'] == 'B', issue
print('PLATFORM_SECURITY_OK: sam app/BI/SCO/workflow; protected apps; portal denied (admin control 200); source SQL write denied; native schedulers suspended')

terminal('set ^BasketReady("ready")=0\nwrite !,"PLATFORM_OK=1",!')
try:
    probe = subprocess.run(['python3', 'scripts/check-ready.py'], capture_output=True, text=True)
    assert probe.returncode == 1 and '503' in probe.stderr, probe.stdout + probe.stderr
finally:
    terminal('set ^BasketReady("ready")=1\nwrite !,"PLATFORM_OK=1",!')
probe = subprocess.run(['python3', 'scripts/check-ready.py'], capture_output=True, text=True)
assert probe.returncode == 0, probe.stdout + probe.stderr
print('PLATFORM_HEALTH_OK: not-ready flag fails HTTP readiness; restored app passes')

# One blocked read proves the application shares the refresh lock with KPI readers.
blocker = subprocess.Popen(['docker', 'compose', 'exec', '-T', 'sco', 'iris', 'session', 'IRIS', '-U', 'SC'],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    blocker.stdin.write('lock +^BasketReady("refreshLock"):10\nwrite !,"READ_LOCK_HELD",!\nhang 2\nlock -^BasketReady("refreshLock")\nhalt\n')
    blocker.stdin.close()
    for line in blocker.stdout:
        if line.strip() == 'READ_LOCK_HELD':
            break
    else:
        raise AssertionError('Refresh lock holder did not start')
    started = time.monotonic()
    call('/api/basketready/v1/summary')
    elapsed = time.monotonic() - started
    assert elapsed >= 1.5, elapsed
finally:
    blocker.wait(timeout=15)
print('PLATFORM_READ_LOCK_OK: summary waited for the refresh owner')
