"""Persistent worker and one exclusive, loopback-only Quartus session."""
import os,secrets,socket,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class Jtag:
    def __init__(self, script='persistent/session.tcl'):
        self.conn=self.reader=self.proc=None
        self.log=(ROOT/'build/session.log').open('w')
        try:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0))
                listener.listen(1)
                listener.settimeout(.25)
                cookie=secrets.token_hex(16)
                env=dict(os.environ,XPU_PORT=str(listener.getsockname()[1]),XPU_COOKIE=cookie,
                         TMP=str(ROOT/'tmp'),TEMP=str(ROOT/'tmp'))
                tool='C:/intelFPGA_lite/20.1/quartus/sopc_builder/bin/system-console.exe'
                self.proc=subprocess.Popen([tool,'--script='+script],cwd=ROOT,
                    env=env,stdout=self.log,stderr=subprocess.STDOUT)
                deadline=time.monotonic()+75
                while self.proc.poll() is None and time.monotonic()<deadline:
                    try:
                        self.conn,_=listener.accept()
                        break
                    except socket.timeout:pass
                if self.conn is None:raise RuntimeError('JTAG connection failed: see build/session.log')
                self.conn.settimeout(75)
                self.conn.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                self.reader=self.conn.makefile('rb')
                if self.reader.readline().decode().strip()!='READY '+cookie:
                    raise RuntimeError('unexpected Quartus peer')
        except BaseException:
            self.close()
            raise
    def run(self,lines):
        self.conn.sendall(('\n'.join(lines)+'\nEND\n').encode())
        reply=self.reader.readline().decode().split()
        if not reply or reply[0]!='OK':raise RuntimeError('JTAG: '+' '.join(reply))
        return [int(x,0) for x in reply[1:]]
    def close(self):
        if self.conn:
            try:self.conn.sendall(b'QUIT\n')
            except OSError:pass
            if self.reader:self.reader.close()
            self.conn.close()
        if self.proc:
            try:self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                self.proc.wait(timeout=10)
        self.log.close()
