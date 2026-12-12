"""Poll the comma bridge /state at 2 Hz into JSONL (laptop clock 'lt' added for sync with OBD logs).
Usage: comma_logger.py [host=10.240.4.171]"""
import sys, json, time, urllib.request
host = sys.argv[1] if len(sys.argv) > 1 else '10.240.4.171'
out = time.strftime('logs/comma_%Y%m%d_%H%M%S.jsonl')
f = open(out, 'a'); print('writing', out, flush=True)
while True:
    try:
        s = json.load(urllib.request.urlopen('http://%s:8765/state' % host, timeout=3))
        s['lt'] = time.time(); f.write(json.dumps(s) + '\n'); f.flush()
    except Exception as ex:
        print('err', ex, flush=True); time.sleep(2)
    time.sleep(0.5)
