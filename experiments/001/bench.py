"""Mend experiment 001. Run with Python 3 and GCC on Linux."""
import csv, os, platform, shutil, statistics, subprocess, tempfile, time
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
flags = '-O3 -ffp-contract=off -ffunction-sections -fdata-sections -Wl,--gc-sections'.split()
print(platform.machine(),platform.system(),subprocess.check_output(['gcc','-dumpfullversion'],text=True).strip())
data = {'split':[], 'fused':[]}
with tempfile.TemporaryDirectory() as tmp, open('results.csv','w',newline='') as out:
 w = csv.writer(out)
 w.writerow(['pair','version','elapsed_ms','cpu_ms','peak_KiB','minor_faults','binary_bytes'])
 for k in data:
  subprocess.run(['gcc',*flags,k+'.c','-o',tmp+'/'+k],check=True)
 for i in range(15):
  for k in list(data)[::1-2*(i%2)]:
   exe=tmp+'/'+k
   start=time.perf_counter_ns()
   pid=os.posix_spawn(exe,[exe],os.environ)
   _,status,r=os.wait4(pid,0)
   elapsed=(time.perf_counter_ns()-start)/1e6
   if status: raise RuntimeError('output validation or execution failed')
   row=[round(elapsed,4),round((r.ru_utime+r.ru_stime)*1000,4),r.ru_maxrss,r.ru_minflt,os.stat(exe).st_size]
   w.writerow([i+1,k,*row])
   data[k].append(row)
for k,rows in data.items():print(k,*map(statistics.median,zip(*rows)))
