import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from veknori.cli import entry
if __name__=='__main__':entry()
