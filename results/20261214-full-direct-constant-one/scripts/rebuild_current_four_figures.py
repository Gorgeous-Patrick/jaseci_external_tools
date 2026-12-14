"""Rebuild all four current paper figures using their existing visual styles."""
from pathlib import Path
import subprocess,sys
root=Path(__file__).resolve().parents[1]
for script in ['plot_current_results.py','plot_database_exchanges.py','plot_estimator_ablation.py']:
    subprocess.run([sys.executable,str(root/'scripts'/script)],check=True,cwd=root)
