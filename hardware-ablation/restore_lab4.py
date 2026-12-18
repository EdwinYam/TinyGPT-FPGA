"""Restore only the verified Lab 4 SOF, with explicit independent evidence."""
import sys
from datetime import datetime,timezone
from eval_board import RESTORE, SOURCE, call, detected, parse_board
from evaluate import HERE, digest, require, write_json


def restore(parent):
    require(parent.parent==HERE/"runs" and parent.is_dir(),"Unknown evaluation")
    out = HERE/"runs"/datetime.now(timezone.utc).strftime("restore-%Y%m%dT%H%M%S%fZ")
    logs=out/"logs"
    logs.mkdir(parents=True)
    print(out,flush=True)
    require(digest(RESTORE)=="e058095c96508bfd51a8921a5cdb683186e159091fe906c275f2a2e762b277de","Restore hash differs")
    cable=detected()
    tcl=parent/"readback.tcl"
    require("set hardware {"+cable+"}" in tcl.read_text(),"Cable changed")
    lock=HERE/".jtag.lock"
    with lock.open("x") as f:
        f.write(str(out))
    status=dict(parent=parent.name,restore="unverified",sha256=digest(RESTORE))
    try:
        require(call("quartus_pgm.exe",["-c",cable,"-m","jtag","-o",f"p;{RESTORE}@2"],SOURCE,logs/"program.log")==0,"Restore program failed")
        log=logs/"readback.log"
        require(call("quartus_stp.exe",["-t",tcl,"Once","0"],SOURCE,log)==0,"Restore read failed")
        data=log.read_text()
        require("PASS 1 FPGA continuations matched" in data and parse_board(data)=={("Once",0):191667},"Restore mismatch")
        status["restore"]="Lab 4 reference verified, Once = 191667 cycles"
    finally:
        write_json(out/"status.json",status)
        lock.unlink()
        print(status)


if __name__=="__main__":
    restore(HERE/"runs"/sys.argv[1])
