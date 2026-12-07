"""Evaluate both policies with the same single-example inference used in serving."""
import argparse
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    for name in ('base', 'adapter', 'data', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    scripts = Path(__file__).resolve().parent
    for mode in ('base', 'adapter'):
        subprocess.run([
            sys.executable, str(scripts / 'score_serial.py'),
            '--base', args.base, '--adapter', args.adapter, '--data', args.data,
            '--output', args.output, '--mode', mode,
        ], check=True)
    subprocess.run([
        sys.executable, str(scripts / 'finalize_policy_evaluation.py'),
        '--data', args.data, '--scores', args.output,
        '--output', str(Path(args.output) / 'evaluation.json'),
    ], check=True)


if __name__ == '__main__':
    main()
