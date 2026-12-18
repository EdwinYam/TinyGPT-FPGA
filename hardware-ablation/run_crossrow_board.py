from pathlib import Path
import shutil

import run_stacked_board as board
from compare_crossrow import BASE, EXP

def main():
    root = board.ROOT
    evidence = root/'crossrow-board'
    logs = evidence/'logs'
    logs.mkdir(parents=True,exist_ok=True)
    traces = {BASE:'combined32',EXP:EXP,'baseline':'baseline'}
    for source,label in traces.items():
        shutil.copy2(root/'logs'/f'{source}-full.log',logs/f'{label}-full.log')
    board.ROOT = evidence
    board.VARIANTS += (EXP,)
    board.main(['combined32',EXP])

if __name__ == '__main__':
    main()
