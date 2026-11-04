import os,sys,json,time,threading,subprocess,statistics
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'python-deps'))
import psutil
root=Path(__file__).parent
name=sys.argv[1]
env=os.environ.copy()
env.update(LABBIT_TEST_DATABASE_DSN='postgres://postgres@127.0.0.1:55457/postgres?sslmode=disable',OSAKA_SERVER_BINARY=str(root/'labbit-server.exe'),OSAKA_LOGIN_STREAMS=sys.argv[2])
p=subprocess.Popen([str(root/'resource-test.exe'),'-test.run=^TestOsakaLocalResource$','-test.v','-test.timeout=150s'],cwd=root.parent/'lbt57-worker-local',env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8')
state={};lines=[]
def read():
 for line in p.stdout:
  lines.append(line.rstrip())
  if line.startswith('OSAKA_BACKEND_PID='):
   state['pid']=int(line.split('=')[1]); child=psutil.Process(state['pid']);child.cpu_affinity(psutil.Process().cpu_affinity()[:2]);state['child']=child
  if line.startswith('OSAKA_LOAD_START'): state['load_start']=time.time()
thread=threading.Thread(target=read);thread.start();samples=[]
while p.poll() is None:
 if 'child' in state:
  try:
   c=state['child'];mem=c.memory_info();cpu=c.cpu_times()
   samples.append({'t':time.time(),'rss_mi':mem.rss/1048576,'private_mi':mem.private/1048576,'cpu_seconds':cpu.user+cpu.system,'phase':'load' if 'load_start' in state else 'startup'})
  except psutil.Error:pass
 time.sleep(.1)
thread.join()
load=[s for s in samples if s['phase']=='load']; use=load or samples
cpu_m=[1000*(b['cpu_seconds']-a['cpu_seconds'])/(b['t']-a['t']) for a,b in zip(use,use[1:])]
summary={'name':name,'exit_code':p.returncode,'login_streams':int(sys.argv[2]),'GOMEMLIMIT':env.get('GOMEMLIMIT','unset'),'cpu_affinity_logical_processors':2,'sample_interval_seconds':.1,'all_process_peak_rss_mi':max(s['rss_mi'] for s in samples),'all_process_peak_private_mi':max(s['private_mi'] for s in samples),'load_peak_rss_mi':max(s['rss_mi'] for s in use),'load_peak_private_mi':max(s['private_mi'] for s in use),'load_cpu_average_m':1000*(use[-1]['cpu_seconds']-use[0]['cpu_seconds'])/(use[-1]['t']-use[0]['t']),'load_cpu_peak_100ms_m':max(cpu_m),'load_seconds_sampled':use[-1]['t']-use[0]['t'],'driver_result':[l for l in lines if l.startswith('OSAKA_RESULT')],'limitations':['Windows working set/private bytes are not Linux cgroup memory','2 local logical CPUs, not t3.medium equivalent performance or CPU credit test','PostgreSQL/load generator/Connector simulator excluded from Backend process measurement','Real Backend executable, DB, HTTP, WSS; simulated Provider results; no Istio/other node Pods, no actual Terminal/Live payload, no Reset/Cleanup runtime load']}
(root/(name+'.json')).write_text(json.dumps({'summary':summary,'samples':samples},indent=2),encoding='utf-8');(root/(name+'.log')).write_text('\n'.join(lines),encoding='utf-8');print(json.dumps(summary,indent=2));print('\n'.join(lines[-6:]));sys.exit(p.returncode)
